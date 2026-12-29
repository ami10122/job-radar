"""One-off setup helper: finds the chat id for TELEGRAM_CHAT_ID, and tests the bot.

Usage, from the repository root:
    1. Put TELEGRAM_BOT_TOKEN in .env.
    2. Open your bot in Telegram and send it any message.
    3. python -m radar.telegram_chat_id               # prints the chat id
    4. Put TELEGRAM_CHAT_ID in .env.
    5. python -m radar.telegram_chat_id --send-test   # sends one test message

API reference: https://core.telegram.org/bots/api#getupdates
"""

import argparse
import logging
import sys
from typing import Any

from radar import http_client
from radar.http_client import HttpError
from radar.notify import GET_UPDATES, method_url, send_text
from radar.settings import (
    BOT_TOKEN_VARIABLE,
    CHAT_ID_VARIABLE,
    load_bot_token,
    load_environment,
    load_telegram_settings,
)

TEST_MESSAGE = "job-radar מחובר. מכאן יגיעו ההתראות על משרות חדשות."
"""Sent by --send-test, to prove the token and the chat id are right."""

EXIT_OK = 0
"""Process exit status when the step worked."""

EXIT_FAILED = 1
"""Process exit status when something is missing or Telegram refused."""


def chats_in_updates(updates: list[dict[str, Any]]) -> dict[int, str]:
    """Return chat id -> a readable name, for every chat that sent the bot a message."""
    chats: dict[int, str] = {}
    for update in updates:
        chat = (update.get("message") or {}).get("chat")
        if chat:
            chats[chat["id"]] = _chat_name(chat)
    return chats


def _chat_name(chat: dict[str, Any]) -> str:
    """Return the best human-readable name Telegram gives for `chat`."""
    return chat.get("username") or chat.get("title") or chat.get("first_name", "")


def print_chat_ids() -> int:
    """Print the chats that wrote to the bot; return the exit status."""
    token = load_bot_token()
    if token is None:
        print(f"Set {BOT_TOKEN_VARIABLE} in .env first.")
        return EXIT_FAILED
    answer = http_client.get_json(method_url(token, GET_UPDATES))
    updates = answer.get("result") if isinstance(answer, dict) else None
    chats = chats_in_updates(updates if isinstance(updates, list) else [])
    if not chats:
        print("No messages yet: send your bot any message in Telegram, then run this again.")
    for chat_id, name in chats.items():
        print(f"{CHAT_ID_VARIABLE}={chat_id}   ({name})")
    return EXIT_OK


def send_test_message() -> int:
    """Send TEST_MESSAGE to the configured chat; return the exit status."""
    settings = load_telegram_settings()
    if settings is None:
        print(f"Set {BOT_TOKEN_VARIABLE} and {CHAT_ID_VARIABLE} in .env first.")
        return EXIT_FAILED
    send_text(settings, TEST_MESSAGE)
    print("Sent. Check Telegram.")
    return EXIT_OK


def main() -> None:
    """Entry point: look up the chat id, or send a test message with --send-test."""
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    load_environment()
    parser = argparse.ArgumentParser(description="Set up the Telegram bot for job-radar.")
    parser.add_argument("--send-test", action="store_true", help="send one test message")
    send_test = parser.parse_args(sys.argv[1:]).send_test
    try:
        status = send_test_message() if send_test else print_chat_ids()
    except HttpError as error:
        print(f"Telegram request failed: {error}")
        status = EXIT_FAILED
    sys.exit(status)


if __name__ == "__main__":
    main()
