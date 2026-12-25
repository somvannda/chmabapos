"""The AI agent team: five workers that prepare growth and support work.

============  ==============================================================
activation    Drafts a message to merchants who signed up but do not sell yet.
support       Drafts a reply to chats waiting for a person.
leads         Finds shops that could become merchants, and scores them.
sales         Drafts a first message or a follow-up for the best leads.
manager       Counts what happened and what is waiting, once a day.
============  ==============================================================

The rule that shapes everything here: **agents never send anything.** They
insert ``AgentAction`` rows with status ``pending``. A platform admin approves
each one. A merchant message is then sent through the normal support chat. A
lead message becomes ``ready`` and the admin sends it by hand, because neither
Telegram nor Facebook lets a bot write first to someone who never wrote to it.

Before a merchant message goes out, the facts it was written from are read
again (``guard``). If the merchant has moved on, the draft expires instead.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import SessionLocal, engine
from app.models import (
    AgentAction,
    AgentRun,
    Company,
    Plan,
    PlatformActivity,
    PlatformSetting,
    SalesLead,
    SupportChatConversation,
    SupportChatMessage,
    SupportTicket,
    utcnow,
)
from app.services import ai as ai_service
from app.services import sales_leads as leads_service
from app.services import support as support_service
from app.services import support_chat as support_chat_service
from app.services import support_outreach as outreach_service
from app.services.activation import build_stalled_merchants
from app.services.mailing import suppressed_emails
from app.services.telegram_digest import day_window, digest_timezone
from app.telegram import send_telegram_message
from app.verticals import VERTICAL_LABELS

logger = logging.getLogger("chmaba.agents")

AGENTS = ("support", "activation", "leads", "sales", "manager")
CONFIG_KEY = "agent_team_config"
LOCK_BASE = 0x9B2A000

LANGUAGES = ("km", "en", "both")
MAX_BODY_CHARS = 4000
DRAFT_LIFETIME = timedelta(days=7)
MERCHANT_COOLDOWN = timedelta(days=14)
MAX_MERCHANT_MESSAGES = 3
QUIET_AFTER_CHAT = timedelta(days=7)
DORMANT_AFTER = timedelta(days=14)
FOLLOW_UP_AFTER = timedelta(days=4)
MAX_LEAD_MESSAGES = 3
STUCK_RUN_AFTER = timedelta(minutes=30)

DEFAULT_CONFIG: dict[str, Any] = {
    # Everything starts off, so a deploy alone never spends money or searches.
    "agents": {
        "support": {"enabled": False, "limit": 20},
        "activation": {"enabled": False, "limit": 10},
        "leads": {"enabled": False, "limit": 40},
        "sales": {"enabled": False, "limit": 10},
        "manager": {"enabled": False, "limit": 1},
    },
    "language": "both",
    "areas": ["phnom_penh"],
    "verticals": ["electronics", "coffee", "restaurant", "mart", "shop"],
}
LIMIT_MAX = {"support": 50, "activation": 30, "leads": 100, "sales": 30, "manager": 1}


class ActionNotFound(Exception):
    """No such draft."""


class ActionConflict(Exception):
    """The draft can no longer be handled this way; the message says why."""


# --------------------------------------------------------------------------- config


def normalize_config(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    agents_raw = raw.get("agents") if isinstance(raw.get("agents"), dict) else {}
    agents = {}
    for agent, defaults in DEFAULT_CONFIG["agents"].items():
        row = agents_raw.get(agent) if isinstance(agents_raw.get(agent), dict) else {}
        try:
            limit = int(row.get("limit", defaults["limit"]))
        except (TypeError, ValueError):
            limit = defaults["limit"]
        agents[agent] = {
            "enabled": bool(row.get("enabled", defaults["enabled"])),
            "limit": max(1, min(limit, LIMIT_MAX[agent])),
        }
    language = raw.get("language")

    def known(key: str, allowed) -> list[str]:
        values = raw.get(key)
        if not isinstance(values, list):
            return list(DEFAULT_CONFIG[key])
        return [value for value in allowed if value in values] or list(DEFAULT_CONFIG[key])

    return {
        "agents": agents,
        "language": language if language in LANGUAGES else DEFAULT_CONFIG["language"],
        "areas": known("areas", leads_service.AREAS),
        "verticals": known("verticals", DEFAULT_CONFIG["verticals"]),
    }


async def load_config(db: AsyncSession) -> dict[str, Any]:
    row = await db.get(PlatformSetting, CONFIG_KEY)
    try:
        raw = json.loads(row.value) if row is not None and row.value else {}
    except ValueError:
        raw = {}
    return normalize_config(raw)


async def save_config(db: AsyncSession, changes: dict[str, Any]) -> dict[str, Any]:
    """Merge ``changes`` into the stored settings. The caller commits."""
    current = await load_config(db)
    for agent, values in (changes.get("agents") or {}).items():
        if agent in current["agents"]:
            current["agents"][agent].update({key: value for key, value in values.items() if value is not None})
    for key in ("language", "areas", "verticals"):
        if changes.get(key) is not None:
            current[key] = changes[key]
    config = normalize_config(current)
    row = await db.get(PlatformSetting, CONFIG_KEY)
    if row is None:
        db.add(PlatformSetting(key=CONFIG_KEY, value=json.dumps(config)))
    else:
        row.value = json.dumps(config)
    return config


# --------------------------------------------------------------------------- drafts


async def _queue(db: AsyncSession, **values: Any) -> bool:
    """Insert one pending draft. False when the same one is already open."""
    values["title"] = values["title"][:200]
    values["body"] = values["body"].strip()[:MAX_BODY_CHARS]
    try:
        async with db.begin_nested():
            db.add(AgentAction(status="pending", **values))
    except IntegrityError:
        return False
    return True


async def _room(db: AsyncSession, agent: str, limit: int) -> int:
    """How many drafts this agent may add now.

    The limit caps both a day's drafts and the unread pile, so a queue nobody
    looks at stops growing (and stops costing AI calls).
    """
    start, _ = day_window()
    today = await db.scalar(select(func.count(AgentAction.id)).where(AgentAction.agent == agent, AgentAction.created_at >= start)) or 0
    waiting = await db.scalar(select(func.count(AgentAction.id)).where(AgentAction.agent == agent, AgentAction.status == "pending")) or 0
    return max(0, limit - max(today, waiting))


async def expire_old_drafts(db: AsyncSession) -> int:
    rows = (
        await db.execute(
            select(AgentAction).where(AgentAction.status == "pending", AgentAction.created_at < utcnow() - DRAFT_LIFETIME)
        )
    ).scalars().all()
    for row in rows:
        row.status = "expired"
        row.decided_at = utcnow()
    return len(rows)


LANGUAGE_RULE = {
    "km": "Write in natural, polite Khmer (ភាសាខ្មែរ). Keep product names and button names in English.",
    "en": "Write in simple English.",
    "both": "Write it in natural, polite Khmer first, then the same message in simple English below it, separated by a line with only ---.",
}

ACTIVATION_SYSTEM = (
    "You write one short message from the Chmaba team to a shop owner in Cambodia who already has a Chmaba account. "
    "Chmaba is a cloud point-of-sale. Use ONLY the MERCHANT CONTEXT. Never invent facts, results, discounts, prices or promises, "
    "and never blame the owner. Goal: help them take the single next setup step. Mention at most one fact about their account, "
    "offer to do that step together, and end with one easy question. Under 80 words per language. Plain text, no links, no emoji, "
    "no signature. {language} Return strict JSON only: "
    '{{"title": "short subject under 60 characters", "body": "..."}}'
)

SALES_SYSTEM = (
    "You write one short message to a shop owner in Cambodia who does not use Chmaba yet. A person from Chmaba will read it, edit it "
    "and send it themselves. Use ONLY the FACTS and the SHOP. Never invent customers, results, statistics, discounts, percentages, "
    "prices or features, and never pretend to have visited, bought there or met the owner. Say you are from Chmaba, name one benefit "
    "that fits this kind of shop, offer a free 15-minute setup, and end with one easy question. Say they can tell us if they do not "
    "want more messages. Under 80 words per language. Plain text, no emoji. The only link allowed is https://chmaba.com. {language} "
    'Return strict JSON only: {{"title": "short label", "body": "..."}}'
)

# What Chmaba really does for each trade, taken from docs/capabilities-and-gaps.md.
BENEFITS: dict[str, tuple[str, str]] = {
    "electronics": (
        "It tracks phones and devices by IMEI or serial number, with warranty and repairs.",
        "វាជួយតាមដានទូរស័ព្ទ និងឧបករណ៍តាមលេខ IMEI ឬ Serial រួមទាំងការធានា និងការជួសជុល។",
    ),
    "coffee": (
        "It handles drink sizes and add-ons, and takes ingredients off your stock by itself.",
        "វាជួយលក់ភេសជ្ជៈតាមទំហំ និងគ្រឿងបន្ថែម ហើយកាត់ស្តុកគ្រឿងផ្សំដោយស្វ័យប្រវត្តិ។",
    ),
    "restaurant": (
        "It runs your tables and kitchen screen, and guests can order from a QR code at the table.",
        "វាជួយគ្រប់គ្រងតុ និងផ្ទះបាយ ហើយភ្ញៀវអាចកុម្ម៉ង់តាម QR នៅលើតុ។",
    ),
    "mart": (
        "It scans barcodes, sells by weight, and warns you before stock expires.",
        "វាជួយស្កេនបាកូដ លក់តាមទម្ងន់ និងជូនដំណឹងមុនពេលទំនិញផុតកំណត់។",
    ),
    "shop": (
        "It keeps sales, stock and KHQR payments in one place.",
        "វាជួយកត់ត្រាការលក់ ស្តុក និងការទូទាត់តាម KHQR នៅកន្លែងតែមួយ។",
    ),
}
BENEFITS["general"] = BENEFITS["shop"]


def lead_template(lead: SalesLead, language: str, *, follow_up: bool) -> str:
    """The message used when the AI is off or its draft breaks a rule."""
    benefit_en, benefit_km = BENEFITS.get(lead.vertical, BENEFITS["general"])
    if follow_up:
        khmer = (
            f"សួស្តី {lead.name}! ខ្ញុំមកពី Chmaba។ ខ្ញុំសូមសួរតាមដានសារមុនរបស់ខ្ញុំ។ "
            "បើលោកអ្នកចង់សាកល្បង ខ្ញុំអាចជួយបញ្ចូលទំនិញដំបូងជូនដោយឥតគិតថ្លៃ។ "
            "តើថ្ងៃណាងាយស្រួលសម្រាប់លោកអ្នក? បើមិនចាប់អារម្មណ៍ទេ សូមប្រាប់មក យើងនឹងមិនផ្ញើសារទៀតទេ។"
        )
        english = (
            f"Hello {lead.name}, this is Chmaba again, following up on my last message. If you would like to try it, I can help you add "
            "your first products for free. Which day suits you? If you are not interested, just tell me and we will not message again."
        )
    else:
        khmer = (
            f"សួស្តី {lead.name}! ខ្ញុំមកពី Chmaba ដែលជាប្រព័ន្ធលក់ (POS) សម្រាប់ហាងនៅកម្ពុជា។ {benefit_km} "
            "លោកអ្នកអាចចាប់ផ្តើមដោយឥតគិតថ្លៃ ហើយខ្ញុំអាចជួយរៀបចំជូនក្នុងរយៈពេលប្រហែល ១៥ នាទី។ "
            "តើលោកអ្នកចង់សាកល្បងទេ? https://chmaba.com\n\nបើមិនចាប់អារម្មណ៍ទេ សូមប្រាប់មក យើងនឹងមិនផ្ញើសារទៀតទេ។"
        )
        english = (
            f"Hello {lead.name}, I am from Chmaba, a point-of-sale system for shops in Cambodia. {benefit_en} You can start for free, and "
            "I can help you set it up in about 15 minutes. Would you like to try it? https://chmaba.com\n\n"
            "If you are not interested, just tell me and we will not message again."
        )
    return {"km": khmer, "en": english}.get(language, f"{khmer}\n\n---\n\n{english}")


def merchant_template(context: outreach_service.OutreachContext, language: str) -> str:
    """The activation message used when the AI is off or its draft breaks a rule."""
    store = context.store.name if context.store is not None else context.company.name
    english = re.sub(r"\n{3,}", "\n\n", outreach_service.fallback_draft(context))
    step = {
        "catalogue": f"ខ្ញុំឃើញថា {store} មិនទាន់មានទំនិញផ្ទាល់ខ្លួននៅក្នុង Chmaba នៅឡើយទេ។ ខ្ញុំអាចជួយបញ្ចូលទំនិញដំបូងជាមួយលោកអ្នក។",
        "first_sale": f"ខ្ញុំឃើញថា {store} មានទំនិញរួចហើយ ប៉ុន្តែមិនទាន់បានកត់ត្រាការលក់នៅឡើយទេ។ ខ្ញុំអាចបង្ហាញរបៀបលក់លើកដំបូងជូនលោកអ្នក។",
        "dormant": f"ខ្ញុំឃើញថា {store} មិនបានកត់ត្រាការលក់មួយរយៈហើយ។ ខ្ញុំចង់ដឹងថាតើមានបញ្ហាអ្វីដែលយើងអាចជួយបានទេ។",
    }.get(context.stage, "ខ្ញុំសូមសួរសុខទុក្ខ និងចង់ដឹងថាតើយើងអាចជួយអ្វីបាន។")
    khmer = f"សួស្តី! ខ្ញុំមកពីក្រុម Chmaba។\n\n{step}\n\nតើពេលណាងាយស្រួលសម្រាប់លោកអ្នក?"
    return {"km": khmer, "en": english}.get(language, f"{khmer}\n\n---\n\n{english}")


_MONEY = re.compile(r"(?:\$|USD)\s*([0-9]+(?:[.,][0-9]+)?)|([0-9]+(?:[.,][0-9]+)?)\s*(?:USD|\$|ដុល្លារ|dollars?)", re.IGNORECASE)
_LINK = re.compile(r"(?:https?://|www\.)[^\s)>\]]+", re.IGNORECASE)


def broken_claim(body: str, *, prices: set[str], links: bool) -> str | None:
    """Why a draft may not be shown, or ``None``. A plain check on the model."""
    for first, second in _MONEY.findall(body):
        if (first or second).replace(",", ".") not in prices:
            return "it quoted a price that is not on your plans"
    if "%" in body or "ភាគរយ" in body:
        return "it quoted a percentage"
    for link in _LINK.findall(body):
        if not links or link.rstrip(".,!?។/").lower() != "https://chmaba.com":
            return "it added a link that is not yours"
    return None


async def _compose(db: AsyncSession, *, system: str, prompt: str, company_id: UUID | None) -> tuple[str, str]:
    result = await ai_service.complete_chat(
        db, system=system, messages=[{"role": "user", "content": prompt}], temperature=0.5, max_tokens=1200
    )
    usage = dict(result.get("usage") or {})
    usage.setdefault("provider", result.get("provider"))
    usage.setdefault("model", result.get("model"))
    await support_service.record_usage(usage=usage, company_id=company_id)
    raw = result.get("content") or ""
    start, end = raw.find("{"), raw.rfind("}")
    try:
        payload = json.loads(raw[start : end + 1], strict=False) if start != -1 and end > start else {}
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    return str(payload.get("title") or "").strip(), str(payload.get("body") or "").strip()


# --------------------------------------------------------------------------- agents


async def _dormant_merchants(db: AsyncSession) -> list[dict[str, Any]]:
    """Merchants who used to sell and stopped, most recent first."""
    rows = await db.execute(
        text(
            """
            SELECT co.id AS company_id, max(o.created_at) AS last_sale_at
            FROM companies co
            JOIN stores st ON st.company_id = co.id
            JOIN orders o ON o.store_id = st.id AND o.status = 'paid'
            WHERE co.is_active
            GROUP BY co.id
            HAVING max(o.created_at) < :before
            ORDER BY max(o.created_at) DESC
            LIMIT 200
            """
        ),
        {"before": utcnow() - DORMANT_AFTER},
    )
    return [dict(row) for row in rows.mappings().all()]


async def _owner_id(db: AsyncSession, company_id: UUID) -> UUID | None:
    return await db.scalar(
        text(
            "SELECT m.user_id FROM memberships m JOIN users u ON u.id = m.user_id "
            "WHERE m.company_id = :company_id AND m.role = 'owner' AND m.status = 'active' "
            "AND u.is_active AND u.platform_role IS NULL ORDER BY m.created_at LIMIT 1"
        ),
        {"company_id": company_id},
    )


async def _recently_messaged(db: AsyncSession, company_id: UUID) -> bool:
    """Leave a merchant alone after a message, a dismissal or a live chat."""
    now = utcnow()
    actions = (
        await db.execute(
            select(AgentAction.status, AgentAction.created_at).where(
                AgentAction.company_id == company_id, AgentAction.agent == "activation"
            )
        )
    ).all()
    if any(row.status == "pending" for row in actions):
        return True
    if any(row.created_at > now - MERCHANT_COOLDOWN for row in actions):
        return True
    if sum(row.status == "sent" for row in actions) >= MAX_MERCHANT_MESSAGES:
        return True
    last_chat = await db.scalar(
        select(func.max(SupportChatConversation.last_message_at)).where(SupportChatConversation.company_id == company_id)
    )
    return last_chat is not None and last_chat > now - QUIET_AFTER_CHAT


async def run_activation(db: AsyncSession, config: dict[str, Any]) -> dict[str, Any]:
    room = await _room(db, "activation", config["agents"]["activation"]["limit"])
    stalled = (await build_stalled_merchants(db, days=3650, limit=500))["merchants"]
    # Newest first: someone who signed up last week still remembers why.
    stalled.sort(key=lambda row: row["workspace_at"], reverse=True)
    stalled = [row for row in stalled if row["days_stalled"] >= 1]
    dormant = await _dormant_merchants(db)
    drafted = fallback = 0
    seen_owners: set[UUID] = set()
    for candidate in [*stalled, *dormant]:
        if drafted >= room:
            break
        company_id = candidate["company_id"]
        owner_id = await _owner_id(db, company_id)
        if owner_id is None or owner_id in seen_owners or await _recently_messaged(db, company_id):
            continue
        try:
            context = await outreach_service.build_context(db, user_id=owner_id, company_id=company_id)
        except outreach_service.OutreachTargetNotFound:
            continue
        if context.stage not in {"catalogue", "first_sale", "dormant"}:
            continue
        if await suppressed_emails(db, [context.user.email]):
            continue  # they unsubscribed from outreach
        seen_owners.add(owner_id)
        title, body, source = "", "", "ai"
        try:
            title, body = await _compose(
                db,
                system=ACTIVATION_SYSTEM.format(language=LANGUAGE_RULE[config["language"]]),
                prompt=f"MERCHANT CONTEXT:\n{context.as_text()}",
                company_id=company_id,
            )
            if body and broken_claim(body, prices=set(), links=False):
                body = ""
        except (ai_service.AIError, ai_service.AINotConfiguredError) as exc:
            logger.warning("activation agent used the template for %s: %s", company_id, exc)
        if not body:
            body, source = merchant_template(context, config["language"]), "template"
        added = await _queue(
            db,
            agent="activation",
            kind="merchant_message",
            channel="support_chat",
            title=title or outreach_service.fallback_subjects(context)[0],
            body=body,
            reason=f"{context.stage_label}. {context.stage_detail}",
            evidence=context.lines(),
            guard={"stage": context.stage, "product_count": context.product_count, "paid_orders": context.paid_orders},
            dedupe_key=f"activation:{company_id}",
            source=source,
            company_id=company_id,
            user_id=owner_id,
        )
        if added:
            drafted += 1
            fallback += source == "template"
            await db.commit()  # keep finished drafts if a later AI call fails
    summary = f"Drafted {drafted} message{'' if drafted == 1 else 's'} for {len(stalled)} stalled and {len(dormant)} quiet merchants."
    if room == 0:
        summary = "Paused: today's limit is used or the drafts are still waiting for you."
    return {"summary": summary, "drafted": drafted, "templates": fallback, "stalled": len(stalled), "dormant": len(dormant)}


async def _last_seq(db: AsyncSession, conversation_id: UUID) -> int:
    return int(
        await db.scalar(select(func.max(SupportChatMessage.seq)).where(SupportChatMessage.conversation_id == conversation_id)) or 0
    )


async def run_support(db: AsyncSession, config: dict[str, Any]) -> dict[str, Any]:
    waiting = (
        await db.execute(
            select(SupportChatConversation)
            .where(
                # A hand-off often follows an assistant answer, so a waiting chat
                # counts whoever wrote last, unless the team already replied.
                or_(
                    and_(
                        SupportChatConversation.status == "waiting",
                        SupportChatConversation.last_message_author.is_distinct_from("agent"),
                    ),
                    and_(
                        SupportChatConversation.status == "live",
                        SupportChatConversation.last_message_author == "merchant",
                    ),
                )
            )
            .order_by(SupportChatConversation.priority.desc(), SupportChatConversation.last_message_at.asc().nulls_last())
            .limit(100)
        )
    ).scalars().all()
    drafted = gaps = 0
    problem = None
    limit = config["agents"]["support"]["limit"]
    for conversation in waiting:
        seq = await _last_seq(db, conversation.id)
        key = f"support:{conversation.id}"
        previous = (
            await db.execute(
                select(AgentAction).where(AgentAction.dedupe_key == key).order_by(AgentAction.created_at.desc()).limit(1)
            )
        ).scalar_one_or_none()
        if previous is not None and previous.guard.get("last_seq") == seq:
            continue  # already drafted, or already dismissed, for this message
        if previous is not None and previous.status == "pending":
            previous.status = "expired"  # the merchant wrote again
            previous.decided_at = utcnow()
            await db.flush()
        if await _room(db, "support", limit) == 0:
            break
        try:
            result = await support_chat_service.suggest_reply(db, conversation)
        except ai_service.AINotConfiguredError as exc:
            problem = str(exc)
            break
        except ai_service.AIError as exc:
            problem = str(exc)
            continue
        if not result["body"]:
            continue
        company = await db.get(Company, conversation.company_id)
        gaps += not result["matched"]
        added = await _queue(
            db,
            agent="support",
            kind="support_reply",
            channel="support_chat",
            title=f"{conversation.reference} · {conversation.subject or 'Support chat'}",
            body=result["body"],
            reason=(
                "A help guide covers this question."
                if result["matched"]
                else "No help guide covers this question. Check the answer carefully, and consider adding a guide."
            ),
            evidence=[f"{company.name if company else 'Merchant'} · last message: {conversation.last_message_preview or '(no text)'}"],
            guard={"last_seq": seq, "matched": result["matched"]},
            dedupe_key=key,
            company_id=conversation.company_id,
            user_id=conversation.user_id,
            conversation_id=conversation.id,
        )
        drafted += added
        await db.commit()
    summary = f"Drafted {drafted} repl{'y' if drafted == 1 else 'ies'}. {len(waiting)} chat{'' if len(waiting) == 1 else 's'} waiting for a person."
    if problem:
        summary += f" AI problem: {problem}"
    return {"summary": summary, "drafted": drafted, "waiting": len(waiting), "guide_gaps": gaps, "problem": problem}


async def run_leads(db: AsyncSession, config: dict[str, Any]) -> dict[str, Any]:
    found: list[SalesLead] = []
    problems: list[str] = []
    for area in config["areas"]:
        try:
            found.extend(await leads_service.search_area(area, config["verticals"]))
        except leads_service.LeadSearchError as exc:
            problems.append(str(exc))
    if problems and not found:
        raise leads_service.LeadSearchError(" ".join(problems))
    fresh = await leads_service.drop_known(db, found)
    # A shop nobody can reach is not a lead worth a person's time.
    reachable = [lead for lead in fresh if leads_service.best_channel(lead) != "visit"]
    picked = leads_service.balance(reachable, config["agents"]["leads"]["limit"])
    db.add_all(picked)
    await db.flush()
    summary = f"Added {len(picked)} new shops from {len(found)} on the map. {len(reachable) - len(picked)} more with contact details are left for next time."
    if problems:
        summary += " " + " ".join(problems)
    return {"summary": summary, "added": len(picked), "found": len(found), "reachable": len(reachable)}


async def _plan_prices(db: AsyncSession) -> dict[str, str]:
    rows = (await db.execute(select(Plan).where(Plan.is_active.is_(True)))).scalars().all()
    return {plan.name: f"{plan.monthly_price:.2f}" for plan in rows if plan.monthly_price and plan.monthly_price > 0}


async def run_sales(db: AsyncSession, config: dict[str, Any]) -> dict[str, Any]:
    room = await _room(db, "sales", config["agents"]["sales"]["limit"])
    now = utcnow()
    open_leads = select(AgentAction.lead_id).where(AgentAction.lead_id.is_not(None), AgentAction.status.in_(["pending", "ready"]))
    dismissed = select(AgentAction.lead_id).where(
        AgentAction.lead_id.is_not(None), AgentAction.status == "dismissed", AgentAction.decided_at > now - MERCHANT_COOLDOWN
    )
    base = select(SalesLead).where(SalesLead.id.not_in(open_leads), SalesLead.id.not_in(dismissed))
    due = (
        await db.execute(
            base.where(
                SalesLead.status == "contacted",
                SalesLead.contact_count < MAX_LEAD_MESSAGES,
                SalesLead.next_follow_up_at <= now,
            )
            .order_by(SalesLead.next_follow_up_at)
            .limit(room)
        )
    ).scalars().all()
    new = (
        await db.execute(
            base.where(SalesLead.status == "new").order_by(SalesLead.score.desc(), SalesLead.created_at).limit(room - len(due))
        )
    ).scalars().all() if room > len(due) else []
    prices = await _plan_prices(db)
    plan_text = ", ".join(f"{name} ${price} a month" for name, price in prices.items())
    drafted = {"first": 0, "follow_up": 0}
    templates = 0
    for lead in [*due, *new]:
        follow_up = lead.status == "contacted"
        channel = leads_service.best_channel(lead)
        benefit = BENEFITS.get(lead.vertical, BENEFITS["general"])[0]
        facts = [
            f"What it does for this trade: {benefit}",
            "There is a free plan for one shop and one owner. No payment details are needed to start.",
            f"Paid plans: {plan_text}." if plan_text else "",
            "It works in a web browser.",
        ]
        shop = [
            f"Name: {lead.name}",
            f"Business type: {VERTICAL_LABELS.get(lead.vertical, 'Shop')}",
            f"Area: {lead.area or 'Cambodia'}",
            f"Channel: {channel}",
            "This is a follow-up. They have not replied to an earlier message." if follow_up else "This is the first message.",
        ]
        body, source, note = "", "ai", None
        try:
            _, body = await _compose(
                db,
                system=SALES_SYSTEM.format(language=LANGUAGE_RULE[config["language"]]),
                prompt="FACTS:\n" + "\n".join(filter(None, facts)) + "\n\nSHOP:\n" + "\n".join(shop),
                company_id=None,
            )
            note = broken_claim(body, prices=set(prices.values()), links=True) if body else None
        except (ai_service.AIError, ai_service.AINotConfiguredError) as exc:
            logger.warning("sales agent used the template for lead %s: %s", lead.id, exc)
            body = ""
        if not body or note:
            body, source = lead_template(lead, config["language"], follow_up=follow_up), "template"
        added = await _queue(
            db,
            agent="sales",
            kind="lead_follow_up" if follow_up else "lead_first_message",
            channel=channel,
            title=lead.name,
            body=body,
            reason=(f"No reply since {lead.last_contacted_at:%d %b}." if follow_up and lead.last_contacted_at else f"Lead score {lead.score} of 100.")
            + (f" The AI draft was replaced because {note}." if note else ""),
            evidence=list(lead.score_reasons or []),
            guard={"lead_status": lead.status, "contact_count": lead.contact_count},
            dedupe_key=f"lead:{lead.id}",
            source=source,
            lead_id=lead.id,
        )
        if added:
            drafted["follow_up" if follow_up else "first"] += 1
            templates += source == "template"
            await db.commit()
    summary = f"Drafted {drafted['first']} first messages and {drafted['follow_up']} follow-ups."
    if room == 0:
        summary = "Paused: today's limit is used or the drafts are still waiting for you."
    elif not due and not new:
        summary = "No leads are ready for a message. Run the lead finder or add shops."
    return {"summary": summary, **drafted, "templates": templates}


async def collect_brief(db: AsyncSession) -> dict[str, Any]:
    """The manager's numbers. Counted from rows; no AI is involved."""
    week = utcnow() - timedelta(days=7)

    async def count(model, *where) -> int:
        return int(await db.scalar(select(func.count(model.id)).where(*where)) or 0)

    oldest = await db.scalar(
        select(func.min(SupportChatConversation.last_message_at)).where(
            SupportChatConversation.status == "waiting"
        )
    )
    return {
        "approvals": await count(AgentAction, AgentAction.status == "pending"),
        "ready_to_send": await count(AgentAction, AgentAction.status == "ready"),
        "chats_waiting": await count(SupportChatConversation, SupportChatConversation.status == "waiting"),
        "oldest_wait_hours": round((utcnow() - oldest).total_seconds() / 3600, 1) if oldest else None,
        "open_tickets": await count(SupportTicket, SupportTicket.status == "open"),
        "stalled_merchants": len((await build_stalled_merchants(db, days=3650, limit=500))["merchants"]),
        "guide_gaps_7d": await count(PlatformActivity, PlatformActivity.event_type == "support.no_match", PlatformActivity.created_at >= week),
        "merchant_messages_7d": await count(AgentAction, AgentAction.agent == "activation", AgentAction.status == "sent", AgentAction.sent_at >= week),
        "leads_new": await count(SalesLead, SalesLead.status == "new"),
        "leads_contacted_7d": await count(SalesLead, SalesLead.last_contacted_at >= week),
        "leads_talking": await count(SalesLead, SalesLead.status.in_(["replied", "demo"])),
        "leads_won": await count(SalesLead, SalesLead.status == "won"),
    }


