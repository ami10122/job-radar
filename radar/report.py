"""Formats the results of a run as text: a console report and a Telegram alert."""

from zoneinfo import ZoneInfo

from radar.models import Job
from radar.notify import AlertBlock

DISPLAY_TIME_ZONE = ZoneInfo("Asia/Jerusalem")
"""Dates are shown as they fall in Israel, whatever zone the source used."""

DATE_FORMAT = "%Y-%m-%d"
"""How a publication date is printed: year-month-day."""

UNKNOWN_DATE = "????-??-??"
"""Printed in place of the date when the source gave none. Has no words, because
the same job line appears in the English console report and the Hebrew alert."""

FIELD_SEPARATOR = " | "
"""Separates company, title, location and date on a job's first line."""

LINK_INDENT = "  "
"""Indent of a job's second line (its link), and of each failed company."""

ALERT_HEADER_ONE = "משרה חדשה אחת שמתאימה לך"
"""First block of a Telegram alert that carries one job. Alerts are in Hebrew, for the owner."""

ALERT_HEADER_MANY = "{count} משרות חדשות שמתאימות לך"
"""First block of a Telegram alert that carries several jobs."""

HELD_BACK_NOTE = "ועוד {count} משרות יישלחו בריצה הבאה."
"""Closes an alert that hit the per-run cap, so no one thinks the rest were dropped."""

FAILURE_NOTICE_HEADER = "לא הצלחתי לקרוא את דפי המשרות של:"
"""Heads the Telegram notice listing companies whose board failed in this run.
Sent only when a company starts failing; see radar/main.py."""

FAILURE_NOTICE_HINT = (
    "לא אזכיר את זה שוב כל עוד זה נמשך. "
    "אם זה לא מסתדר תוך כמה ימים, כנראה שהמזהה ב-companies.yaml השתנה."
)
"""Closes the failure notice: it will not repeat daily, and what a lasting failure usually means."""


def format_date(job: Job) -> str:
    """Return the job's publication date in Israel, or UNKNOWN_DATE."""
    if job.published_at is None:
        return UNKNOWN_DATE
    return job.published_at.astimezone(DISPLAY_TIME_ZONE).strftime(DATE_FORMAT)


def format_job(job: Job) -> str:
    """Return one job as a two-line block: what and where, then the link."""
    summary = FIELD_SEPARATOR.join((job.company_name, job.title, job.location, format_date(job)))
    return f"{summary}\n{LINK_INDENT}{job.url}"


def format_failures(failures: dict[str, str]) -> list[str]:
    """Return one indented "name: reason" line per failed company."""
    return [f"{LINK_INDENT}{name}: {reason}" for name, reason in failures.items()]


def format_report(new_matches: list[Job], match_count: int, failures: dict[str, str]) -> str:
    """Return the console summary of a run: new matching jobs, then failed companies.

    Args:
        new_matches: matching jobs not seen in any earlier run, in print order.
        match_count: all matching jobs open now, new or not.
        failures: company name -> reason, for companies that could not be read.
    """
    lines = [f"Matching jobs open now: {match_count}, new since the last run: {len(new_matches)}"]
    lines.extend(format_job(job) for job in new_matches)
    if failures:
        lines.append(f"\nCompanies that failed: {len(failures)}")
        lines.extend(format_failures(failures))
    return "\n".join(lines)


def format_alert(new_matches: list[Job], held_back: int = 0) -> list[AlertBlock]:
    """Return the blocks of a Telegram alert: a header, one block per job, then a note.

    Blocks are kept apart (not joined) so the sender can split a long alert
    between jobs, never inside one. Failed companies are not part of the
    alert; they get their own notice (format_failure_notice).

    Args:
        held_back: new jobs left for the next run because of the per-run cap.
    """
    blocks = [AlertBlock(_alert_header(len(new_matches)))]
    blocks.extend(AlertBlock(format_job(job), (job.job_id,)) for job in new_matches)
    if held_back:
        blocks.append(AlertBlock(HELD_BACK_NOTE.format(count=held_back)))
    return blocks


def _alert_header(job_count: int) -> str:
    """Return the alert's first line, in the grammatical form for `job_count` jobs."""
    if job_count == 1:
        return ALERT_HEADER_ONE
    return ALERT_HEADER_MANY.format(count=job_count)


def format_failure_notice(failures: dict[str, str]) -> str:
    """Return the Telegram notice about companies that could not be read this run."""
    return "\n".join([FAILURE_NOTICE_HEADER, *format_failures(failures), FAILURE_NOTICE_HINT])
