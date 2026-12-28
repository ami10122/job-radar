"""Formats the results of a run as plain text for the console."""

from zoneinfo import ZoneInfo

from radar.models import Job

DISPLAY_TIME_ZONE = ZoneInfo("Asia/Jerusalem")
"""Dates are shown as they fall in Israel, whatever zone the source used."""

DATE_FORMAT = "%Y-%m-%d"
"""How a publication date is printed: year-month-day."""

UNKNOWN_DATE = "date unknown"
"""Printed in place of the date when the source gave none."""
FIELD_SEPARATOR = " | "
"""Separates company, title, location and date on a job's first line."""

LINK_INDENT = "  "
"""Indent of a job's second line (its link), so jobs read as blocks."""


def format_date(job: Job) -> str:
    """Return the job's publication date in Israel, or UNKNOWN_DATE."""
    if job.published_at is None:
        return UNKNOWN_DATE
    return job.published_at.astimezone(DISPLAY_TIME_ZONE).strftime(DATE_FORMAT)


def format_job(job: Job) -> str:
    """Return one job as a two-line block: what and where, then the link."""
    summary = FIELD_SEPARATOR.join((job.company_name, job.title, job.location, format_date(job)))
    return f"{summary}\n{LINK_INDENT}{job.url}"


def format_report(matches: list[Job], failures: dict[str, str]) -> str:
    """Return the full run summary: matching jobs first, then companies that failed.

    Args:
        matches: jobs that fit the profile, in the order to print them.
        failures: company name -> reason, for companies that could not be read.
    """
    lines = [f"Matching jobs: {len(matches)}"]
    lines.extend(format_job(job) for job in matches)
    if failures:
        lines.append(f"\nCompanies that failed: {len(failures)}")
        lines.extend(f"{LINK_INDENT}{name}: {reason}" for name, reason in failures.items())
    return "\n".join(lines)