def render_brief(stats: dict[str, Any]) -> str:
    lines = ["Chmaba AI team: daily brief", ""]
    if stats["approvals"] or stats["ready_to_send"]:
        lines.append(f"For you: {stats['approvals']} drafts to approve, {stats['ready_to_send']} approved messages to send by hand.")
    else:
        lines.append("For you: nothing is waiting for approval.")
    wait = f" (oldest {stats['oldest_wait_hours']} h)" if stats["oldest_wait_hours"] is not None else ""
    lines += [
        f"Support: {stats['chats_waiting']} chats waiting{wait}, {stats['open_tickets']} open tickets, {stats['guide_gaps_7d']} questions without a guide this week.",
        f"Activation: {stats['stalled_merchants']} merchants have never sold, {stats['merchant_messages_7d']} messaged this week.",
        f"Sales: {stats['leads_new']} new leads, {stats['leads_contacted_7d']} contacted this week, {stats['leads_talking']} in conversation, {stats['leads_won']} won.",
    ]
    if settings.platform_admin_url:
        lines += ["", f"{settings.platform_admin_url.rstrip('/')}/agents"]
    return "\n".join(lines)


async def run_manager(db: AsyncSession, config: dict[str, Any]) -> dict[str, Any]:
    stats = await collect_brief(db)
    brief = render_brief(stats)
    # The internal operations group only; this never goes to a merchant.
    stats["telegram"] = await send_telegram_message(brief)
    return {"summary": brief, **stats}


