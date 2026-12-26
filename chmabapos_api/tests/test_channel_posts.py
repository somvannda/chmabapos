"""Posts to the public channel: only by hand, only to the channel, only on the live server."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.services import channel_posts, sales_bot
from tests.test_support_chat import cleanup, create_workspace, promote_to_admin

URL = "/api/v1/admin/agents/channel"
MP4 = b"\x00\x00\x00\x18ftypisom" + b"0" * 64


@pytest.fixture
def telegram(monkeypatch):
    """A fake Telegram: `state` is what it says, `sent` is what reached it."""
    state = {"type": "channel", "member": {"status": "administrator", "can_post_messages": True}, "replies": [], "sent": []}

    async def call(token, method, payload=None):
        return {"getChat": {"type": state["type"]}, "getMe": {"id": 7}, "getChatMember": state["member"]}[method]

    async def send(token, method, data, files):
        state["sent"].append((method, data, files))
        return state["replies"].pop(0) if state["replies"] else {"ok": True, "result": {"message_id": 12}}

    async def no_wait(seconds):
        state["waited"] = seconds

    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "telegram_bot_token", "123:abc")
    monkeypatch.setattr(sales_bot, "call", call)
    monkeypatch.setattr(channel_posts, "_send", send)
    monkeypatch.setattr(channel_posts.asyncio, "sleep", no_wait)
    return state


async def test_a_video_goes_to_the_channel_silently(telegram):
    url = await channel_posts.publish("123:abc", "1/12 Plan your shop", video=MP4, width=1600, height=1020)
    method, data, files = telegram["sent"][0]
    assert url == "https://t.me/chmabapos/12"
    assert method == "sendVideo" and files["video"][1] == MP4
    assert data["chat_id"] == "@chmabapos" and data["disable_notification"] == "true" and data["width"] == "1600"


@pytest.mark.parametrize("change", [{"type": "supergroup"}, {"member": {"status": "member"}}, {"member": {"status": "administrator", "can_post_messages": False}}])
async def test_nothing_is_sent_without_a_channel_and_permission(telegram, change):
    telegram.update(change)
    with pytest.raises(sales_bot.BotError):
        await channel_posts.publish("123:abc", "Hello")
    assert telegram["sent"] == []


async def test_a_laptop_cannot_post(telegram, monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    with pytest.raises(sales_bot.BotError, match="live server"):
        await channel_posts.publish("123:abc", "Hello")
    assert telegram["sent"] == []


async def test_it_waits_when_telegram_asks(telegram):
    telegram["replies"] = [{"ok": False, "description": "Too Many Requests", "parameters": {"retry_after": 20}}]
    assert await channel_posts.publish("123:abc", "Hello") == "https://t.me/chmabapos/12"
    assert telegram["waited"] == 21 and len(telegram["sent"]) == 2


async def test_bad_posts_and_refusals(telegram):
    for words, video in (("", None), ("x" * 1025, MP4), ("Hello", b"not a video"), ("Hello", MP4 + b"0" * channel_posts.MAX_VIDEO)):
        with pytest.raises(channel_posts.BadPost):
            await channel_posts.publish("123:abc", words, video=video)
    telegram["replies"] = [{"ok": False, "description": "bad 123:abc"}]
    with pytest.raises(sales_bot.BotError) as error:
        await channel_posts.publish("123:abc", "Hello")
    assert "123:abc" not in str(error.value)


async def test_only_a_super_admin_can_post(telegram, monkeypatch):
    live = settings.environment
    monkeypatch.setattr(settings, "environment", "test")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        email, headers, workspace = await create_workspace(client, "Channel")
        try:
            monkeypatch.setattr(settings, "environment", live)
            assert (await client.post(f"{URL}/posts", headers=headers, data={"text": "Hello"})).status_code == 403
            await promote_to_admin(email)
            assert (await client.get(URL, headers=headers)).json() == {"channel": "@chmabapos", "ready": True, "problem": None}
            assert (await client.post(f"{URL}/posts", headers=headers, data={"text": "Hello"})).status_code == 403
            assert telegram["sent"] == []
            async with SessionLocal() as db:
                await db.execute(text("UPDATE users SET platform_role = 'super_admin' WHERE email = :email"), {"email": email})
                await db.commit()
            reply = await client.post(f"{URL}/posts", headers=headers, data={"text": "Hello", "silent": "false"}, files={"video": ("a.mp4", MP4, "video/mp4")})
            assert reply.status_code == 201, reply.text
            assert telegram["sent"][0][1]["disable_notification"] == "false"
        finally:
            await cleanup(email, workspace["company"]["id"])
