"""Picks the jobs to show and puts them in order."""

from radar.filters import matches_profile
from radar.models import Job


def select_matches(jobs: list[Job]) -> list[Job]:
    """Return the jobs that fit the profile, newest first (undated jobs last)."""
    matches = [job for job in jobs if matches_profile(job)]
    return sorted(matches, key=_newest_first_key)


def _newest_first_key(job: Job) -> tuple[bool, float]:
    """Sort key: dated jobs before undated ones, then by date, newest first.

    Sources store dates in UTC, so timestamps from different sources compare correctly.
    """
    if job.published_at is None:
        return (True, 0.0)
    return (False, -job.published_at.timestamp())
