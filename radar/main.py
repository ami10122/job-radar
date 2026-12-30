"""Runs the pipeline once: fetch, filter, announce what is new, update the memory.

Usage, from the repository root:
    python -m radar.main             # full run: Telegram messages + memory update
    python -m radar.main --dry-run   # print only: no message, no file written

A full run:
    1. fetches every company's open jobs;
    2. sends the matching jobs it does not remember (see radar/memory.py),
       then a notice if a company's board started failing since the last run;
    3. rewrites the memory files: sightings counted, closed jobs forgotten,
       delivered jobs added, the list of failing boards updated.
The memory is written even when sending stopped halfway or the run crashed
while sending, so the jobs that did arrive are never sent again.

Exit status:
    0  success, even if some companies failed (a notice says when one starts failing)
    1  no company could be read at all
    2  a Telegram message could not be sent; the rest goes out next run
    3  Telegram is not configured, so a full run refuses to start
A scheduled run (radar's GitHub Actions workflow) then shows up as failed.
"""

import argparse
import logging
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum

from radar.announce import announce
from radar.companies import load_companies
from radar.http_client import HttpError
from radar.memory import (
    newly_failing,
    remember,
    select_new,
    unread_boards,
    unread_prefixes,
    update_sightings,
)
from radar.models import AnnouncedJob, Company, Job
from radar.paths import COMPANIES_FILE, FAILED_BOARDS_FILE, MEMORY_FILE
from radar.ranking import select_matches
from radar.report import format_report
from radar.settings import TelegramSettings, load_environment, load_telegram_settings
from radar.sources import fetch_jobs
from radar.sources.parsing import ParseError
from radar.store import load_announced, load_failed_boards, save_announced, save_failed_boards

DELAY_BETWEEN_COMPANIES_SECONDS = 1
"""Pause between two companies, so one run never sends a burst of requests.

Companies are fetched one after another on purpose: about 20 requests once a
day do not need concurrency, and sequential requests are kinder to the
shared Greenhouse host.
"""


class ExitStatus(IntEnum):
    """What the process exit status of a run means."""

    OK = 0
    """The run finished, and every message was sent."""

    ALL_FAILED = 1
    """No company could be read at all."""

    ALERT_FAILED = 2
    """A Telegram message could not be sent; what is left goes out on the next run."""

    NOT_CONFIGURED = 3
    """Telegram is not configured, so a full run refused to start."""


@dataclass
class FetchResult:
    """Everything one run fetched: all jobs, and the companies that failed."""

    jobs: list[Job] = field(default_factory=list)
    failures: dict[str, str] = field(default_factory=dict)
    """Company name -> reason its board could not be read."""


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
    result: FetchResult, unread: dict[str, str], remembered: dict[str, AnnouncedJob]
) -> list[Job]:
    """Find the matching jobs not remembered, print the run's report, and return them.

    Shared by the dry run and the full run, so both always agree on what is new.
    """
    matches = select_matches(result.jobs)
    new_matches = select_new(matches, remembered)
    print(format_report(new_matches, len(matches), unread))
    return new_matches


def preview(companies: list[Company], result: FetchResult) -> None:
    """Dry run: print what a full run would announce, without sending or writing."""
    remembered = load_announced(MEMORY_FILE)
    unread = unread_boards(companies, result.jobs, result.failures, remembered)
    report_new_matches(result, unread, remembered)


def announce_and_remember(
    companies: list[Company], result: FetchResult, settings: TelegramSettings
) -> bool:
    """Full run: send the new matches and any new failure notice, then update the memory.

    Returns:
        True if every message was sent.
    """
    remembered = load_announced(MEMORY_FILE)
    unread = unread_boards(companies, result.jobs, result.failures, remembered)
    new_matches = report_new_matches(result, unread, remembered)
    to_report = newly_failing(unread, load_failed_boards(FAILED_BOARDS_FILE))
    delivered: list[Job] = []
    try:
        outcome = announce(settings, new_matches, to_report, delivered)
    except BaseException:
        _save_memory_after_crash(companies, result, remembered, unread, delivered)
        raise
    _save_memory(companies, result, remembered, unread, delivered)
    if outcome.notice_sent or not to_report:
        save_failed_boards(FAILED_BOARDS_FILE, unread)
    if outcome.error:
        logging.error("Telegram stopped after %d jobs: %s", len(delivered), outcome.error)
        return False
    return True


def _save_memory(
    companies: list[Company],
    result: FetchResult,
    remembered: dict[str, AnnouncedJob],
    unread: dict[str, str],
    delivered: list[Job],
) -> None:
    """Write the memory after this run: sightings counted, closed jobs gone, delivered added."""
    still_open = update_sightings(remembered, result.jobs, unread_prefixes(companies, unread))
    updated = remember(still_open, delivered, announced_on=datetime.now(UTC).date())
    save_announced(MEMORY_FILE, updated.values())


def _save_memory_after_crash(
    companies: list[Company],
    result: FetchResult,
    remembered: dict[str, AnnouncedJob],
    unread: dict[str, str],
    delivered: list[Job],
) -> None:
    """Save what was delivered before a crash, without hiding the crash itself.

    If saving fails too, that failure is only logged, so the traceback the
    run ends with still shows the original error.
    """
    try:
        _save_memory(companies, result, remembered, unread, delivered)
    except Exception:
        logging.exception("could not save the memory after a crash")


def run(dry_run: bool) -> ExitStatus:
    """Run the pipeline once and return the process exit status."""
    settings = None
    if not dry_run:
        settings = load_telegram_settings()
        if settings is None:
            logging.error("Telegram is not configured (see .env.example); nothing was done")
            return ExitStatus.NOT_CONFIGURED
    companies = load_companies(COMPANIES_FILE)
    result = fetch_all(companies, DELAY_BETWEEN_COMPANIES_SECONDS)
    if dry_run:
        preview(companies, result)
    elif not announce_and_remember(companies, result, settings):
        return ExitStatus.ALERT_FAILED
    return ExitStatus.ALL_FAILED if all_failed(companies, result) else ExitStatus.OK


def parse_arguments(arguments: list[str]) -> argparse.Namespace:
    """Read the command-line options."""
    parser = argparse.ArgumentParser(description="Find new student and junior roles in Israel.")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="print the results only: send no message and write no file",
    )
    return parser.parse_args(arguments)


def main() -> None:
    """Entry point: read the options and the environment, run once, exit with the status."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    load_environment()
    sys.exit(run(parse_arguments(sys.argv[1:]).dry_run))


if __name__ == "__main__":
    main()
