"""Tests for the Telegram module, the alert text and the settings, without the network."""

from pathlib import Path

import pytest

from radar import http_client, notify, settings
from radar.http_client import HttpError
from radar.notify import ELLIPSIS, AlertBlock, fit_block, pack_blocks, send_text
from radar.report import ALERT_HEADER_ONE, format_alert
from radar.settings import TelegramSettings, load_environment, load_telegram_settings
from tests.conftest import make_job

SMALL_LIMIT = 20
FAKE_TOKEN = "123456:SECRET-TOKEN"
FAKE_CHAT_ID = "987654"
TELEGRAM = TelegramSettings(bot_token=FAKE_TOKEN, chat_id=FAKE_CHAT_ID)


def block(text: str, *job_ids: str) -> AlertBlock:
    return AlertBlock(text, tuple(job_ids))


def test_short_blocks_share_one_message() -> None:
    messages = pack_blocks([block("one"), block("two", "j2")], SMALL_LIMIT)

    assert [message.text for message in messages] == ["one\n\ntwo"]
    assert messages[0].job_ids == ("j2",)


def test_a_block_that_does_not_fit_starts_a_new_message_with_its_jobs() -> None:
    messages = pack_blocks([block("a" * 15, "j1"), block("b" * 10, "j2")], SMALL_LIMIT)

    assert [(message.text, message.job_ids) for message in messages] == [
        ("a" * 15, ("j1",)),
        ("b" * 10, ("j2",)),
    ]


def test_no_blocks_give_no_messages() -> None:
    assert pack_blocks([], SMALL_LIMIT) == []


def test_a_limit_below_the_separator_is_refused() -> None:
    with pytest.raises(ValueError):
        pack_blocks([block("x")], len(notify.BLOCK_SEPARATOR))


def test_every_message_fits_the_budget_and_no_job_is_lost() -> None:
    blocks = [block(f"job {number} " + "y" * 300, f"j{number}") for number in range(40)]

    messages = pack_blocks(blocks, notify.MESSAGE_LENGTH_BUDGET)

    assert len(messages) > 1
    assert all(len(message.text) <= notify.MESSAGE_LENGTH_BUDGET for message in messages)
    assert [job_id for message in messages for job_id in message.job_ids] == [f"j{n}" for n in range(40)]


def test_cutting_an_oversized_block_keeps_the_link() -> None:
    link = "https://example.com/job"
    cut = fit_block("T" * 100 + "\n  " + link, max_length=40)

    assert len(cut) == 40
    assert cut.endswith("\n  " + link)
    assert ELLIPSIS in cut


def test_a_single_line_block_is_cut_with_a_mark() -> None:
    assert fit_block("x" * 30, SMALL_LIMIT) == "x" * (SMALL_LIMIT - 1) + ELLIPSIS


def test_send_text_posts_to_the_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, dict]] = []

    def fake_post(url: str, body: dict) -> dict:
        sent.append((url, body))
        return {"ok": True}

    monkeypatch.setattr(http_client, "post_json", fake_post)

    send_text(TELEGRAM, "hello")

    url, body = sent[0]
    assert url == f"https://api.telegram.org/bot{FAKE_TOKEN}/sendMessage"
    assert body == {
        "chat_id": FAKE_CHAT_ID,
        "text": "hello",
        "link_preview_options": {"is_disabled": True},
    }


def test_an_answer_without_ok_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(http_client, "post_json", lambda url, body: {"ok": False})
    with pytest.raises(HttpError):
        send_text(TELEGRAM, "hello")


def test_alert_has_a_header_then_one_block_per_job() -> None:
    first, second = make_job("Junior A"), make_job("Student B")

    blocks = format_alert([first, second])

    assert blocks[0].text.startswith("2 ") and blocks[0].job_ids == ()
    assert "Junior A" in blocks[1].text and blocks[1].job_ids == (first.job_id,)
    assert "Student B" in blocks[2].text and blocks[2].job_ids == (second.job_id,)


def test_alert_for_one_job_uses_the_singular_header() -> None:
    assert format_alert([make_job("Junior A")])[0].text == ALERT_HEADER_ONE


def test_settings_need_both_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(settings.BOT_TOKEN_VARIABLE, FAKE_TOKEN)
    monkeypatch.delenv(settings.CHAT_ID_VARIABLE, raising=False)
    assert load_telegram_settings() is None

    monkeypatch.setenv(settings.CHAT_ID_VARIABLE, f"  {FAKE_CHAT_ID}  ")
    assert load_telegram_settings() == TELEGRAM


def test_env_file_fills_missing_variables_only(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(f"{settings.BOT_TOKEN_VARIABLE}=from-file\n{settings.CHAT_ID_VARIABLE}=42\n")
    monkeypatch.setenv(settings.BOT_TOKEN_VARIABLE, "from-environment")
    monkeypatch.delenv(settings.CHAT_ID_VARIABLE, raising=False)

    load_environment(env_file)

    assert load_telegram_settings() == TelegramSettings(bot_token="from-environment", chat_id="42")
    monkeypatch.delenv(settings.CHAT_ID_VARIABLE)


def test_settings_never_print_the_token() -> None:
    assert FAKE_TOKEN not in repr(TELEGRAM)
