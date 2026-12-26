"""Posts to the public Telegram channel.

Only text and video that an admin publishes by hand go through here. Nothing in
the app calls it with alerts, sales or customer data, and it posts only to the
configured channel, never to a group. Alerts have the opposite rule: see
``app.telegram.private_destination``.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.services import sales_bot
from app.telegram import alerts_enabled

MAX_VIDEO = 30 * 1024 * 1024  # nginx takes 32 MB, Telegram 50 MB
MAX_CAPTION = 1024
MAX_WAIT = 30  # nginx gives up after 60 s


class BadPost(ValueError):
    """The post itself is not valid. The message is safe to show."""


async def bot_token(db: AsyncSession) -> str:
    """The connected bot, or the one that posts to the operations group."""
    token = (await sales_bot.load_bot(db)).get(sales_bot.TOKEN_KEY) or (settings.telegram_bot_token or "").strip()
    if not token:
        raise sales_bot.BotError("Connect the Telegram bot first.")
    return token


async def check(token: str) -> None:
    """Raise unless the target is a channel this bot may post in."""
    if not alerts_enabled():
        # A laptop often holds the real token; a test must not reach real readers.
        raise sales_bot.BotError("Channel posts work on the live server only.")
    chat = await sales_bot.call(token, "getChat", {"chat_id": settings.telegram_channel}) or {}
    if chat.get("type") != "channel":
        raise sales_bot.BotError(f"{settings.telegram_channel} is not a channel.")
    me = await sales_bot.call(token, "getMe") or {}
    member = await sales_bot.call(token, "getChatMember", {"chat_id": settings.telegram_channel, "user_id": me.get("id")}) or {}
    if member.get("status") != "creator" and not member.get("can_post_messages"):
        raise sales_bot.BotError(f"Make the bot an admin of {settings.telegram_channel} and allow it to post messages.")


async def publish(
    token: str, text: str, *, video: bytes | None = None, silent: bool = True, width: int | None = None, height: int | None = None, duration: int | None = None
) -> str:
    """Send one post and return its public link."""
    if not text:
        raise BadPost("Write some text for this post.")
    if video is not None:
        if len(video) > MAX_VIDEO:
            raise BadPost("This video is larger than 30 MB.")
        if video[4:8] != b"ftyp":
            raise BadPost("This is not an MP4 video.")
        if len(text) > MAX_CAPTION:
            raise BadPost("The text under a video can have 1024 characters at most.")
    await check(token)
    data: dict[str, Any] = {"chat_id": settings.telegram_channel, "disable_notification": "true" if silent else "false"}
    files = None
    if video is None:
        method, data["text"] = "sendMessage", text
        data["link_preview_options"] = '{"is_disabled": true}'
    else:
        method, data["caption"], data["supports_streaming"] = "sendVideo", text, "true"
        data.update({key: str(value) for key, value in (("width", width), ("height", height), ("duration", duration)) if value})
        files = {"video": ("video.mp4", video, "video/mp4")}
    reply = await _send(token, method, data, files)
    wait = (reply.get("parameters") or {}).get("retry_after")
    if not reply.get("ok") and isinstance(wait, int) and wait <= MAX_WAIT:
        # Telegram allows about 20 posts a minute in one channel.
        await asyncio.sleep(wait + 1)
        reply = await _send(token, method, data, files)
    if not reply.get("ok"):
        raise sales_bot.BotError(f"Telegram refused: {str(reply.get('description') or 'Unknown error').replace(token, '[token]')[:200]}")
    return f"https://t.me/{settings.telegram_channel.lstrip('@')}/{reply['result']['message_id']}"


async def _send(token: str, method: str, data: dict[str, Any], files: dict | None) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=10)) as client:
            reply = (await client.post(f"{sales_bot.API}/bot{token}/{method}", data=data, files=files)).json()
    except (httpx.HTTPError, ValueError) as exc:
        # The URL holds the token, so the original error is not chained or logged.
        raise sales_bot.BotError(f"Telegram did not answer ({type(exc).__name__}). Look in the channel before you try again: the post may be there.") from None
    return reply if isinstance(reply, dict) else {}