RUNNERS = {
    "support": run_support,
    "activation": run_activation,
    "leads": run_leads,
    "sales": run_sales,
    "manager": run_manager,
}


# --------------------------------------------------------------------------- running


async def start_run(db: AsyncSession, agent: str, trigger: str) -> AgentRun:
    run = AgentRun(agent=agent, trigger=trigger, status="running", stats={})
    db.add(run)
    await db.commit()
    return run


async def execute_run(run_id: UUID, agent: str) -> None:
    """Do one agent's work and record the outcome. Never raises.

    The advisory lock lives on its own connection, so a manual run and the
    worker cannot do the same work at the same time.
    """
    status, summary, stats = "failed", "The run stopped unexpectedly. Check the API logs.", {}
    try:
        async with engine.connect() as lock_conn:
            if not await lock_conn.scalar(select(func.pg_try_advisory_xact_lock(LOCK_BASE + AGENTS.index(agent)))):
                status, summary = "skipped", "This agent was already running."
            else:
                async with SessionLocal() as db:
                    await expire_old_drafts(db)
                    stats = await RUNNERS[agent](db, await load_config(db))
                    summary = stats.pop("summary")
                    await db.commit()
                    status = "ok"
    except leads_service.LeadSearchError as exc:
        summary = str(exc)
    except Exception:
        logger.exception("agent %s failed", agent)
    async with SessionLocal() as db:
        run = await db.get(AgentRun, run_id)
        if run is not None:
            run.status, run.summary, run.stats, run.finished_at = status, summary, stats, utcnow()
            await db.commit()


