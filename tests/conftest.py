"""Shared helpers for the tests: saved API responses and ready-made companies."""

import json
from pathlib import Path
from typing import Any

import pytest

from radar.models import Ats, Company, Job

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def load_fixture(file_name: str) -> Any:
    """Return the parsed JSON of a saved API response in tests/fixtures."""
    return json.loads((FIXTURES_DIR / file_name).read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def memory_files_in_a_temporary_folder(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Point every test's memory files at a temporary folder.

    No test may write the real data/ files, which the daily run commits.
    """
    from radar import main

    monkeypatch.setattr(main, "MEMORY_FILE", tmp_path / "data" / "announced_jobs.csv")
    monkeypatch.setattr(main, "FAILED_BOARDS_FILE", tmp_path / "data" / "failed_boards.txt")


@pytest.fixture
def taboola() -> Company:
    """A Greenhouse company, matching tests/fixtures/greenhouse_taboola_jobs.json."""
    return Company(name="Taboola", ats=Ats.GREENHOUSE, token="taboola")


@pytest.fixture
def walkme() -> Company:
    """A Lever company, matching tests/fixtures/lever_walkme_postings.json."""
    return Company(name="WalkMe", ats=Ats.LEVER, token="walkme")


def make_job(title: str, location: str = "Tel Aviv, Israel", **overrides: Any) -> Job:
    """Build a Job with sensible defaults, for tests that care about one or two fields."""
    fields: dict[str, Any] = {
        "job_id": f"test:example:{title}",
        "company_name": "Example",
        "title": title,
        "location": location,
        "url": "https://example.com/job",
    }
    fields.update(overrides)
    return Job(**fields)
