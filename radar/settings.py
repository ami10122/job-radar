"""Reads the Telegram secrets from the environment.

Locally they come from the `.env` file at the repository root (ignored by
git, see .env.example); in GitHub Actions from repository secrets exposed as
environment variables. The secrets never appear in the code, in the
repository, or in log output.
"""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

from radar.paths import ENV_FILE

BOT_TOKEN_VARIABLE = "TELEGRAM_BOT_TOKEN"
"""Environment variable holding the token @BotFather gave the bot."""

CHAT_ID_VARIABLE = "TELEGRAM_CHAT_ID"
"""Environment variable holding the chat the alerts go to (your own chat with the bot)."""


@dataclass(frozen=True)
class TelegramSettings:
    """Where and as whom to send alerts."""

    bot_token: str = field(repr=False)
    """Kept out of repr, so printing the settings never shows the secret."""

    chat_id: str


def load_environment(env_file: Path = ENV_FILE) -> None:
    """Add the variables of `env_file` to the environment, once, at program start.

    Variables already set in the environment win over the file.
    """
    load_dotenv(env_file, override=False)


def load_telegram_settings() -> TelegramSettings | None:
    """Return the Telegram settings, or None if either value is not set."""
    bot_token = load_bot_token()
    chat_id = _read_variable(CHAT_ID_VARIABLE)
    if not bot_token or not chat_id:
        return None
    return TelegramSettings(bot_token=bot_token, chat_id=chat_id)


def load_bot_token() -> str | None:
    """Return the bot token, or None if it is not set. Needed alone to look up the chat id."""
    return _read_variable(BOT_TOKEN_VARIABLE)


def _read_variable(name: str) -> str | None:
    """Return environment variable `name`, stripped, or None if it is unset or blank."""
    value = os.environ.get(name, "").strip()
    return value or None