INTERVALS = {
    "support": timedelta(minutes=14),
    "activation": timedelta(days=1),
    "leads": timedelta(days=7),
    "sales": timedelta(days=1),
    "manager": timedelta(days=1),
}


def is_due(agent: str, last_started: datetime | None, now: datetime) -> bool:
    """Support runs around the clock; the rest once a day (or week) from 08:00."""
    if agent == "support":
        return last_started is None or now - last_started >= INTERVALS[agent]
    zone = digest_timezone()
    local = now.astimezone(zone)
    if local.hour < 8:
        return False
    if last_started is None:
        return True
    return (local.date() - last_started.astimezone(zone).date()) >= INTERVALS[agent]


async def run_due_agents(now: datetime | None = None) -> list[str]:
    """One worker pass: run each switched-on agent whose turn has come."""
    now = now or datetime.now(timezone.utc)
    async with SessionLocal() as db:
        config = await load_config(db)
        stuck = (
            await db.execute(select(AgentRun).where(AgentRun.status == "running", AgentRun.started_at < now - STUCK_RUN_AFTER))
        ).scalars().all()
        for run in stuck:
            run.status, run.summary, run.finished_at = "failed", "The server restarted during this run.", now
        await db.commit()
        last = dict(
            (
                await db.execute(
                    select(AgentRun.agent, func.max(AgentRun.started_at)).where(AgentRun.trigger == "schedule").group_by(AgentRun.agent)
                )
            ).all()
        )
    ran = []
    for agent in AGENTS:
        if not config["agents"][agent]["enabled"] or not is_due(agent, last.get(agent), now):
            continue
        async with SessionLocal() as db:
            run = await start_run(db, agent, "schedule")
        await execute_run(run.id, agent)
        ran.append(agent)
    return ran


