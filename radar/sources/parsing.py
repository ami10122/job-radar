"""Helpers every source uses to turn a raw API response into Job models.

A response is trusted one job at a time: a single malformed job (a null
location, a missing title) is skipped and logged, so it costs that one job
and not the whole company. A response of the wrong overall shape (an error
object where a list was expected) cannot be read at all, and raises
ParseError, which the pipeline reports for that company.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from radar.models import Company, Job

logger = logging.getLogger(__name__)
"""Logs skipped jobs as warnings (stderr), without stopping the run."""

RawJob = dict[str, Any]
"""One job object exactly as the API returned it, before conversion."""

JobConverter = Callable[[RawJob, Company], Job]
"""A source's function that turns one RawJob into a Job."""

MALFORMED_JOB_ERRORS = (KeyError, TypeError, AttributeError, ValueError)
"""What converting one job raises when a field is missing, null, or of the wrong type.

ValueError also covers pydantic's ValidationError, which is a subclass of it.
"""


INVALID_DATE_ERRORS = (ValueError, TypeError, OverflowError, OSError)
"""What parsing a malformed or out-of-range date raises.

A bad date costs only the date (it becomes None), not the whole job.
"""


class ParseError(Exception):
    """A response does not have the overall shape a source expects."""


def require_type(payload: Any, expected_type: type, description: str) -> None:
    """Raise ParseError unless `payload` is an instance of `expected_type`.

    Args:
        description: what the payload should be, for the error message,
            for example "a JSON object with a 'jobs' list".
    """
    if not isinstance(payload, expected_type):
        raise ParseError(f"expected {description}, got {type(payload).__name__}")


def convert_each(raw_jobs: list[RawJob], company: Company, converter: JobConverter) -> list[Job]:
    """Convert every raw job with `converter`, skipping and logging the malformed ones.

    Raises:
        ParseError: there were jobs, and not one of them could be converted.
            That points at a changed API or a bug in the converter, not at
            one bad job, so it must show up as a failed company.
    """
    jobs = []
    for raw_job in raw_jobs:
        try:
            jobs.append(converter(raw_job, company))
        except MALFORMED_JOB_ERRORS as error:
            _log_skipped(company, raw_job, error)
    if raw_jobs and not jobs:
        raise ParseError(f"all {len(raw_jobs)} jobs were malformed")
    return jobs


def _log_skipped(company: Company, raw_job: Any, error: Exception) -> None:
    """Log which job was skipped and why, so the cause can be found in the log."""
    job_id = raw_job.get("id") if isinstance(raw_job, dict) else None
    logger.warning(
        "%s: skipped job %s (%s: %s)", company.name, job_id, type(error).__name__, error
    )


def log_invalid_date(value: Any, error: Exception) -> None:
    """Log a date that could not be parsed and was left empty."""
    logger.warning("ignored invalid date %r (%s)", value, type(error).__name__)


def as_utc(moment: datetime) -> datetime:
    """Return `moment` in UTC. A moment with no time zone is taken to be UTC already."""
    if moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)
