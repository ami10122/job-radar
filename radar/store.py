"""Reads and writes job-radar's memory files.

- data/announced_jobs.csv: the announced jobs that are still open, one line
  per job, sorted by job_id.
- data/failed_boards.txt: the companies whose board could not be read in the
  last run, one name per line, sorted. Kept so the Telegram notice about them
  goes out only when a company starts failing, not every day.

Both are text on purpose: git stores only the lines that changed, and the
files can be read on GitHub. Each changes only when something really happened
(a job was announced, went missing or closed; a board started or stopped
failing), so a quiet day adds no new version of them to the repository.
"""

import csv
import io
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path

from radar.models import AnnouncedJob

COLUMNS = ("job_id", "announced_on", "missing_runs", "company_name", "title", "url")
"""The file's header row, in order. job_id first, so sorted lines group by board."""

ENCODING = "utf-8"
"""Text encoding of the file. Plain UTF-8 (no BOM), so git diffs stay clean."""


class StoreError(Exception):
    """The memory file exists but does not have the expected columns."""


def load_announced(path: Path) -> dict[str, AnnouncedJob]:
    """Return the remembered jobs by id; none if the file does not exist yet.

    Raises:
        StoreError: the header row is not COLUMNS.
        pydantic.ValidationError: a line has a missing or invalid value.
    """
    if not path.exists():
        return {}
    with path.open(encoding=ENCODING, newline="") as memory_file:
        reader = csv.DictReader(memory_file)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            raise StoreError(f"{path} has columns {reader.fieldnames}, expected {list(COLUMNS)}")
        jobs = [AnnouncedJob.model_validate(row) for row in reader]
    return {job.job_id: job for job in jobs}


def save_announced(path: Path, jobs: Iterable[AnnouncedJob]) -> None:
    """Write `jobs` to `path`, sorted by id, replacing the file in one step."""
    rows = [_to_row(job) for job in sorted(jobs, key=lambda job: job.job_id)]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    _replace_file(path, buffer.getvalue())


def load_failed_boards(path: Path) -> set[str]:
    """Return the company names listed in the failed-boards file; none if it does not exist."""
    if not path.exists():
        return set()
    lines = path.read_text(encoding=ENCODING).splitlines()
    return {line.strip() for line in lines if line.strip()}


def save_failed_boards(path: Path, company_names: Iterable[str]) -> None:
    """Write `company_names` to the failed-boards file, sorted, one per line."""
    _replace_file(path, "".join(f"{name}\n" for name in sorted(company_names)))


def _replace_file(path: Path, text: str) -> None:
    """Write `text` to `path` in one step, creating its folder if needed.

    The text goes to a temporary file that then replaces the old one, so a
    crash mid-write never leaves a half-written file behind.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(file_descriptor, "w", encoding=ENCODING, newline="") as temporary_file:
            temporary_file.write(text)
        os.replace(temporary_name, path)
    except BaseException:
        Path(temporary_name).unlink(missing_ok=True)
        raise


def _to_row(job: AnnouncedJob) -> dict[str, str]:
    """Turn a remembered job into one CSV row."""
    return {
        "job_id": job.job_id,
        "announced_on": job.announced_on.isoformat(),
        "missing_runs": str(job.missing_runs),
        "company_name": job.company_name,
        "title": job.title,
        "url": job.url,
    }
