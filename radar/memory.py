"""Decides what job-radar remembers: which jobs are new, which to add, which to forget.

The rules, all pure functions (no files, no network):
- A matching job is new if it is not remembered. "New" is decided by id,
  never by date, so a job that starts to match later (retitled, moved to
  Israel, caught by an improved filter) is still announced.
- A job is remembered once Telegram accepted the message that carried it.
- A remembered job is forgotten only after its board was read
  FORGET_AFTER_MISSING_RUNS runs in a row without it. One missing run is not
  enough: boards sometimes hide a posting for a day while it is edited, and
  forgetting it then would announce it again when it comes back.
- A board that was not read (it failed, or answered with no jobs at all
  while we remember some of its jobs) tells nothing, so its jobs are kept
  as they are.

Which board a remembered job belongs to is read from its job_id prefix
(Company.job_id_prefix), so renaming a company in companies.yaml is safe.
"""

from collections.abc import Iterable
from datetime import date

from radar.models import AnnouncedJob, Company, Job

EMPTY_BOARD_REASON = "the board answered with no jobs at all"
"""Why a board counts as unread when it lists nothing though we remember some of its jobs."""

FORGET_AFTER_MISSING_RUNS = 3
"""Reads of a board in a row without a job before the job is forgotten. With the
one scheduled run a day that is three days; a run started by hand counts too."""


def select_new(matches: list[Job], remembered: dict[str, AnnouncedJob]) -> list[Job]:
    """Return the matching jobs that are not remembered, keeping their order."""
    return [job for job in matches if job.job_id not in remembered]


def empty_boards_with_memory(
    companies: list[Company], open_jobs: Iterable[Job], remembered: dict[str, AnnouncedJob]
) -> list[Company]:
    """Return the companies whose board answered with no jobs, though we remember some.

    A board that suddenly lists nothing has usually moved (its token changed)
    rather than closed every role at once, so it is treated as unread.
    """
    boards_with_jobs = {_board_prefix(job.job_id) for job in open_jobs}
    return [
        company
        for company in companies
        if company.job_id_prefix not in boards_with_jobs
        and any(job_id.startswith(company.job_id_prefix) for job_id in remembered)
    ]


def unread_boards(
    companies: list[Company],
    open_jobs: list[Job],
    failures: dict[str, str],
    remembered: dict[str, AnnouncedJob],
) -> dict[str, str]:
    """Return company name -> reason, for every board this run could not trust.

    That is each board that failed, plus each board that answered with no jobs
    while we remember some of its jobs (see empty_boards_with_memory).
    """
    empty = empty_boards_with_memory(companies, open_jobs, remembered)
    return {**failures, **{company.name: EMPTY_BOARD_REASON for company in empty}}


def newly_failing(unread: dict[str, str], failing_before: set[str]) -> dict[str, str]:
    """Return the unread boards that were not failing in the last run.

    Only these get a Telegram notice, so a board that stays broken is
    reported once, not every day.
    """
    return {name: reason for name, reason in unread.items() if name not in failing_before}


def unread_prefixes(companies: list[Company], unread: dict[str, str]) -> set[str]:
    """Return the job_id prefixes of the companies in `unread`."""
    return {company.job_id_prefix for company in companies if company.name in unread}


def update_sightings(
    remembered: dict[str, AnnouncedJob],
    open_jobs: Iterable[Job],
    unread_prefixes: set[str],
) -> dict[str, AnnouncedJob]:
    """Return the remembered jobs after this run's sightings, without the closed ones.

    Args:
        open_jobs: every job fetched this run, from the boards that were read.
        unread_prefixes: job_id prefixes of the boards that were not read.
    """
    open_ids = {job.job_id for job in open_jobs}
    updated: dict[str, AnnouncedJob] = {}
    for job_id, job in remembered.items():
        if _on_unread_board(job_id, unread_prefixes):
            updated[job_id] = job
        elif job_id in open_ids:
            updated[job_id] = _with_missing_runs(job, 0)
        elif job.missing_runs + 1 < FORGET_AFTER_MISSING_RUNS:
            updated[job_id] = _with_missing_runs(job, job.missing_runs + 1)
    return updated


def remember(
    remembered: dict[str, AnnouncedJob], delivered: Iterable[Job], announced_on: date
) -> dict[str, AnnouncedJob]:
    """Return `remembered` with the `delivered` jobs added, as announced on `announced_on`."""
    added = {
        job.job_id: AnnouncedJob(
            job_id=job.job_id,
            company_name=job.company_name,
            announced_on=announced_on,
            title=job.title,
            url=str(job.url),
        )
        for job in delivered
    }
    return {**remembered, **added}


def _board_prefix(job_id: str) -> str:
    """Return the job_id prefix of the board `job_id` belongs to ("ats:token:").

    A job's own id in its ATS never holds a ":" (Greenhouse uses numbers,
    Lever UUIDs), so the prefix is everything up to the last ":".
    """
    return job_id.rpartition(":")[0] + ":"


def _on_unread_board(job_id: str, unread_prefixes: set[str]) -> bool:
    """True if `job_id` belongs to one of the boards that were not read."""
    return any(job_id.startswith(prefix) for prefix in unread_prefixes)


def _with_missing_runs(job: AnnouncedJob, missing_runs: int) -> AnnouncedJob:
    """Return `job` with its missing-runs count set (the same object if unchanged)."""
    if job.missing_runs == missing_runs:
        return job
    return job.model_copy(update={"missing_runs": missing_runs})
