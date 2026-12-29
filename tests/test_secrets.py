"""The bot token must never reach logs, error messages or tracebacks.

These tests make real requests to a closed local port (127.0.0.1:1), so the
connection fails at once and urllib3 writes its usual retry warnings.
"""

import logging
import traceback

import pytest
from urllib3.util.retry import Retry

from radar import http_client
from radar.http_client import HttpError

SECRET = "123456:THE-SECRET-TOKEN"
CLOSED_PORT_URL = f"https://127.0.0.1:1/bot{SECRET}/sendMessage"
RETRIES_FOR_TEST = 2


@pytest.fixture
def fast_retrying_boards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Board requests retry as in production, but without waiting between tries."""
    session = http_client.build_session(Retry(total=RETRIES_FOR_TEST, backoff_factor=0))
    monkeypatch.setattr(http_client, "board_session", lambda: session)


def full_traceback(error: BaseException) -> str:
    return "".join(traceback.format_exception(error))


def test_retry_warnings_hide_the_token(fast_retrying_boards: None, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.WARNING)

    with pytest.raises(HttpError) as raised:
        http_client.get_json(CLOSED_PORT_URL)

    assert "Retrying" in caplog.text, "urllib3 should have logged its retries"
    assert SECRET not in caplog.text
    assert http_client.REDACTED_PATH in caplog.text
    assert SECRET not in full_traceback(raised.value)


def test_a_failed_post_is_not_retried_and_hides_the_token(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)

    with pytest.raises(HttpError) as raised:
        http_client.post_json(CLOSED_PORT_URL, {"text": "hello"})

    assert "Retrying" not in caplog.text
    assert SECRET not in caplog.text
    assert SECRET not in str(raised.value)
    assert SECRET not in full_traceback(raised.value)
