"""Tests for a whole run: what is saved, what is sent, what is retried, the exit status.

Fetching, Telegram and the file paths are replaced, so a run needs no network
and writes only to a temporary folder.
"""

import sqlite3
from pathlib import Path

import pytest

from radar import announce, main
from radar.http_client import HttpError
from radar.models import Company, Job
from radar.notify import MESSAGE_LENGTH_BUDGET
from radar.settings import TelegramSettings
from radar.store import announced_job_ids, open_store
from tests.conftest import make_job

COMPANY = Company(name="Example", ats="lever", token="example")
TELEGRAM = TelegramSettings(bot_token="token", chat_id="chat")


class FakeWorld:
    """Stands in for the job boards and Telegram during one test."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self.open_jobs: list[Job] = []
        self.sent_texts: list[str] = []
        self.messages_until_telegram_fails: int | None = None
        self.store_file = tmp_path / "data" / "jobs.sqlite"
        monkeypatch.setattr(main, "STORE_FILE", self.store_file)
        monkeypatch.setattr(main, "load_companies", lambda path: [COMPANY])
        monkeypatch.setattr(main, "fetch_jobs", lambda company: list(self.open_jobs))
        monkeypatch.setattr(main, "load_telegram_settings", lambda: TELEGRAM)
        monkeypatch.setattr(announce, "send_text", self._send)
        monkeypatch.setattr(announce.time, "sleep", lambda seconds: None)

    def _send(self, telegram: TelegramSettings, text: str) -> None:
        if self.messages_until_telegram_fails == 0:
            raise HttpError("HTTP 429")
        if self.messages_until_telegram_fails is not None:
            self.messages_until_telegram_fails -= 1
        self.sent_texts.append(text)

    def announced_ids(self) -> set[str]:
        connection = open_store(self.store_file)
        try:
            return announced_job_ids(connection)
        finally:
            connection.close()

    def stored_count(self) -> int:
        connection = open_store(self.store_file)
        try:
            return connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        finally:
            connection.close()


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeWorld:
    return FakeWorld(monkeypatch, tmp_path)


def long_junior_jobs(count: int) -> list[Job]:
    """Jobs long enough that `count` of them need several Telegram messages."""
    filler = "x" * (MESSAGE_LENGTH_BUDGET // 3)
    return [make_job(f"Junior {number} {filler}") for number in range(count)]


def test_new_match_is_announced_once(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Junior A"), make_job("Senior B")]

    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert main.run(dry_run=False) == main.ExitStatus.OK

    assert len(world.sent_texts) == 1
    assert "Junior A" in world.sent_texts[0]


def test_every_fetched_job_is_saved_not_only_matches(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Junior A"), make_job("Senior B")]

    main.run(dry_run=False)

    assert world.stored_count() == 2


def test_nothing_new_sends_nothing(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Senior B")]

    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert world.sent_texts == []


def test_job_that_starts_to_match_later_is_announced(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Backend Engineer", job_id="lever:example:7")]
    main.run(dry_run=False)

    world.open_jobs = [make_job("Junior Backend Engineer", job_id="lever:example:7")]
    main.run(dry_run=False)

    assert len(world.sent_texts) == 1
    assert world.announced_ids() == {"lever:example:7"}


def test_failed_alert_is_retried_next_run(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Junior A")]
    world.messages_until_telegram_fails = 0

    assert main.run(dry_run=False) == main.ExitStatus.ALERT_FAILED
    assert world.announced_ids() == set()
    assert world.stored_count() == 1

    world.messages_until_telegram_fails = None
    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert len(world.sent_texts) == 1


def test_half_sent_alert_resumes_without_repeating_what_arrived(world: FakeWorld) -> None:
    world.open_jobs = long_junior_jobs(6)
    world.messages_until_telegram_fails = 1

    assert main.run(dry_run=False) == main.ExitStatus.ALERT_FAILED
    first_message = world.sent_texts[0]
    delivered = {job.job_id for job in world.open_jobs if job.title in first_message}
    assert world.announced_ids() == delivered
    assert 0 < len(delivered) < len(world.open_jobs)

    world.messages_until_telegram_fails = None
    assert main.run(dry_run=False) == main.ExitStatus.OK

    later_texts = "".join(world.sent_texts[1:])
    assert len(world.announced_ids()) == len(world.open_jobs)
    assert all(job.title not in later_texts for job in world.open_jobs if job.job_id in delivered)


def test_dry_run_sends_and_writes_nothing(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Junior A")]

    assert main.run(dry_run=True) == main.ExitStatus.OK

    assert world.sent_texts == []
    assert not world.store_file.parent.exists()


def test_missing_telegram_settings_stop_a_full_run(world: FakeWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "load_telegram_settings", lambda: None)
    world.open_jobs = [make_job("Junior A")]

    assert main.run(dry_run=False) == main.ExitStatus.NOT_CONFIGURED
    assert not world.store_file.parent.exists()


def test_dry_run_flag_is_read() -> None:
    assert main.parse_arguments(["--dry-run"]).dry_run
    assert not main.parse_arguments([]).dry_run


def test_store_error_after_sending_stops_with_alert_status(
    world: FakeWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_mark(*args: object, **kwargs: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(announce, "mark_announced", broken_mark)
    world.open_jobs = [make_job("Junior A")]

    assert main.run(dry_run=False) == main.ExitStatus.ALERT_FAILED
    assert len(world.sent_texts) == 1


def test_one_run_announces_at_most_the_cap(world: FakeWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    cap = 3
    monkeypatch.setattr(announce, "MAX_JOBS_PER_ALERT", cap)
    world.open_jobs = [make_job(f"Junior {number}") for number in range(cap + 2)]

    main.run(dry_run=False)
    assert len(world.announced_ids()) == cap

    main.run(dry_run=False)
    assert len(world.announced_ids()) == cap + 2
