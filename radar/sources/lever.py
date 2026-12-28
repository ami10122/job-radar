"""Reads open jobs from the Lever Postings API.

API reference: https://github.com/lever/postings-api
The postings endpoint needs no key. `mode=json` asks for JSON instead of HTML.
"""

from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from radar import http_client
from radar.models import Ats, Company, Job, Region
from radar.sources.parsing import (
    INVALID_DATE_ERRORS,
    RawJob,
    convert_each,
    log_invalid_date,
    require_type,
)

API_HOSTS = {
    Region.US: "https://api.lever.co",
    Region.EU: "https://api.eu.lever.co",
}
"""Base URL of the Postings API in each data region."""

POSTINGS_PATH = "/v0/postings/{token}"
"""Path that lists all open postings of one company."""

JSON_MODE_PARAMS = {"mode": "json"}
"""Query parameters that make the API answer in JSON."""

MILLISECONDS_PER_SECOND = 1000
"""Lever gives `createdAt` in milliseconds since the Unix epoch."""

LOCATION_SEPARATOR = " / "
"""Joins the locations of a posting that is open in more than one place."""


def fetch(company: Company) -> list[Job]:
    """Return every open posting on `company`'s Lever board."""
    payload = http_client.get_json(postings_url(company), params=JSON_MODE_PARAMS)
    return parse_postings(payload, company)


def postings_url(company: Company) -> str:
    """Return the API URL that lists `company`'s open postings (without query string)."""
    return API_HOSTS[company.region] + POSTINGS_PATH.format(token=quote(company.token))


def parse_postings(payload: Any, company: Company) -> list[Job]:
    """Turn a Lever postings response (a JSON list) into Job models.

    Raises:
        ParseError: the response is not a list (Lever sends an error object
            instead, for example when the company token is unknown).
    """
    require_type(payload, list, "a JSON list of postings")
    return convert_each(payload, company, _to_job)


def _to_job(posting: RawJob, company: Company) -> Job:
    """Turn one posting from the Lever response into a Job."""
    categories = posting.get("categories") or {}
    return Job(
        job_id=f"{Ats.LEVER}:{company.token}:{posting['id']}",
        company_name=company.name,
        title=posting["text"].strip(),
        location=_location_text(categories),
        country_code=posting.get("country"),
        department=categories.get("department"),
        url=posting["hostedUrl"],
        published_at=_parse_epoch_milliseconds(posting.get("createdAt")),
    )


def _location_text(categories: dict[str, Any]) -> str:
    """Return all locations of a posting as one string, such as "Tel Aviv / London"."""
    all_locations = categories.get("allLocations")
    if all_locations:
        return LOCATION_SEPARATOR.join(all_locations)
    return categories.get("location") or ""


def _parse_epoch_milliseconds(value: int | None) -> datetime | None:
    """Turn milliseconds since the Unix epoch into a UTC datetime.

    Returns None if there is no value or it is not a valid moment.
    """
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(value / MILLISECONDS_PER_SECOND, tz=UTC)
    except INVALID_DATE_ERRORS as error:
        log_invalid_date(value, error)
        return None
