"""Tests for the Greenhouse source, on a real response saved from Taboola's board.

The fixture was captured from boards-api.greenhouse.io on 2026-12-28 and cut
down to five jobs (three in Israel, two elsewhere).
"""

from datetime import UTC, datetime

import pytest

from radar.models import Company, Region
from radar.sources import greenhouse
from radar.sources.parsing import ParseError
from tests.conftest import load_fixture

FIXTURE = "greenhouse_taboola_jobs.json"
JOBS_IN_FIXTURE = 5


def test_parses_every_job(taboola: Company) -> None:
    jobs = greenhouse.parse_jobs(load_fixture(FIXTURE), taboola)
    assert len(jobs) == JOBS_IN_FIXTURE


def test_maps_fields_of_one_job(taboola: Company) -> None:
    first_job = greenhouse.parse_jobs(load_fixture(FIXTURE), taboola)[0]

    assert first_job.job_id == "greenhouse:taboola:8264354"
    assert first_job.company_name == "Taboola"
    assert first_job.title == "Bid Ops Optimization Engineer (Maternity Leave Cover)"
    assert first_job.location == "Tel Aviv, Israel"
    assert str(first_job.url) == "https://www.taboola.com/careers/job/8264354?gh_jid=8264354"
    assert first_job.department is None
    assert first_job.country_code is None


def test_first_published_is_stored_in_utc(taboola: Company) -> None:
    first_job = greenhouse.parse_jobs(load_fixture(FIXTURE), taboola)[0]

    # The fixture says "2026-10-28T11:27:32-04:00", which is 15:27:32 UTC.
    assert first_job.published_at == datetime(2026, 10, 28, 15, 27, 32, tzinfo=UTC)


def test_missing_first_published_gives_no_date(taboola: Company) -> None:
    payload = load_fixture(FIXTURE)
    del payload["jobs"][0]["first_published"]

    assert greenhouse.parse_jobs(payload, taboola)[0].published_at is None


def test_invalid_date_costs_only_the_date(taboola: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload["jobs"][0]["first_published"] = "not a date"

    jobs = greenhouse.parse_jobs(payload, taboola)

    assert len(jobs) == JOBS_IN_FIXTURE
    assert jobs[0].published_at is None


def test_board_where_every_job_is_malformed_is_a_parse_error(taboola: Company) -> None:
    payload = load_fixture(FIXTURE)
    for raw_job in payload["jobs"]:
        raw_job["location"] = None

    with pytest.raises(ParseError, match="all 5 jobs were malformed"):
        greenhouse.parse_jobs(payload, taboola)


def test_malformed_job_is_skipped_and_the_rest_kept(taboola: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload["jobs"][0]["location"] = None

    jobs = greenhouse.parse_jobs(payload, taboola)

    assert len(jobs) == JOBS_IN_FIXTURE - 1


def test_response_without_job_list_is_a_parse_error(taboola: Company) -> None:
    with pytest.raises(ParseError):
        greenhouse.parse_jobs({"error": "not found"}, taboola)


def test_empty_board_gives_no_jobs(taboola: Company) -> None:
    assert greenhouse.parse_jobs({"jobs": [], "meta": {"total": 0}}, taboola) == []


def test_url_uses_host_of_company_region() -> None:
    us_company = Company(name="Taboola", ats="greenhouse", token="taboola")
    eu_company = Company(name="Guardz", ats="greenhouse", token="guardz", region=Region.EU)

    assert greenhouse.jobs_url(us_company) == "https://boards-api.greenhouse.io/v1/boards/taboola/jobs"
    assert greenhouse.jobs_url(eu_company) == "https://boards-api.eu.greenhouse.io/v1/boards/guardz/jobs"
