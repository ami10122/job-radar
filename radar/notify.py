"""Talks to the Telegram Bot API: builds its URLs, packs text into messages, sends them.

API reference: https://core.telegram.org/bots/api#sendmessage
Messages go as plain text (no parse_mode), so job titles never need
escaping; Telegram still turns the job links into tappable links.
"""

from dataclasses import dataclass

from radar import http_client
from radar.http_client import HttpError
from radar.settings import TelegramSettings

API_BASE = "https://api.telegram.org"
"""Base URL of the Telegram Bot API."""

METHOD_PATH = "/bot{token}/{method}"
"""Path of a Bot API method. The bot token is part of the path."""

SEND_MESSAGE = "sendMessage"
"""Bot API method that sends a text message."""

GET_UPDATES = "getUpdates"
"""Bot API method that returns the messages the bot received recently."""

TELEGRAM_MAX_MESSAGE_LENGTH = 4096
"""Longest text Telegram accepts in one message."""

LENGTH_SAFETY_MARGIN = 96
"""Room left under the limit: Telegram counts some characters (such as emoji)
as two, where Python's len counts one."""

MESSAGE_LENGTH_BUDGET = TELEGRAM_MAX_MESSAGE_LENGTH - LENGTH_SAFETY_MARGIN
"""Longest message this module builds, in Python characters."""

BLOCK_SEPARATOR = "\n\n"
"""Blank line between two blocks (a header or a job) inside one message."""

ELLIPSIS = "…"
"""Marks where an oversized block was cut."""


@dataclass(frozen=True)
class AlertBlock:
    """A piece of an alert that must not be split: a header, or one job with its link."""

    text: str
    job_ids: tuple[str, ...] = ()
    """The jobs this block announces (none for a header)."""


@dataclass(frozen=True)
class Message:
    """One Telegram message, and the jobs it announces."""

    text: str
    job_ids: tuple[str, ...]


def method_url(token: str, method: str) -> str:
    """Return the URL of Bot API `method` for the bot with `token`."""
    return API_BASE + METHOD_PATH.format(token=token, method=method)


def pack_blocks(blocks: list[AlertBlock], max_length: int) -> list[Message]:
    """Join `blocks` into messages of at most `max_length` characters, in order.

    A block is never split between two messages, so a job and its link
    always arrive together. A single block longer than `max_length` is cut
    (see fit_block), since Telegram would refuse it whole.
    """
    if max_length <= len(BLOCK_SEPARATOR):
        raise ValueError(f"max_length must be more than {len(BLOCK_SEPARATOR)}")
    messages: list[Message] = []
    text, job_ids = "", ()
    for block in blocks:
        block_text = fit_block(block.text, max_length)
        candidate = f"{text}{BLOCK_SEPARATOR}{block_text}" if text else block_text
        if len(candidate) > max_length:
            messages.append(Message(text, job_ids))
            text, job_ids = block_text, block.job_ids
        else:
            text, job_ids = candidate, job_ids + block.job_ids
    if text:
        messages.append(Message(text, job_ids))
    return messages


def fit_block(text: str, max_length: int) -> str:
    """Return `text` cut to `max_length` characters, keeping its last line whole.

    A job block ends with its link, and a cut link is useless, so the cut
    falls in the lines before it.
    """
    if len(text) <= max_length:
        return text
    head, separator, last_line = text.rpartition("\n")
    room_for_head = max_length - len(separator) - len(last_line) - len(ELLIPSIS)
    if not separator or room_for_head < 0:
        return text[: max_length - len(ELLIPSIS)] + ELLIPSIS
    return head[:room_for_head] + ELLIPSIS + separator + last_line


def send_text(settings: TelegramSettings, text: str) -> None:
    """Send one plain-text message to the configured chat.

    Raises:
        HttpError: Telegram could not be reached, refused the message, or
            answered without "ok": true.
    """
    answer = http_client.post_json(
        method_url(settings.bot_token, SEND_MESSAGE),
        {"chat_id": settings.chat_id, "text": text, "link_preview_options": {"is_disabled": True}},
    )
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        raise HttpError("Telegram did not accept the message")
