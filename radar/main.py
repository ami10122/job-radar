"""Runs the pipeline once: fetch, filter, remember, announce what is new.

Usage, from the repository root:
    python -m radar.main             # full run: save to the store, alert on Telegram
    python -m radar.main --dry-run   # print only: no alert, no file written

Order of a full run: every fetched job is saved first; then the matching
jobs that were never announced are sent, and each is marked as announced
once Telegram accepted its message (see radar/announce.py). A crash or a
failed message therefore causes, at worst, a repeated alert, never a lost one.

Exit status:
    0  success
    1  no company could be read at all
    2  the Telegram alert could not be (fully) sent; the rest goes out next run
    3  Telegram is not configured, so a full run refuses to start
A scheduled run (stage 3) then shows up as failed instead of quietly doing nothing.
"""

import argparse
import logging
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum

from radar.announce import announce
from radar.companies import load_companies
from radar.http_client import HttpError
from radar.models import Company, Job
from radar.paths import COMPANIES_FILE, STORE_FILE
from radar.ranking import select_matches, select_new
from radar.report import format_report
from radar.settings import TelegramSettings, load_environment, load_telegram_settings
from radar.sources import fetch_jobs
from radar.sources.parsing import ParseError
from radar.store import announced_job_ids, open_store, open_store_read_only, save_jobs

DELAY_BETWEEN_COMPANIES_SECONDS = 1
"""Pause between two companies, so one run never sends a burst of requests.

Companies are fetched one after another on purpose: about 20 requests a few
times a day do not need concurrency, and sequential requests are kinder to
the shared Greenhouse host.
"""



class ExitStatus(IntEnum):
    """What the process exit status of a run means."""

    OK = 0
    """The run finished, and every new match was announced."""

    ALL_FAILED = 1
    """No company could be read at all."""

    ALERT_FAILED = 2
    """The Telegram alert was not fully sent; the rest goes out on the next run."""

    NOT_CONFIGURED = 3
    """Telegram is not configured, so a full run refused to start."""


@dataclass
class FetchResult:
    """Everything one run fetched: all jobs, and the companies that failed."""

    jobs: list[Job] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)
    """Company name -> reason it could not be read."""


def fetch_all(companies: list[Company], delay_seconds: float) -> FetchResult:
    """Fetch the jobs of every company, one after another.

    A company whose board cannot be read (HttpError, ParseError) is recorded
    in `failures`, and the run goes on with the next company. Any other
    exception is a bug in job-radar and is left to stop the run.
    """
    result = FetchResult()
    for index, company in enumerate(companies):
        if index > 0:
            time.sleep(delay_seconds)
        try:
            result.jobs.extend(fetch_jobs(company))
        except (HttpError, ParseError) as error:
            result.failures[company.name] = str(error)
    return result


def all_failed(companies: list[Company], result: FetchResult) -> bool:
    """True if there were companies to read and none of them could be read."""
    return bool(companies) and len(result.failures) == len(companies)


def report_new_matches(
    matches: list[Job], failures: dict[str, str], connection: sqlite3.Connection | None
) -> list[Job]:
    """Find the matches never announced, print the run's report, and return those matches.

    Shared by the dry run and the full run, so both always agree on what is new.
    """
    new_matches = select_new(matches, announced_job_ids(connection))
    print(format_report(new_matches, len(matches), failures))
    return new_matches


def preview(result: FetchResult) -> None:
    """Dry run: print what a full run would announce, reading the store without changing it."""
    connection = open_store_read_only(STORE_FILE)
    try:
        report_new_matches(select_matches(result.jobs), result.failures, connection)
    finally:
        if connection is not None:
            connection.close()


def remember_and_announce(result: FetchResult, settings: TelegramSettings) -> bool:
    """Full run: save every fetched job, announce the new matches, print the report.

    Returns:
        True if every new match was announced.
    """
    matches = select_matches(result.jobs)
    connection = open_store(STORE_FILE)
    try:
        save_jobs(connection, result.jobs, {job.job_id for job in matches}, seen_at=datetime.now(UTC))
        new_matches = report_new_matches(matches, result.failures, connection)
        outcome = announce(settings, connection, new_matches)
    finally:
        connection.close()
    if outcome.error:
        logging.error("Telegram alert stopped after %d jobs: %s", outcome.announced_count, outcome.error)
        return False
    return True


def run(dry_run: bool) -> ExitStatus:
    """Run the pipeline once and return the process exit status."""
    settings = None
    if not dry_run:
        settings = load_telegram_settings()
        if settings is None:
            logging.error("Telegram is not configured (see .env.example); nothing was fetched or saved")
            return ExitStatus.NOT_CONFIGURED
    companies = load_companies(COMPANIES_FILE)
    result = fetch_all(companies, DELAY_BETWEEN_COMPANIES_SECONDS)
    if settings is None:
        preview(result)
    elif not remember_and_announce(result, settings):
        return ExitStatus.ALERT_FAILED
    return ExitStatus.ALL_FAILED if all_failed(companies, result) else ExitStatus.OK


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    """Read the command-line options."""
    parser = argparse.ArgumentParser(description="Find new student and junior roles in Israel.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the results only: send no alert and write no file",
    )
    return parser.parse_args(arguments)


def main() -> None:
    """Entry point: read the options and the environment, run once, exit with the status."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    load_environment()
    sys.exit(run(parse_arguments(sys.argv[1:]).dry_run))


if __name__ == "__main__":
    main()
