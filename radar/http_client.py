"""Fetches JSON over HTTP, with timeouts and automatic retries.

This is the only module that talks to the network. The sources call
`http_client.get_json` through the module (not `from ... import get_json`),
so a test can replace it in one place with `monkeypatch.setattr`.

One shared `requests.Session` is used for the whole run. Most watched
companies sit on the same Greenhouse host, so reusing the connection saves a
new TLS handshake per company. Retries are done by urllib3's `Retry`, which
also honours a board's `Retry-After` header when it asks us to slow down.
"""

from functools import cache
from typing import Any

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

CONNECT_TIMEOUT_SECONDS = 5
"""How long to wait for a job board to accept the connection."""

READ_TIMEOUT_SECONDS = 20
"""How long to wait for the response body once connected."""

MAX_RETRIES = 2
"""Retries after the first attempt, so at most three requests per URL."""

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


class FetchError(Exception):
    """A URL could not be fetched or did not return valid JSON."""


def build_session() -> requests.Session:
    """Return a session with the user agent and the retry policy set."""
    retry_policy = Retry(
        total=MAX_RETRIES,
        backoff_factor=RETRY_BACKOFF_FACTOR,
        status_forcelist=RETRYABLE_STATUSES,
        respect_retry_after_header=True,
        retry_after_max=MAX_RETRY_AFTER_SECONDS,
        # After the last retry, return the final response instead of raising
        # RetryError, so the report says "HTTP 503" rather than "RetryError".
        raise_on_status=False,
        allowed_methods=frozenset({"GET"}),
    )
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    session.mount("https://", HTTPAdapter(max_retries=retry_policy))
    return session


@cache
def get_session() -> requests.Session:
    """Return the one session shared by the whole run, building it on first use."""
    return build_session()


def get_json(url: str, params: dict[str, str] | None = None) -> Any:
    """Return the parsed JSON body of a GET request to `url`.

    Raises:
        FetchError: the request failed after all retries, the board answered
            with an error status, or the body was not JSON. The message is
            short (no URL), because the report already names the company.
    """
    response = _send(url, params)
    _raise_for_error_status(response)
    return _parse_json(response)


def _send(url: str, params: dict[str, str] | None) -> requests.Response:
    """Send one GET (urllib3 retries it as needed) and return the response."""
    try:
        return get_session().get(
            url, params=params, timeout=(CONNECT_TIMEOUT_SECONDS, READ_TIMEOUT_SECONDS)
        )
    except requests.RequestException as error:
        raise FetchError(f"request failed: {type(error).__name__}") from error


def _raise_for_error_status(response: requests.Response) -> None:
    """Raise FetchError if the response status is 4xx or 5xx."""
    if not response.ok:
        raise FetchError(f"HTTP {response.status_code}")


def _parse_json(response: requests.Response) -> Any:
    """Return the JSON body of `response`, or raise FetchError if it is not JSON."""
    try:
        return response.json()
    except ValueError as error:
        raise FetchError("response is not JSON") from error
