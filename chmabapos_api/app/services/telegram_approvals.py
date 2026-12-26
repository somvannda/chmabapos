"""Approve agent drafts from the operations Telegram group.

Each pending draft is posted to the group with buttons. Everyone in the group
can read it, but a button works only for a platform admin who connected their
own Telegram account, and the decision is recorded under that admin's name.

``sync`` is the only writer to the group. It compares each draft's status with
the one last shown there, so a decision made in the admin panel, or a draft that
expires, also updates the group message.
"""
from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import AgentAction, AuditLog, Company, SalesLead, User, utcnow
from app.services import sales_bot
from app.telegram import alerts_enabled, private_destination

logger = logging.getLogger("chmaba.agents")

# Telegram allows about 20 group messages a minute; a pass runs every 15 seconds.
PER_PASS = 4
MAX_SHOWN = 3300
BACKOFF_SECONDS = 300
_paused_until = 0.0

AGENT_LABELS = {"support": "Support reply", "activation": "Message to a merchant", "sales": "Message to a lead"}
CHANNELS = {
    "support_chat": "support chat and email", "telegram_bot": "Telegram bot", "telegram": "Telegram or phone, by hand",
    "facebook": "Facebook, by hand", "email": "email, by hand", "phone": "phone call", "google_maps": "see Google Maps", "visit": "visit",
}


def group_ready() -> bool:
    return bool((settings.telegram_chat_id or "").strip()) and alerts_enabled()


def _admin_url() -> str | None:
    base = (settings.platform_admin_url or "").rstrip("/")
    return f"{base}/agents" if base.startswith("https://") else None


def _open_link(action: AgentAction, lead: SalesLead | None) -> tuple[str, str] | None:
    if lead is None:
        return None
    if action.channel == "telegram" and (lead.telegram or lead.phone):
        return "Open Telegram", f"https://t.me/{lead.telegram or lead.phone}"
    if action.channel == "facebook" and lead.facebook:
        return "Open Facebook", lead.facebook
    return None


async def render(db: AsyncSession, action: AgentAction) -> dict[str, Any]:
    """The group message for a draft in its current state."""
    company = await db.get(Company, action.company_id) if action.company_id else None
    lead = await db.get(SalesLead, action.lead_id) if action.lead_id else None
    who = company.name if company else lead.name if lead else action.title
    too_long = len(action.body) > MAX_SHOWN
    body = action.body if not too_long else f"{action.body[:MAX_SHOWN]}…"
    head = f"{AGENT_LABELS.get(action.agent, 'Draft')}: {who}\nBy: {CHANNELS.get(action.channel, action.channel)}\n{(action.reason or '')[:300]}"
    key = action.id.hex
    rows: list[list[dict[str, str]]] = []
    if action.status == "pending":
        state = "Waiting for approval"
        if too_long:
            # Never offer a button for a message that is not fully visible.
            state = "Too long to show here. Open the admin panel to read and approve it."
            rows = [[{"text": "Dismiss", "callback_data": f"no:{key}"}]]
        else:
            by_hand = lead is not None and action.channel != "telegram_bot"
            rows = [[{"text": "Approve" if by_hand else "Approve and send", "callback_data": f"ap:{key}"}, {"text": "Dismiss", "callback_data": f"no:{key}"}]]
        if url := _admin_url():
            rows.append([{"text": "Edit in the admin panel", "url": url}])
    elif action.status == "ready":
        state = "Approved. Copy the message, send it yourself, then press I sent it."
        if link := _open_link(action, lead):
            rows.append([{"text": link[0], "url": link[1]}])
        elif url := _admin_url():
            rows.append([{"text": "Open the admin panel", "url": url}])
        rows.append([{"text": "I sent it", "callback_data": f"st:{key}"}, {"text": "Dismiss", "callback_data": f"no:{key}"}])
    else:
        admin = await db.get(User, action.decided_by) if action.decided_by else None
        name = f" by {admin.full_name or 'an admin'}" if admin else ""
        state = {
            "sent": f"Sent{name}", "dismissed": f"Dismissed{name}", "expired": "Closed without sending, because something changed or it was too old",
        }.get(action.status, action.status)
    return {
        "chat_id": settings.telegram_chat_id,
        "text": f"{head}\n\n{body}\n\n[{state}]",
        "link_preview_options": {"is_disabled": True},
        "reply_markup": {"inline_keyboard": rows},
    }


async def _show(db: AsyncSession, token: str, action: AgentAction) -> None:
    payload = await render(db, action)
    if action.telegram_message_id is None:
        result = await sales_bot.call(token, "sendMessage", payload)
        action.telegram_message_id = int(result["message_id"])
    else:
        try:
            await sales_bot.call(token, "editMessageText", {**payload, "message_id": action.telegram_message_id})
        except sales_bot.BotError as exc:
            # Deleted or unchanged messages cannot be edited; do not try forever.
            if "message" not in str(exc).lower():
                raise
    action.telegram_status = action.status


