"""Sends HTTP requests and returns their JSON, with timeouts and, for job boards, retries.

This is the only module that talks to the network. The sources call
`http_client.get_json` through the module (not `from ... import get_json`),
so a test can replace it in one place with `monkeypatch.setattr`.

Two sessions, one per purpose:
- job boards: GETs, retried on connection errors, 429 and 5xx (urllib3's
  `Retry`, which also honours a board's `Retry-After` header). One shared
  session reuses the connection to the Greenhouse host most companies use.
- Telegram messages: POSTs, never retried, because a retry after a lost
  answer could deliver the same message twice. (The setup helper's
  getUpdates is a GET and safe to repeat, so it uses the board session.)

Telegram puts the bot token in the URL path. Nothing that leaves this module
may carry it: errors are raised without their cause (`from None`), and a log
filter removes the token from urllib3's own retry warnings.
"""

import logging
import re
from functools import cache
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CONNECT_TIMEOUT_SECONDS = 5
"""How long to wait for a server to accept the connection."""

READ_TIMEOUT_SECONDS = 20
"""How long to wait for the response body once connected."""

MAX_BOARD_RETRIES = 2
"""Retries after the first attempt for a job board, so at most three requests per URL."""

RETRY_BACKOFF_FACTOR = 1
"""urllib3 waits backoff_factor * 2 ** (retry - 1) seconds between tries: 1 s, 2 s."""

MAX_RETRY_AFTER_SECONDS = 30
"""Longest pause a board's Retry-After header can impose before one retry.

urllib3 would otherwise wait up to six hours, which would stall a scheduled run.
"""

RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
"""Too Many Requests and server errors: asking again later may work.

Other 4xx errors, such as 404 for a wrong company token, are not retried,
because asking again will not change the answer.
"""

USER_AGENT = "job-radar (personal job alert tool; github.com/ami10122/job-radar)"
"""Says who is calling, as polite API clients do."""

SECRET_IN_PATH = re.compile(r"/bot[^/\s'\"]+")
"""A Telegram bot token as it appears in a URL path: "/bot<token>"."""

REDACTED_PATH = "/bot<redacted>"
"""What a token in a URL path is replaced with in log output."""

URLLIB3_LOGGERS = ("urllib3.connectionpool", "urllib3.connection", "urllib3.util.retry")
"""The urllib3 loggers that write request paths into their messages."""


class HttpError(Exception):
    """A request failed, was refused, or did not return valid JSON."""


class RedactSecrets(logging.Filter):
    """Removes bot tokens from a log record's text before any handler sees it."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Replace the record's message with its redacted text, and keep the record."""
        record.msg = SECRET_IN_PATH.sub(REDACTED_PATH, record.getMessage())
        record.args = None
        return True


def _install_log_redaction() -> None:
    """Attach RedactSecrets to every urllib3 logger that logs request paths.

    Done once, when this module is imported, so no request can log before it.
    A logger's filter covers only records that logger creates, hence each name.
    """
    redactor = RedactSecrets()
    for logger_name in URLLIB3_LOGGERS:
        logging.getLogger(logger_name).addFilter(redactor)


_install_log_redaction()


def board_retry_policy() -> Retry:
    """Return the retry rules for job boards (see the module docstring)."""
    return Retry(
        total=MAX_BOARD_RETRIES,
        backoff_factor=RETRY_BACKOFF_FACTOR,
        status_forcelist=RETRYABLE_STATUSES,
        respect_retry_after_header=True,
        retry_after_max=MAX_RETRY_AFTER_SECONDS,
        # After the last retry, return the final response instead of raising
        # RetryError, so the report says "HTTP 503" rather than "RetryError".
        raise_on_status=False,
        allowed_methods=frozenset({"GET"}),
    )


def no_retry_policy() -> Retry:
    """Return rules that never retry, not even after a connection error."""
    return Retry(total=0, raise_on_status=False)


def build_session(retry_policy: Retry) -> requests.Session:
    """Return a session with the user agent and `retry_policy` set."""
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.mount("https://", HTTPAdapter(max_retries=retry_policy))
    return session


@cache
def board_session() -> requests.Session:
    """Return the session shared by all job-board requests of a run."""
    return build_session(board_retry_policy())


@cache
def telegram_session() -> requests.Session:
    """Return the session for Telegram requests, which are never retried."""
    return build_session(no_retry_policy())


def get_json(url: str, params: dict[str, str] | None = None) -> Any:
    """Return the parsed JSON body of a GET request to `url`, retried as needed.

    Raises:
        HttpError: the request failed after all retries, the server answered
            with an error status, or the body was not JSON. The message is
            short and never contains the URL.
    """
    response = _send(board_session(), "GET", url, params=params)
    _raise_for_error_status(response)
    return _parse_json(response)


def post_json(url: str, body: dict[str, Any]) -> Any:
    """Send `body` as JSON in a POST to `url`, once, and return the parsed JSON answer.

    Raises:
        HttpError: as for get_json.
    """
    response = _send(telegram_session(), "POST", url, json=body)
    _raise_for_error_status(response, detail=_error_description(response))
    return _parse_json(response)


def _send(
    session: requests.Session, method: str, url: str, **request_options: Any
) -> requests.Response:
    """Send one request through `session` and return the response.

    The requests exception is dropped (`from None`): its text holds the URL,
    which for Telegram holds the bot token, and a traceback would print it.
    """
    try:
        return session.request(
            method, url, timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS), **request_options
        )
    except requests.RequestException as error:
        raise HttpError(f"request failed: {type(error).__name__}") from None


def _raise_for_error_status(response: requests.Response, detail: str | None = None) -> None:
    """Raise HttpError if the response status is 4xx or 5xx, adding `detail` if given."""
    if not response.ok:
        suffix = f": {detail}" if detail else ""
        raise HttpError(f"HTTP {response.status_code}{suffix}")


def _error_description(response: requests.Response) -> str | None:
    """Return the "description" of an error answer, as Telegram sends it.

    For example "Bad Request: chat not found". It never contains the token,
    and it is what tells the owner what to fix during setup.
    """
    if response.ok:
        return None
    try:
        body = response.json()
    except ValueError:
        return None
    description = body.get("description") if isinstance(body, dict) else None
    return description if isinstance(description, str) else None


def _parse_json(response: requests.Response) -> Any:
    """Return the JSON body of `response`, or raise HttpError if it is not JSON."""
    try:
        return response.json()
    except ValueError:
        raise HttpError("response is not JSON") from None
