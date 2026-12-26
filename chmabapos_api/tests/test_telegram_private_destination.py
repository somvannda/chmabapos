"""Internal alerts must never reach a public Telegram chat."""
from __future__ import annotations

import json

import httpx
import pytest

from app import telegram
from app.config import settings
from app.db import SessionLocal
from app.services import sales_bot, telegram_approvals

pytestmark = pytest.mark.asyncio
GROUP = "-1001234"


@pytest.fixture
def api(monkeypatch):
    """A Telegram that records what it is asked, answering getChat with `chat`."""

    class Api:
        chat: dict | None = {"type": "supergroup", "title": "Chmaba"}

        def __init__(self) -> None:
            self.sent: list[dict] = []

        def handle(self, request: httpx.Request) -> httpx.Response:
            method, body = request.url.path.rsplit("/", 1)[1], json.loads(request.content)
            if method == "getChat":
                return httpx.Response(200, json={"ok": True, "result": self.chat}) if self.chat else httpx.Response(400, json={"ok": False})
            self.sent.append(body)
            return httpx.Response(200, json={"ok": True, "result": {"message_id": 1}})

    fake = Api()
    real = httpx.AsyncClient
    monkeypatch.setattr(telegram.httpx, "AsyncClient", lambda **kwargs: real(transport=httpx.MockTransport(fake.handle), **kwargs))
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "telegram_bot_token", "1:test")
    monkeypatch.setattr(settings, "telegram_chat_id", GROUP)
    telegram._destinations.clear()
    yield fake
    telegram._destinations.clear()


async def test_a_private_group_still_gets_alerts(api) -> None:
    assert await telegram.send_telegram_message("Sale CHM-1 $20") is True
    assert api.sent[0]["chat_id"] == GROUP


@pytest.mark.parametrize(
    "chat",
    [
        {"type": "channel", "title": "Chmaba", "username": "chmabapos"},
        {"type": "channel", "title": "Private-looking channel"},
        {"type": "supergroup", "title": "Public group", "username": "chmabagroup"},
        {"type": "supergroup", "title": "Public group", "active_usernames": ["chmabagroup"]},
        None,
    ],
)
async def test_public_or_unknown_chats_get_nothing(api, chat) -> None:
    api.chat = chat
    assert await telegram.send_telegram_message("New signup: owner@example.com") is False
    assert api.sent == []


async def test_a_public_name_is_refused_without_asking(api, monkeypatch) -> None:
    monkeypatch.setattr(settings, "telegram_chat_id", "@chmabapos")
    assert await telegram.send_telegram_message("Payment received") is False
    assert await telegram.send_telegram_message("Payment received", chat_id="@chmabapos") is False
    assert api.sent == []


async def test_drafts_for_approval_are_not_posted_to_a_channel(api, monkeypatch) -> None:
    calls: list[str] = []

    async def bot_call(_token, method, _payload=None):
        calls.append(method)
        return {"type": "channel", "username": "chmabapos"}

    async def bot(_db):
        return {sales_bot.TOKEN_KEY: "1:test"}

    monkeypatch.setattr(sales_bot, "call", bot_call)
    monkeypatch.setattr(sales_bot, "load_bot", bot)
    monkeypatch.setattr(telegram_approvals, "_paused_until", 0.0)
    async with SessionLocal() as db:
        assert await telegram_approvals.sync(db, enabled=True) == 0
    assert calls == ["getChat"]
    telegram_approvals._paused_until = 0.0


async def test_the_bot_ignores_everything_said_in_a_channel(api, monkeypatch) -> None:
    calls: list[str] = []

    async def bot_call(_token, method, _payload=None):
        calls.append(method)
        return True

    monkeypatch.setattr(sales_bot, "call", bot_call)
    channel = {"id": -100999, "type": "channel", "username": "chmabapos"}
    for update_id, body in [(910001, {"message": {"chat": channel, "text": "/start"}}), (910002, {"channel_post": {"chat": channel, "text": "price?"}}), (910003, {"my_chat_member": {"chat": channel, "new_chat_member": {"status": "administrator"}}})]:
        await sales_bot.handle_update({"update_id": update_id, **body})
    assert "sendMessage" not in calls
