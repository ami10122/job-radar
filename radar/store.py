"""Keeps every job ever seen in a SQLite file, and which ones were announced.

Every fetched job is stored, not only the ones that fit the profile, so the
file grows into a dataset for the later data-analysis stage: when roles
open, how long they stay open, which companies hire students.

A job counts as announced only once Telegram accepted the message that
carried it (`announced_at`). So a job that starts to fit the profile later
(retitled, moved to Israel, or caught by an improved filter) is still
announced, and an alert cut off halfway resumes where it stopped.

All times are stored as ISO 8601 text in UTC, to the second, such as
"2026-12-29T14:05:00+00:00".
"""

import sqlite3
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from radar.models import Job

SCHEMA_VERSION = 1
"""Version of the table layout below, kept in SQLite's `user_version`.

A later stage that changes the layout raises this number and adds a step
that upgrades an older file.
"""

CREATE_TABLES = f"""
BEGIN;
CREATE TABLE jobs (
    job_id        TEXT PRIMARY KEY,
    company_name  TEXT NOT NULL,
    title         TEXT NOT NULL,
    location      TEXT NOT NULL,
    country_code  TEXT,
    department    TEXT,
    url           TEXT NOT NULL,
    published_at  TEXT,
    matched       INTEGER NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL,
    announced_at  TEXT
);
PRAGMA user_version = {SCHEMA_VERSION};
COMMIT;
"""
"""Creates the table and records the schema version in one transaction, so a
crash can never leave a table without its version. One row per job. `matched` is 1 if the job fit the profile on its last sighting;
`announced_at` stays NULL until the job was sent to Telegram."""

UPSERT_JOB = """
INSERT INTO jobs (job_id, company_name, title, location, country_code, department,
                  url, published_at, matched, first_seen_at, last_seen_at)
VALUES (:job_id, :company_name, :title, :location, :country_code, :department,
        :url, :published_at, :matched, :seen_at, :seen_at)
ON CONFLICT (job_id) DO UPDATE SET
    company_name = excluded.company_name,
    title        = excluded.title,
    location     = excluded.location,
    country_code = excluded.country_code,
    department   = excluded.department,
    url          = excluded.url,
    published_at = excluded.published_at,
    matched      = excluded.matched,
    last_seen_at = excluded.last_seen_at
"""
"""Insert a new job, or refresh a known one, keeping first_seen_at and announced_at."""

MARK_ANNOUNCED = "UPDATE jobs SET announced_at = ? WHERE job_id = ? AND announced_at IS NULL"
"""Record when a job was announced; the first announcement is the one kept."""


class StoreError(Exception):
    """The store file has a layout this version of job-radar cannot read."""


def open_store(path: Path) -> sqlite3.Connection:
    """Open (or create) the store at `path` for reading and writing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    try:
        _ensure_schema(connection)
    except Exception:
        connection.close()
        raise
    return connection


def open_store_read_only(path: Path) -> sqlite3.Connection | None:
    """Open the store at `path` without the right to change it, or None if it does not exist.

    Used by dry runs, which must leave no file behind.
    """
    if not path.exists():
        return None
    connection = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        _require_current_schema(connection)
    except Exception:
        connection.close()
        raise
    return connection


def announced_job_ids(connection: sqlite3.Connection | None) -> set[str]:
    """Return the id of every job already announced (none for a missing store).

    Loading all ids at once is simpler and faster than one query per job:
    even after a year the table holds tens of thousands of short ids.
    """
    if connection is None:
        return set()
    rows = connection.execute("SELECT job_id FROM jobs WHERE announced_at IS NOT NULL")
    return {job_id for (job_id,) in rows}


def save_jobs(
    connection: sqlite3.Connection,
    jobs: Iterable[Job],
    matched_ids: set[str],
    seen_at: datetime,
) -> None:
    """Store or refresh every job in `jobs`, in one transaction.

    Args:
        matched_ids: ids of the jobs that fit the profile this run.
        seen_at: when this run fetched the jobs, in UTC.
    """
    rows = [_to_row(job, job.job_id in matched_ids, seen_at) for job in jobs]
    with connection:
        connection.executemany(UPSERT_JOB, rows)


def mark_announced(
    connection: sqlite3.Connection, job_ids: Iterable[str], announced_at: datetime
) -> None:
    """Record that the jobs in `job_ids` were announced, in one transaction."""
    timestamp = _timestamp(announced_at)
    with connection:
        connection.executemany(MARK_ANNOUNCED, [(timestamp, job_id) for job_id in job_ids])


def _ensure_schema(connection: sqlite3.Connection) -> None:
    """Create the tables in an empty file; otherwise check the file's version."""
    if _schema_version(connection) == 0 and not _has_tables(connection):
        connection.executescript(CREATE_TABLES)
    _require_current_schema(connection)


def _require_current_schema(connection: sqlite3.Connection) -> None:
    """Raise StoreError unless the file's layout is exactly SCHEMA_VERSION."""
    version = _schema_version(connection)
    if version != SCHEMA_VERSION:
        raise StoreError(
            f"store has schema version {version}, expected {SCHEMA_VERSION}; "
            "if it was made by an early test build, delete data/jobs.sqlite"
        )


def _schema_version(connection: sqlite3.Connection) -> int:
    """Return the layout version recorded in the file (0 for a new or unversioned file)."""
    (version,) = connection.execute("PRAGMA user_version").fetchone()
    return version


def _has_tables(connection: sqlite3.Connection) -> bool:
    """True if the file already holds any table."""
    return connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table'").fetchone() is not None


def _to_row(job: Job, matched: bool, seen_at: datetime) -> dict[str, object]:
    """Turn a Job into the named parameters of UPSERT_JOB."""
    return {
        "job_id": job.job_id,
        "company_name": job.company_name,
        "title": job.title,
        "location": job.location,
        "country_code": job.country_code,
        "department": job.department,
        "url": str(job.url),
        "published_at": _timestamp(job.published_at) if job.published_at else None,
        "matched": int(matched),
        "seen_at": _timestamp(seen_at),
    }


def _timestamp(moment: datetime) -> str:
    """Format a UTC moment the way every time in the store is written."""
    return moment.isoformat(timespec="seconds")
