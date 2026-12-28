"""Tests for the Lever source, on a real response saved from WalkMe's board.

The fixture was captured from api.lever.co on 2026-12-28 and cut down to five
postings (three in Israel, two elsewhere), keeping only the fields used here.
"""

from datetime import UTC

import pytest

from radar.models import Company, Region
from radar.sources import lever
from radar.sources.parsing import ParseError
from tests.conftest import load_fixture

FIXTURE = "lever_walkme_postings.json"
POSTINGS_IN_FIXTURE = 5


def test_parses_every_posting(walkme: Company) -> None:
    jobs = lever.parse_postings(load_fixture(FIXTURE), walkme)
    assert len(jobs) == POSTINGS_IN_FIXTURE


def test_maps_fields_of_one_posting(walkme: Company) -> None:
    first_job = lever.parse_postings(load_fixture(FIXTURE), walkme)[0]

    assert first_job.job_id == "lever:walkme:3d02f5e8-7b61-4dd1-bb26-2d29762af7d2"
    assert first_job.company_name == "WalkMe"
    assert first_job.title == "Assistant Revenue Controller"
    assert first_job.location == "Tel Aviv"
    assert first_job.country_code == "IL"
    assert first_job.department == "General & Administrative"
    assert str(first_job.url) == "https://jobs.lever.co/walkme/3d02f5e8-7b61-4dd1-bb26-2d29762af7d2"


def test_created_at_milliseconds_become_utc_datetime(walkme: Company) -> None:
    first_job = lever.parse_postings(load_fixture(FIXTURE), walkme)[0]

    assert first_job.published_at is not None
    assert first_job.published_at.tzinfo == UTC
    assert first_job.published_at.timestamp() == 1798021975.322


def test_posting_in_several_places_lists_them_all(walkme: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload[0]["categories"]["allLocations"] = ["Tel Aviv", "London"]

    assert lever.parse_postings(payload, walkme)[0].location == "Tel Aviv / London"


def test_falls_back_to_single_location_without_all_locations(walkme: Company) -> None:
    payload = load_fixture(FIXTURE)
    del payload[0]["categories"]["allLocations"]

    assert lever.parse_postings(payload, walkme)[0].location == "Tel Aviv"


def test_null_categories_still_give_a_job(walkme: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload[0]["categories"] = None

    first_job = lever.parse_postings(payload, walkme)[0]

    assert first_job.location == ""
    assert first_job.department is None


def test_out_of_range_created_at_costs_only_the_date(walkme: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload[0]["createdAt"] = 10**20

    jobs = lever.parse_postings(payload, walkme)

    assert len(jobs) == POSTINGS_IN_FIXTURE
    assert jobs[0].published_at is None


def test_malformed_posting_is_skipped_and_the_rest_kept(walkme: Company) -> None:
    payload = load_fixture(FIXTURE)
    payload[0]["text"] = None

    assert len(lever.parse_postings(payload, walkme)) == POSTINGS_IN_FIXTURE - 1


def test_error_object_instead_of_list_is_a_parse_error(walkme: Company) -> None:
    with pytest.raises(ParseError):
        lever.parse_postings({"ok": False, "error": "Document not found"}, walkme)


def test_empty_board_gives_no_jobs(walkme: Company) -> None:
    assert lever.parse_postings([], walkme) == []


def test_url_uses_host_of_company_region() -> None:
    us_company = Company(name="WalkMe", ats="lever", token="walkme")
    eu_company = Company(name="Example", ats="lever", token="example", region=Region.EU)

    assert lever.postings_url(us_company) == "https://api.lever.co/v0/postings/walkme"
    assert lever.postings_url(eu_company) == "https://api.eu.lever.co/v0/postings/example"