# --------------------------------------------------------------------------- decisions


async def _locked_action(db: AsyncSession, action_id: UUID) -> AgentAction:
    """Row-locked, so a double click cannot send a message twice."""
    action = (
        await db.execute(select(AgentAction).where(AgentAction.id == action_id).with_for_update())
    ).scalar_one_or_none()
    if action is None:
        raise ActionNotFound
    return action


async def _expire(db: AsyncSession, action: AgentAction, message: str) -> None:
    action.status = "expired"
    action.decided_at = utcnow()
    await db.commit()
    raise ActionConflict(message)


async def approve(db: AsyncSession, action_id: UUID, *, actor_id: UUID, body: str | None = None) -> AgentAction:
    """Send a merchant message, or mark a lead message ready to send by hand."""
    action = await _locked_action(db, action_id)
    if action.status != "pending":
        raise ActionConflict(f"This draft is already {action.status}")
    final = (body if body is not None else action.body).strip()
    if not final:
        raise ActionConflict("Write a message first")
    if len(final) > MAX_BODY_CHARS:
        raise ActionConflict(f"Keep the message under {MAX_BODY_CHARS:,} characters")

    if action.kind == "support_reply":
        conversation = await db.get(SupportChatConversation, action.conversation_id)
        if conversation is None or conversation.status not in {"waiting", "live"}:
            await _expire(db, action, "This chat is already closed, so nothing was sent.")
        if await _last_seq(db, conversation.id) != action.guard.get("last_seq"):
            await _expire(db, action, "There is a newer message in this chat, so nothing was sent. Open the chat, or wait for a new draft.")
        await support_chat_service.send_agent_reply(db, conversation, final, actor_id=actor_id)
        action.status, action.sent_at = "sent", utcnow()
    elif action.kind == "merchant_message":
        try:
            context = await outreach_service.build_context(db, user_id=action.user_id, company_id=action.company_id)
        except outreach_service.OutreachTargetNotFound:
            await _expire(db, action, "This owner no longer has an active account, so nothing was sent.")
        if context.stage != action.guard.get("stage"):
            await _expire(db, action, f"This merchant has moved on ({context.stage_label.lower()}), so nothing was sent.")
        conversation, _, _, _ = await support_chat_service.message_merchant_first(
            db,
            company_id=action.company_id,
            user_id=action.user_id,
            store_id=context.store.id if context.store else None,
            subject=action.title[:120],
            body=final,
            actor_id=actor_id,
        )
        action.conversation_id = conversation.id
        action.status, action.sent_at = "sent", utcnow()
    else:
        lead = await db.get(SalesLead, action.lead_id)
        if lead is None or lead.status != action.guard.get("lead_status"):
            await _expire(db, action, "This lead's status has changed, so the draft was closed.")
        action.status = "ready"
    action.body = final
    action.decided_by, action.decided_at = actor_id, utcnow()
    return action


