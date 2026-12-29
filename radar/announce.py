"""Sends the alert for new matching jobs, and records each job once it was delivered.

Jobs are marked as announced message by message, right after Telegram
accepts each one, with the time it was accepted. If message 2 of 3 fails,
the jobs of message 1 stay announced and only the rest are sent next run.

Two cases can still repeat a message on the next run, by design, because a
duplicate is better than a job that is never announced:
- Telegram accepted it, but its answer was lost (a read timeout);
- Telegram accepted it, but recording that in the store failed.
"""

import logging
import sqlite3
import time
from dataclasses import dataclass
from datetime import UTC, datetime

from radar.http_client import HttpError
from radar.models import Job
from radar.notify import MESSAGE_LENGTH_BUDGET, Message, pack_blocks, send_text
from radar.report import format_alert
from radar.settings import TelegramSettings
from radar.store import mark_announced

SECONDS_BETWEEN_MESSAGES = 1
"""Telegram asks bots to send at most about one message per second to one chat."""

MAX_JOBS_PER_ALERT = 100
"""Most jobs one run announces. Insurance against a filter that suddenly matches
hundreds of jobs: the rest are not lost, they stay unannounced for the next run."""


@dataclass(frozen=True)
class AnnounceResult:
    """How an announcement went."""

    announced_count: int
    """Jobs whose message Telegram accepted and the store recorded."""

    error: str | None = None
    """Why sending stopped early, or None if every message went out."""


def announce(
    settings: TelegramSettings,
    connection: sqlite3.Connection,
    new_matches: list[Job],
    pause_seconds: float = SECONDS_BETWEEN_MESSAGES,
) -> AnnounceResult:
    """Send up to MAX_JOBS_PER_ALERT of `new_matches` to Telegram, marking each delivered job."""
    if not new_matches:
        return AnnounceResult(announced_count=0)
    messages = pack_blocks(format_alert(new_matches[:MAX_JOBS_PER_ALERT]), MESSAGE_LENGTH_BUDGET)
    announced_count = 0
    for index, message in enumerate(messages):
        if index > 0:
            time.sleep(pause_seconds)
        error = _deliver(settings, connection, message)
        if error:
            return AnnounceResult(announced_count, error=error)
        announced_count += len(message.job_ids)
    return AnnounceResult(announced_count)


def _deliver(settings: TelegramSettings, connection: sqlite3.Connection, message: Message) -> str | None:
    """Send one message, then mark its jobs as announced; return why it failed, or None."""
    try:
        send_text(settings, message.text)
    except HttpError as error:
        return str(error)
    try:
        mark_announced(connection, message.job_ids, announced_at=datetime.now(UTC))
    except sqlite3.Error as error:
        logging.error("message sent, but recording it failed; it will be sent again: %s", error)
        return f"store error: {type(error).__name__}"
    return None
