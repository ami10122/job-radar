"""Tests for the HTTP client, with the network replaced by a fake session.

Retrying itself is urllib3's job; here we check that the retry policy is
configured as documented, and that responses turn into JSON or HttpError.
"""

import pytest
import requests

from radar import http_client
from radar.http_client import HttpError, get_json

URL = "https://example.com/jobs"
HTTP_OK = 200
HTTP_NOT_FOUND = 404
HTTP_TOO_MANY_REQUESTS = 429
HTTP_SERVICE_UNAVAILABLE = 503
FIRST_CLIENT_ERROR_STATUS = 400


class FakeResponse:
    """The parts of requests.Response that get_json uses."""

    def __init__(self, status_code: int, body: object = None) -> None:
        self.status_code = status_code
        self.ok = status_code < FIRST_CLIENT_ERROR_STATUS
        self._body = body

    def json(self) -> object:
        if self._body is None:
            raise ValueError("no JSON body")
        return self._body


class FakeSession:
    """Answers every GET with one fixed response, or raises one fixed error."""

    def __init__(self, outcome: FakeResponse | Exception) -> None:
        self._outcome = outcome

    def request(self, method: str, url: str, **kwargs: object) -> FakeResponse:
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


def answer_with(monkeypatch: pytest.MonkeyPatch, outcome: FakeResponse | Exception) -> None:
    """Make the client's session return (or raise) `outcome` for every request."""
    fake_session = FakeSession(outcome)
    monkeypatch.setattr(http_client, "board_session", lambda: fake_session)
    monkeypatch.setattr(http_client, "telegram_session", lambda: fake_session)


def test_returns_parsed_json(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, FakeResponse(HTTP_OK, {"jobs": []}))
    assert get_json(URL) == {"jobs": []}


def test_error_status_is_an_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, FakeResponse(HTTP_NOT_FOUND))
    with pytest.raises(HttpError, match="HTTP 404"):
        get_json(URL)


def test_network_error_is_an_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, requests.ConnectionError("reset"))
    with pytest.raises(HttpError, match="ConnectionError"):
        get_json(URL)


def test_non_json_body_is_an_http_error(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, FakeResponse(HTTP_OK, None))
    with pytest.raises(HttpError, match="not JSON"):
        get_json(URL)


def test_retry_policy_covers_rate_limits_and_server_errors() -> None:
    retry_policy = http_client.board_retry_policy()

    assert retry_policy.total == http_client.MAX_BOARD_RETRIES
    assert HTTP_TOO_MANY_REQUESTS in retry_policy.status_forcelist
    assert HTTP_SERVICE_UNAVAILABLE in retry_policy.status_forcelist
    assert HTTP_NOT_FOUND not in retry_policy.status_forcelist
    assert retry_policy.respect_retry_after_header
    assert retry_policy.retry_after_max == http_client.MAX_RETRY_AFTER_SECONDS


def test_exhausted_retries_report_the_last_status(monkeypatch: pytest.MonkeyPatch) -> None:
    # raise_on_status=False makes urllib3 hand back the last 503 after the
    # final retry; get_json must then report "HTTP 503", not "RetryError".
    retry_policy = http_client.board_retry_policy()
    assert retry_policy.raise_on_status is False

    answer_with(monkeypatch, FakeResponse(HTTP_SERVICE_UNAVAILABLE))
    with pytest.raises(HttpError, match="HTTP 503"):
        get_json(URL)


def test_session_identifies_itself_and_uses_its_retry_policy() -> None:
    policy = http_client.board_retry_policy()
    session = http_client.build_session(policy)

    assert session.headers["User-Agent"] == http_client.USER_AGENT
    assert session.get_adapter(URL).max_retries is policy


def test_telegram_requests_are_never_retried() -> None:
    policy = http_client.no_retry_policy()
    assert policy.total == 0


def test_post_returns_parsed_json(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, FakeResponse(HTTP_OK, {"ok": True}))
    assert http_client.post_json(URL, {"text": "hi"}) == {"ok": True}


def test_telegram_error_description_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    answer_with(monkeypatch, FakeResponse(400, {"ok": False, "description": "Bad Request: chat not found"}))

    with pytest.raises(HttpError, match="HTTP 400: Bad Request: chat not found"):
        http_client.post_json(URL, {"text": "hi"})
