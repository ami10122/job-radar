"""Tests for the chat-id helper, on the shape of a Telegram getUpdates answer."""

from radar.telegram_chat_id import chats_in_updates

PRIVATE_CHAT_ID = 111222333


def test_finds_the_private_chat_that_wrote_to_the_bot() -> None:
    updates = [
        {
            "update_id": 1,
            "message": {
                "message_id": 5,
                "chat": {"id": PRIVATE_CHAT_ID, "first_name": "Ami", "type": "private"},
                "text": "hi",
            },
        },
        {"update_id": 2, "edited_message": {"chat": {"id": 999}}},
    ]

    assert chats_in_updates(updates) == {PRIVATE_CHAT_ID: "Ami"}


def test_no_updates_give_no_chats() -> None:
    assert chats_in_updates([]) == {}
