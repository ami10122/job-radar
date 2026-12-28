"""Runs the stage 1 pipeline: load companies, fetch their jobs, filter, print.

Usage, from the repository root:
    python -m radar.main

Exits with status 1 if no company could be read at all, so a scheduled run
(GitHub Actions, stage 3) shows up as failed instead of quietly finding nothing.
"""

import logging
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from radar.companies import load_companies
from radar.http_client import FetchError
from radar.models import Company, Job
from radar.ranking import select_matches
from radar.report import format_report
from radar.sources import fetch_jobs
from radar.sources.parsing import ParseError

COMPANIES_FILE = Path(__file__).resolve().parent.parent / "companies.yaml"
"""The watched-companies list, at the repository root."""

DELAY_BETWEEN_COMPANIES_SECONDS = 1
"""Pause between two companies, so one run never sends a burst of requests.

Companies are fetched one after another on purpose: about 20 requests a few
times a day do not need concurrency, and sequential requests are kinder to
the shared Greenhouse host.
"""

EXIT_ALL_FAILED = 1
"""Process exit status when every company failed."""


@dataclass
class FetchResult:
    """Everything one run fetched: all jobs, and the companies that failed."""

    jobs: list[Job] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)
    """Company name -> reason it could not be read."""


def fetch_all(companies: list[Company], delay_seconds: float) -> FetchResult:
    """Fetch the jobs of every company, one after another.

    A company whose board cannot be read (FetchError, ParseError) is recorded
    in `failures`, and the run goes on with the next company. Any other
    exception is a bug in job-radar and is left to stop the run.
    """
    result = FetchResult()
    for index, company in enumerate(companies):
        if index > 0:
            time.sleep(delay_seconds)
        try:
            result.jobs.extend(fetch_jobs(company))
        except (FetchError, ParseError) as error:
            result.failures[company.name] = str(error)
    return result


def all_failed(companies: list[Company], result: FetchResult) -> bool:
    """True if there were companies to read and none of them could be read."""
    return bool(companies) and len(result.failures) == len(companies)


def main() -> None:
    """Run the pipeline once, print the report, and exit 1 if every company failed."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    companies = load_companies(COMPANIES_FILE)
    result = fetch_all(companies, DELAY_BETWEEN_COMPANIES_SECONDS)
    print(format_report(select_matches(result.jobs), result.failures))
    if all_failed(companies, result):
        sys.exit(EXIT_ALL_FAILED)


if __name__ == "__main__":
    main()
