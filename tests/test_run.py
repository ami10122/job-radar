"""Tests for a whole run: what is sent, what is remembered, what is retried, the exit status.

Fetching, Telegram and the memory file's path are replaced, so a run needs no
network and writes only to a temporary folder.
"""

from pathlib import Path

import pytest

from radar import announce, main
from radar.http_client import HttpError
from radar.memory import EMPTY_BOARD_REASON, FORGET_AFTER_MISSING_RUNS
from radar.models import Company, Job
from radar.notify import MESSAGE_LENGTH_BUDGET
from radar.report import FAILURE_NOTICE_HEADER
from radar.settings import TelegramSettings
from radar.store import load_announced
from tests.conftest import make_job

WORKING = Company(name="Example", ats="lever", token="example")
BROKEN = Company(name="Broken", ats="lever", token="broken")
TELEGRAM = TelegramSettings(bot_token="token", chat_id="chat")


class FakeWorld:
    """Stands in for the job boards and Telegram during one test."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        self.companies = [WORKING]
        self.open_jobs: list[Job] = []
        self.broken_companies: set[str] = set()
        self.sent_texts: list[str] = []
        self.messages_until_telegram_fails: int | None = None
        self.memory_file = tmp_path / "data" / "announced_jobs.csv"
        monkeypatch.setattr(main, "MEMORY_FILE", self.memory_file)
        monkeypatch.setattr(main, "FAILED_BOARDS_FILE", tmp_path / "data" / "failed_boards.txt")
        monkeypatch.setattr(main, "load_companies", lambda path: list(self.companies))
        monkeypatch.setattr(main, "fetch_jobs", self._fetch)
        monkeypatch.setattr(main, "load_telegram_settings", lambda: TELEGRAM)
        monkeypatch.setattr(announce, "send_text", self._send)
        monkeypatch.setattr(announce.time, "sleep", lambda seconds: None)
        monkeypatch.setattr(main.time, "sleep", lambda seconds: None)

    def _fetch(self, company: Company) -> list[Job]:
        if company.name in self.broken_companies:
            raise HttpError("HTTP 404")
        return [job for job in self.open_jobs if job.company_name == company.name]

    def _send(self, telegram: TelegramSettings, text: str) -> None:
        if self.messages_until_telegram_fails == 0:
            raise HttpError("HTTP 429")
        if self.messages_until_telegram_fails is not None:
            self.messages_until_telegram_fails -= 1
        self.sent_texts.append(text)

    def remembered_ids(self) -> set[str]:
        return set(load_announced(self.memory_file))


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeWorld:
    return FakeWorld(monkeypatch, tmp_path)


def junior(title: str, company: Company = WORKING, **overrides) -> Job:
    overrides.setdefault("job_id", f"{company.job_id_prefix}{title}")
    return make_job(f"Junior {title}", company_name=company.name, **overrides)


def senior(title: str, company: Company = WORKING) -> Job:
    return make_job(f"Senior {title}", job_id=f"{company.job_id_prefix}{title}", company_name=company.name)


def test_new_match_is_announced_once(world: FakeWorld) -> None:
    world.open_jobs = [junior("A"), senior("B")]

    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert main.run(dry_run=False) == main.ExitStatus.OK

    assert len(world.sent_texts) == 1
    assert "Junior A" in world.sent_texts[0]


def test_only_announced_jobs_are_remembered(world: FakeWorld) -> None:
    announced_job = junior("A")
    world.open_jobs = [announced_job, senior("B")]

    main.run(dry_run=False)

    assert world.remembered_ids() == {announced_job.job_id}


def test_a_closed_job_is_forgotten_after_several_runs(world: FakeWorld) -> None:
    world.open_jobs = [junior("A"), senior("B")]
    main.run(dry_run=False)

    world.open_jobs = [senior("B")]
    for _ in range(FORGET_AFTER_MISSING_RUNS - 1):
        main.run(dry_run=False)
    assert len(world.remembered_ids()) == 1

    main.run(dry_run=False)
    assert world.remembered_ids() == set()
    assert len(world.sent_texts) == 1


def test_a_job_hidden_for_a_day_is_not_announced_again(world: FakeWorld) -> None:
    world.open_jobs = [junior("A"), senior("B")]
    main.run(dry_run=False)
    world.open_jobs = [senior("B")]
    main.run(dry_run=False)
    world.open_jobs = [junior("A"), senior("B")]
    main.run(dry_run=False)

    assert len(world.sent_texts) == 1


def test_a_board_that_suddenly_lists_nothing_is_reported_and_kept(world: FakeWorld) -> None:
    world.open_jobs = [junior("A")]
    main.run(dry_run=False)

    world.open_jobs = []
    for _ in range(FORGET_AFTER_MISSING_RUNS + 1):
        main.run(dry_run=False)

    assert len(world.remembered_ids()) == 1
    assert EMPTY_BOARD_REASON in world.sent_texts[1]
    assert len(world.sent_texts) == 2


def test_jobs_of_a_failed_board_are_not_forgotten_or_resent(world: FakeWorld) -> None:
    world.companies = [WORKING, BROKEN]
    world.open_jobs = [junior("A", company=BROKEN)]
    main.run(dry_run=False)

    world.broken_companies = {BROKEN.name}
    main.run(dry_run=False)
    world.broken_companies = set()
    main.run(dry_run=False)

    job_messages = [text for text in world.sent_texts if "Junior A" in text]
    assert len(job_messages) == 1


def test_a_failing_board_gets_one_notice_while_it_keeps_failing(world: FakeWorld) -> None:
    world.companies = [WORKING, BROKEN]
    world.broken_companies = {BROKEN.name}

    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert main.run(dry_run=False) == main.ExitStatus.OK

    assert len(world.sent_texts) == 1
    assert world.sent_texts[0].startswith(FAILURE_NOTICE_HEADER)
    assert "Broken: HTTP 404" in world.sent_texts[0]


def test_a_board_that_fails_again_after_recovering_gets_a_new_notice(world: FakeWorld) -> None:
    world.companies = [WORKING, BROKEN]
    world.broken_companies = {BROKEN.name}
    main.run(dry_run=False)
    world.broken_companies = set()
    main.run(dry_run=False)
    world.broken_companies = {BROKEN.name}
    main.run(dry_run=False)

    assert len(world.sent_texts) == 2


def test_a_crash_while_sending_still_saves_what_arrived(
    world: FakeWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.companies = [WORKING, BROKEN]
    world.broken_companies = {BROKEN.name}
    world.open_jobs = [junior("A")]
    sent_texts: list[str] = []

    def crash_on_second_message(telegram: TelegramSettings, text: str) -> None:
        if sent_texts:
            raise RuntimeError("unexpected bug")
        sent_texts.append(text)

    monkeypatch.setattr(announce, "send_text", crash_on_second_message)

    with pytest.raises(RuntimeError):
        main.run(dry_run=False)

    assert "Junior A" in sent_texts[0]
    assert world.remembered_ids() == {junior("A").job_id}


def test_every_board_failing_is_a_failed_run(world: FakeWorld) -> None:
    world.broken_companies = {WORKING.name}

    assert main.run(dry_run=False) == main.ExitStatus.ALL_FAILED


def test_job_that_starts_to_match_later_is_announced(world: FakeWorld) -> None:
    world.open_jobs = [make_job("Backend Engineer", job_id=f"{WORKING.job_id_prefix}7", company_name=WORKING.name)]
    main.run(dry_run=False)

    world.open_jobs = [junior("Backend Engineer", job_id=f"{WORKING.job_id_prefix}7")]
    main.run(dry_run=False)

    assert len(world.sent_texts) == 1
    assert world.remembered_ids() == {f"{WORKING.job_id_prefix}7"}


def test_failed_alert_is_retried_next_run(world: FakeWorld) -> None:
    world.open_jobs = [junior("A")]
    world.messages_until_telegram_fails = 0

    assert main.run(dry_run=False) == main.ExitStatus.ALERT_FAILED
    assert world.remembered_ids() == set()

    world.messages_until_telegram_fails = None
    assert main.run(dry_run=False) == main.ExitStatus.OK
    assert len(world.sent_texts) == 1


def test_half_sent_alert_resumes_without_repeating_what_arrived(world: FakeWorld) -> None:
    filler = "x" * (MESSAGE_LENGTH_BUDGET // 3)
    world.open_jobs = [junior(f"{number} {filler}") for number in range(6)]
    world.messages_until_telegram_fails = 1

    assert main.run(dry_run=False) == main.ExitStatus.ALERT_FAILED
    delivered = {job.job_id for job in world.open_jobs if job.title in world.sent_texts[0]}
    assert world.remembered_ids() == delivered
    assert 0 < len(delivered) < len(world.open_jobs)

    world.messages_until_telegram_fails = None
    assert main.run(dry_run=False) == main.ExitStatus.OK

    later_texts = "".join(world.sent_texts[1:])
    assert len(world.remembered_ids()) == len(world.open_jobs)
    assert all(job.title not in later_texts for job in world.open_jobs if job.job_id in delivered)


def test_one_run_announces_at_most_the_cap(world: FakeWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    cap = 3
    monkeypatch.setattr(announce, "MAX_JOBS_PER_ALERT", cap)
    world.open_jobs = [junior(str(number)) for number in range(cap + 2)]

    main.run(dry_run=False)
    assert len(world.remembered_ids()) == cap
    assert "2" in world.sent_texts[-1].splitlines()[-1]

    main.run(dry_run=False)
    assert len(world.remembered_ids()) == cap + 2


def test_dry_run_sends_and_writes_nothing(world: FakeWorld) -> None:
    world.open_jobs = [junior("A")]

    assert main.run(dry_run=True) == main.ExitStatus.OK

    assert world.sent_texts == []
    assert not world.memory_file.parent.exists()


def test_missing_telegram_settings_stop_a_full_run(world: FakeWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "load_telegram_settings", lambda: None)
    world.open_jobs = [junior("A")]

    assert main.run(dry_run=False) == main.ExitStatus.NOT_CONFIGURED
    assert not world.memory_file.parent.exists()


def test_dry_run_flag_is_read() -> None:
    assert main.parse_arguments(["--dry-run"]).dry_run
    assert not main.parse_arguments([]).dry_run
