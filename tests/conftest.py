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
