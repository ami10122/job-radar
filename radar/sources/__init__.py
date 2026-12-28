"""Job sources: one module per applicant tracking system.

Each source module exposes `fetch(company) -> list[Job]`. This package maps
each ATS to its module, so the pipeline can fetch any company the same way,
and adding a new ATS means adding a module and one line in SOURCES.
"""

from collections.abc import Callable

from radar.models import Ats, Company, Job
from radar.sources import greenhouse, lever

Fetcher = Callable[[Company], list[Job]]
"""A source's fetch function: one company in, all its open jobs out."""

SOURCES: dict[Ats, Fetcher] = {
    Ats.GREENHOUSE: greenhouse.fetch,
    Ats.LEVER: lever.fetch,
}
"""The fetch function of every supported ATS. Every member of Ats must be here."""


def fetch_jobs(company: Company) -> list[Job]:
    """Return every open job of `company`, read from its applicant tracking system.

    Raises:
        FetchError: the board could not be reached or answered with an error.
        ParseError: the board answered with an unexpected shape.
    """
    return SOURCES[company.ats](company)
