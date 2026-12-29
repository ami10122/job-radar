"""Tests for the SQLite job store, on temporary files."""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from radar.store import (
    SCHEMA_VERSION,
    StoreError,
    announced_job_ids,
    mark_announced,
    open_store,
    open_store_read_only,
    save_jobs,
)
from tests.conftest import make_job

FIRST_RUN = datetime(2026, 12, 1, 9, 0, 0, 123456, tzinfo=UTC)
SECOND_RUN = datetime(2026, 12, 2, 9, 0, tzinfo=UTC)


@pytest.fixture
def connection(tmp_path: Path) -> sqlite3.Connection:
    """A fresh store in a temporary folder that does not exist yet."""
    store = open_store(tmp_path / "data" / "jobs.sqlite")
    yield store
    store.close()


def row_of(connection: sqlite3.Connection, job_id: str) -> sqlite3.Row:
    """Return the stored row of `job_id`, with columns reachable by name."""
    connection.row_factory = sqlite3.Row
    return connection.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,)).fetchone()


def test_saved_jobs_are_not_announced_until_marked(connection: sqlite3.Connection) -> None:
    junior, senior = make_job("Junior A"), make_job("Senior B")

    save_jobs(connection, [junior, senior], matched_ids={junior.job_id}, seen_at=FIRST_RUN)
    assert announced_job_ids(connection) == set()

    mark_announced(connection, [junior.job_id], announced_at=FIRST_RUN)
    assert announced_job_ids(connection) == {junior.job_id}
    assert row_of(connection, junior.job_id)["matched"] == 1
    assert row_of(connection, senior.job_id)["matched"] == 0


def test_seeing_a_job_again_keeps_first_seen_and_announcement(connection: sqlite3.Connection) -> None:
    original = make_job("Junior A", job_id="lever:x:1")
    retitled = make_job("Junior A (Python)", job_id="lever:x:1")

    save_jobs(connection, [original], matched_ids={"lever:x:1"}, seen_at=FIRST_RUN)
    mark_announced(connection, ["lever:x:1"], announced_at=FIRST_RUN)
    save_jobs(connection, [retitled], matched_ids={"lever:x:1"}, seen_at=SECOND_RUN)
    mark_announced(connection, ["lever:x:1"], announced_at=SECOND_RUN)

    row = row_of(connection, "lever:x:1")
    assert row["title"] == "Junior A (Python)"
    assert row["first_seen_at"] == "2026-12-01T09:00:00+00:00"
    assert row["last_seen_at"] == "2026-12-02T09:00:00+00:00"
    assert row["announced_at"] == "2026-12-01T09:00:00+00:00"


def test_store_survives_reopening(tmp_path: Path) -> None:
    path = tmp_path / "jobs.sqlite"
    job = make_job("Junior A")
    first = open_store(path)
    save_jobs(first, [job], matched_ids={job.job_id}, seen_at=FIRST_RUN)
    mark_announced(first, [job.job_id], announced_at=FIRST_RUN)
    first.close()

    second = open_store(path)
    assert announced_job_ids(second) == {job.job_id}
    second.close()


def test_new_file_gets_the_schema_version(connection: sqlite3.Connection) -> None:
    assert connection.execute("PRAGMA user_version").fetchone() == (SCHEMA_VERSION,)


def test_file_from_a_newer_version_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "jobs.sqlite"
    newer = sqlite3.connect(path)
    newer.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    newer.close()

    with pytest.raises(StoreError):
        open_store(path)


def test_read_only_store_is_none_when_missing_and_creates_nothing(tmp_path: Path) -> None:
    path = tmp_path / "data" / "jobs.sqlite"

    assert open_store_read_only(path) is None
    assert announced_job_ids(None) == set()
    assert not path.parent.exists()


def test_read_only_store_cannot_be_written(tmp_path: Path) -> None:
    path = tmp_path / "jobs.sqlite"
    open_store(path).close()
    read_only = open_store_read_only(path)

    with pytest.raises(sqlite3.OperationalError):
        save_jobs(read_only, [make_job("Junior A")], matched_ids=set(), seen_at=FIRST_RUN)
    read_only.close()


def test_unversioned_file_with_a_table_is_refused_not_recreated(tmp_path: Path) -> None:
    path = tmp_path / "jobs.sqlite"
    early_build = sqlite3.connect(path)
    early_build.execute("CREATE TABLE jobs (job_id TEXT PRIMARY KEY)")
    early_build.close()

    with pytest.raises(StoreError, match="delete data/jobs.sqlite"):
        open_store(path)


def test_read_only_store_checks_the_version(tmp_path: Path) -> None:
    path = tmp_path / "jobs.sqlite"
    newer = sqlite3.connect(path)
    newer.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    newer.close()

    with pytest.raises(StoreError):
        open_store_read_only(path)