async def dismiss(db: AsyncSession, action_id: UUID, *, actor_id: UUID) -> AgentAction:
    action = await _locked_action(db, action_id)
    if action.status not in {"pending", "ready"}:
        raise ActionConflict(f"This draft is already {action.status}")
    action.status = "dismissed"
    action.decided_by, action.decided_at = actor_id, utcnow()
    return action


async def mark_sent(db: AsyncSession, action_id: UUID) -> AgentAction:
    """The admin sent an approved lead message themselves; start the follow-up clock."""
    action = await _locked_action(db, action_id)
    if action.status != "ready":
        raise ActionConflict("Approve this message first" if action.status == "pending" else f"This message is already {action.status}")
    now = utcnow()
    action.status, action.sent_at = "sent", now
    lead = await db.get(SalesLead, action.lead_id)
    if lead is not None:
        lead.contact_count += 1
        lead.last_contacted_at = now
        if lead.status == "new":
            lead.status = "contacted"
        lead.next_follow_up_at = now + FOLLOW_UP_AFTER if lead.contact_count < MAX_LEAD_MESSAGES else None
    return action


async def set_lead_status(db: AsyncSession, lead: SalesLead, status: str) -> None:
    """Change a lead's status and close drafts written for the old one."""
    if lead.status == status:
        return
    lead.status = status
    if status != "contacted":
        lead.next_follow_up_at = None
    rows = (
        await db.execute(select(AgentAction).where(AgentAction.lead_id == lead.id, AgentAction.status.in_(["pending", "ready"])))
    ).scalars().all()
    for row in rows:
        row.status = "expired"
        row.decided_at = utcnow()
