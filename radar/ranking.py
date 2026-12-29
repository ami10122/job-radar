"""Picks the jobs to show and puts them in order."""

from radar.filters import matches_profile
from radar.models import Job


def select_matches(jobs: list[Job]) -> list[Job]:
    """Return the jobs that fit the profile, newest first (undated jobs last)."""
    matches = [job for job in jobs if matches_profile(job)]
    return sorted(matches, key=_newest_first_key)


def select_new(jobs: list[Job], known_ids: set[str]) -> list[Job]:
    """Return the jobs whose id is not in `known_ids`, keeping their order.

    "New" is decided by id only, never by date: a job's date can be earlier
    than the day it appeared (Lever's createdAt), or missing.
    """
    return [job for job in jobs if job.job_id not in known_ids]


def _newest_first_key(job: Job) -> tuple[bool, float]:
    """Sort key: dated jobs before undated ones, then by date, newest first.

    Sources store dates in UTC, so timestamps from different sources compare correctly.
    """
    if job.published_at is None:
        return (True, 0.0)
    return (False, -job.published_at.timestamp())
