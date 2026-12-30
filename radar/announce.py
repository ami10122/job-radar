"""Sends a run's Telegram messages: the new matching jobs, then any failure notice.

Jobs are sent in messages packed under Telegram's length limit, one message
per second. Each job whose message Telegram accepted is appended to the
caller's `delivered` list at once, so the caller can save its memory even if
sending stops halfway, or an unexpected error stops the run: if message 2 of
3 fails, the jobs of message 1 count as announced, and the rest are sent again
on the next run.

One case can repeat a message on the next run, by design: Telegram accepted
it, but its answer was lost (a read timeout). A duplicate is better than a
job that is never announced.
"""

import time
from dataclasses import dataclass

from radar.http_client import HttpError
from radar.models import Job
from radar.notify import MESSAGE_LENGTH_BUDGET, pack_blocks, send_text
from radar.report import format_alert, format_failure_notice
from radar.settings import TelegramSettings

SECONDS_BETWEEN_MESSAGES = 1
"""Telegram asks bots to send at most about one message per second to one chat."""

MAX_JOBS_PER_ALERT = 100
"""Most jobs one run announces. Insurance against a filter that suddenly matches
hundreds of jobs: the rest are not lost, they are announced by the next runs."""


@dataclass(frozen=True)
class AnnounceResult:
    """How a run's messages went."""

    notice_sent: bool
    """True if there was a failure notice and Telegram accepted it."""

    error: str | None = None
    """Why sending stopped early, or None if every message went out."""


def announce(
    settings: TelegramSettings,
    new_matches: list[Job],
    failures_to_report: dict[str, str],
    delivered: list[Job],
    pause_seconds: float = SECONDS_BETWEEN_MESSAGES,
) -> AnnounceResult:
    """Send up to MAX_JOBS_PER_ALERT new matches, then a notice about `failures_to_report`.

    Args:
        failures_to_report: company name -> reason; empty for no notice.
        delivered: filled in as messages are accepted (see the module docstring).
    """
    jobs_by_id = {job.job_id: job for job in new_matches}
    messages = _job_messages(new_matches)
    if failures_to_report:
        messages.append((format_failure_notice(failures_to_report), ()))
    for index, (text, job_ids) in enumerate(messages):
        if index > 0:
            time.sleep(pause_seconds)
        try:
            send_text(settings, text)
        except HttpError as error:
            return AnnounceResult(notice_sent=False, error=str(error))
        delivered.extend(jobs_by_id[job_id] for job_id in job_ids)
    return AnnounceResult(notice_sent=bool(failures_to_report))


def _job_messages(jobs: list[Job]) -> list[tuple[str, tuple[str, ...]]]:
    """Return (text, job ids) for each message announcing the first MAX_JOBS_PER_ALERT `jobs`."""
    if not jobs:
        return []
    sent_now = jobs[:MAX_JOBS_PER_ALERT]
    blocks = format_alert(sent_now, held_back=len(jobs) - len(sent_now))
    messages = pack_blocks(blocks, MESSAGE_LENGTH_BUDGET)
    return [(message.text, message.job_ids) for message in messages]
