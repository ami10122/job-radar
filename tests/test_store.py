"""Tests for the memory file: reading, writing, sorting, and refusing a wrong file."""

from datetime import date
from pathlib import Path

import pytest

from radar.models import AnnouncedJob
from radar.store import COLUMNS, StoreError, load_announced, save_announced

ANNOUNCED_ON = date(2026, 12, 30)


def announced(job_id: str, title: str = "Junior Engineer") -> AnnouncedJob:
    return AnnouncedJob(
        job_id=job_id,
        company_name="Example",
        announced_on=ANNOUNCED_ON,
        title=title,
        url=f"https://example.com/{job_id}",
    )


def test_missing_file_means_nothing_remembered(tmp_path: Path) -> None:
    assert load_announced(tmp_path / "announced_jobs.csv") == {}


def test_saved_jobs_load_back_the_same(tmp_path: Path) -> None:
    path = tmp_path / "data" / "announced_jobs.csv"
    jobs = [announced("lever:b:2"), announced("greenhouse:a:1", title='Student, "R&D"')]

    save_announced(path, jobs)

    assert load_announced(path) == {job.job_id: job for job in jobs}


def test_file_is_sorted_text_with_a_header(tmp_path: Path) -> None:
    path = tmp_path / "announced_jobs.csv"

    save_announced(path, [announced("lever:b:2"), announced("greenhouse:a:1")])

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(COLUMNS)
    assert lines[1].startswith("greenhouse:a:1,2026-12-30,")
    assert lines[2].startswith("lever:b:2,")


def test_saving_the_same_jobs_twice_writes_the_same_bytes(tmp_path: Path) -> None:
    path = tmp_path / "announced_jobs.csv"
    jobs = [announced("lever:b:2"), announced("greenhouse:a:1")]

    save_announced(path, jobs)
    first = path.read_bytes()
    save_announced(path, reversed(jobs))

    assert path.read_bytes() == first


def test_no_temporary_file_is_left_behind(tmp_path: Path) -> None:
    save_announced(tmp_path / "announced_jobs.csv", [announced("lever:b:2")])

    assert [file.name for file in tmp_path.iterdir()] == ["announced_jobs.csv"]


def test_a_file_with_other_columns_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "announced_jobs.csv"
    path.write_text("id,title\n1,Junior\n", encoding="utf-8")

    with pytest.raises(StoreError):
        load_announced(path)