async def sync(db: AsyncSession, *, enabled: bool) -> int:
    """Post new drafts and refresh decided ones. Commits after each message."""
    global _paused_until
    if not group_ready() or time.monotonic() < _paused_until:
        return 0
    token = (await sales_bot.load_bot(db)).get(sales_bot.TOKEN_KEY)
    if not token:
        return 0
    target = str(settings.telegram_chat_id).strip()
    if not await private_destination(target, lambda: sales_bot.call(token, "getChat", {"chat_id": target})):
        _paused_until = time.monotonic() + BACKOFF_SECONDS
        return 0
    changed = and_(AgentAction.telegram_message_id.is_not(None), AgentAction.telegram_status.is_distinct_from(AgentAction.status))
    fresh = and_(AgentAction.telegram_message_id.is_(None), AgentAction.status == "pending")
    done = 0
    while done < PER_PASS:
        action = await db.scalar(
            select(AgentAction)
            .where(or_(changed, fresh) if enabled else changed)
            # Someone may have posted long ago; old finished drafts need no update.
            .where(AgentAction.created_at > utcnow() - timedelta(days=14))
            .order_by(AgentAction.telegram_message_id.is_(None), AgentAction.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if action is None:
            break
        try:
            await _show(db, token, action)
        except sales_bot.BotError as exc:
            await db.rollback()
            _paused_until = time.monotonic() + BACKOFF_SECONDS
            logger.warning("approvals could not reach the Telegram group: %s", exc)
            break
        await db.commit()
        done += 1
    return done


def is_approval(query: dict[str, Any]) -> bool:
    return str(query.get("data") or "")[:3] in {"ap:", "no:", "st:"}


async def handle(db: AsyncSession, token: str, query: dict[str, Any]) -> None:
    """A button press in the group. Always answers the person who pressed."""
    from app.services import agent_team

    async def tell(text: str, *, alert: bool = True) -> None:
        try:
            await sales_bot.call(token, "answerCallbackQuery", {"callback_query_id": query.get("id"), "text": text[:200], "show_alert": alert})
        except sales_bot.BotError:
            pass  # the press may be too old to answer; the group message still updates

    message = query.get("message") or {}
    if not group_ready() or str((message.get("chat") or {}).get("id")) != str(settings.telegram_chat_id).strip():
        await tell("This button does not work here.")
        return
    admin = await db.scalar(
        select(User).where(
            User.telegram_chat_id == (query.get("from") or {}).get("id"),
            User.is_active.is_(True),
            User.platform_role.in_(["admin", "super_admin"]),
        )
    )
    if admin is None:
        await tell("Only a connected Chmaba admin can do this. In the admin panel, open AI team, Agents and settings, and press Connect my Telegram.")
        return
    kind, _, key = str(query["data"]).partition(":")
    try:
        action_id = UUID(hex=key)
    except ValueError:
        await tell("This button is not valid.")
        return
    action = await db.get(AgentAction, action_id)
    if action is None or action.telegram_message_id != message.get("message_id"):
        await tell("This draft no longer exists.")
        return
    admin_id = admin.id
    try:
        if kind == "ap":
            if len(action.body) > MAX_SHOWN:
                raise agent_team.ActionConflict("Open the admin panel to read the whole message first.")
            action = await agent_team.approve(db, action_id, actor_id=admin_id)
            answer = "Sent" if action.status == "sent" else "Approved. Now send it yourself."
        elif kind == "st":
            action, answer = await agent_team.mark_sent(db, action_id), "Marked as sent"
        else:
            action, answer = await agent_team.dismiss(db, action_id, actor_id=admin_id), "Dismissed"
        db.add(
            AuditLog(
                actor_user_id=admin_id, action=f"admin.agent_action_{ {'ap': 'approved', 'st': 'sent', 'no': 'dismissed'}[kind] }",
                entity_type="agent_action", entity_id=action_id, details={"kind": action.kind, "status": action.status, "via": "telegram"},
            )
        )
        await db.commit()
        await tell(answer, alert=False)
    except (agent_team.ActionConflict, agent_team.ActionNotFound) as exc:
        await db.rollback()
        await tell(str(exc) or "This draft no longer exists.")
    action = await db.get(AgentAction, action_id, populate_existing=True)
    if action is not None and action.telegram_status != action.status:
        try:
            await _show(db, token, action)
            await db.commit()
        except sales_bot.BotError:
            await db.rollback()  # the next pass updates it
