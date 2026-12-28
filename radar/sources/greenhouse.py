"""Reads open jobs from the Greenhouse Job Board API.

API reference: https://developers.greenhouse.io/job-board.html
The list endpoint needs no key. It is called without `content=true`, because
that option adds each job's full description and multiplies the response
size, while stage 1 filters on title and location only. The cost is that the
list has no department, so `Job.department` stays empty for Greenhouse.
"""

from datetime import datetime
from typing import Any
from urllib.parse import quote

from radar import http_client
from radar.models import Ats, Company, Job, Region
from radar.sources.parsing import (
    INVALID_DATE_ERRORS,
    RawJob,
    as_utc,
    convert_each,
    log_invalid_date,
    require_type,
)

API_HOSTS = {
    Region.US: "https://boards-api.greenhouse.io",
    Region.EU: "https://boards-api.eu.greenhouse.io",
}
"""Base URL of the Job Board API in each data region."""

JOBS_PATH = "/v1/boards/{token}/jobs"
"""Path that lists all open jobs of one board."""

JOBS_KEY = "jobs"
"""Key of the job list inside the response object."""


def fetch(company: Company) -> list[Job]:
    """Return every open job on `company`'s Greenhouse board."""
    payload = http_client.get_json(jobs_url(company))
    return parse_jobs(payload, company)


def jobs_url(company: Company) -> str:
    """Return the API URL that lists `company`'s open jobs."""
    return API_HOSTS[company.region] + JOBS_PATH.format(token=quote(company.token))


def parse_jobs(payload: Any, company: Company) -> list[Job]:
    """Turn a Greenhouse jobs response into Job models.

    Raises:
        ParseError: the response is not an object holding a list of jobs.
    """
    require_type(payload, dict, f"a JSON object with a '{JOBS_KEY}' list")
    raw_jobs = payload.get(JOBS_KEY)
    require_type(raw_jobs, list, f"a '{JOBS_KEY}' list")
    return convert_each(raw_jobs, company, _to_job)


def _to_job(raw_job: RawJob, company: Company) -> Job:
    """Turn one job object from the Greenhouse response into a Job."""
    return Job(
        job_id=f"{Ats.GREENHOUSE}:{company.token}:{raw_job['id']}",
        company_name=company.name,
        title=raw_job["title"].strip(),
        location=raw_job["location"]["name"],
        url=raw_job["absolute_url"],
        published_at=_parse_timestamp(raw_job.get("first_published")),
    )


def _parse_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO 8601 timestamp such as "2026-10-28T11:27:32-04:00", into UTC.

    Returns None if there is no value or it is not a valid timestamp.
    """
    if not value:
        return None
    try:
        return as_utc(datetime.fromisoformat(value))
    except INVALID_DATE_ERRORS as error:
        log_invalid_date(value, error)
        return None
