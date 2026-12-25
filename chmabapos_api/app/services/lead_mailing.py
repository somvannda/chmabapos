"""The bridge between sales leads and the Mailing tool.

A lead reaches Mailing only after a recorded yes (``email_consent_at``). It then
becomes a ``Contact`` in a "Leads: …" category, and may receive a short email
series that an admin wrote and switched on once. The series stops when the shop
signs up, talks to a person, is closed, or opts out on either channel.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from html import escape
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import (
    Contact,
    ContactCategory,
    EmailSend,
    EmailSuppression,
    MailingDripDelivery,
    PlatformSetting,
    SalesLead,
    User,
    utcnow,
)
from app.services import mailing, sales_leads
from app.services.contacts import normalize_email
from app.services.email_layout import marketing_email

SERIES_KEY = "lead_email_series"
SOURCE = "lead_series"
# Statuses where a person has taken over or the lead is finished.
STOPPED_STATUSES = ("demo", "won", "lost", "do_not_contact")
CATEGORY_LABELS = {
    "electronics": "Leads: phones and electronics",
    "coffee": "Leads: cafés",
    "restaurant": "Leads: restaurants",
    "mart": "Leads: marts",
    "shop": "Leads: retail shops",
    "general": "Leads: other",
}

# ``{{benefit}}``/``{{benefit_km}}`` become the line for the lead's own trade.
DEFAULT_SERIES: dict[str, Any] = {
    "enabled": False,
    "steps": [
        {
            "id": "lead-1",
            "day": 0,
            "subject": "សូមស្វាគមន៍មកកាន់ Chmaba · Welcome to Chmaba",
            "body": (
                "សួស្តី {{name}}!\n\nអរគុណដែលចាប់អារម្មណ៍ Chmaba។ {{benefit_km}}\n\n"
                "Hello {{name}},\n\nThank you for your interest in Chmaba. {{benefit}} You can start free, with no payment details."
            ),
        },
        {
            "id": "lead-2",
            "day": 3,
            "subject": "បញ្ចូលទំនិញ ១០ ដំបូងរបស់អ្នក · Add your first 10 products",
            "body": (
                "សួស្តី {{name}}!\n\nសូមចាប់ផ្តើមជាមួយទំនិញ ១០ ដែលលក់ដាច់ជាងគេ។ បញ្ចូលឈ្មោះ និងតម្លៃ រួចសាកល្បងលក់មួយ។\n\n"
                "Hello {{name}},\n\nStart with the 10 products you sell most. Add a name and a price for each, then try one sale. "
                "You can add the rest later."
            ),
        },
        {
            "id": "lead-3",
            "day": 7,
            "subject": "យើងអាចជួយរៀបចំជូន · We can set it up with you",
            "body": (
                "សួស្តី {{name}}!\n\nបើលោកអ្នករវល់ យើងអាចជួយរៀបចំហាងជាមួយលោកអ្នកក្នុងរយៈពេលប្រហែល ១៥ នាទីដោយឥតគិតថ្លៃ។ "
                "គ្រាន់តែឆ្លើយតបអ៊ីមែលនេះ។\n\nHello {{name}},\n\nIf you are busy, we can set up your shop with you in about 15 minutes, "
                "for free. Just reply to this email."
            ),
        },
    ],
}


def normalize_series(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    saved = {step.get("id"): step for step in raw.get("steps") or [] if isinstance(step, dict)}
    steps = []
    for default in DEFAULT_SERIES["steps"]:
        step = saved.get(default["id"]) or {}
        try:
            day = max(0, min(int(step.get("day", default["day"])), 60))
        except (TypeError, ValueError):
            day = default["day"]
        steps.append(
            {
                "id": default["id"],
                "day": day,
                "subject": " ".join(str(step.get("subject") or default["subject"]).split())[:200],
                "body": (str(step.get("body") or "").strip() or default["body"])[:4000],
            }
        )
    return {"enabled": bool(raw.get("enabled", False)), "steps": steps}


async def load_series(db: AsyncSession) -> dict[str, Any]:
    row = await db.get(PlatformSetting, SERIES_KEY)
    try:
        return normalize_series(json.loads(row.value) if row is not None and row.value else {})
    except ValueError:
        return normalize_series({})


async def save_series(db: AsyncSession, series: dict[str, Any]) -> dict[str, Any]:
    """The caller commits."""
    cleaned = normalize_series(series)
    row = await db.get(PlatformSetting, SERIES_KEY)
    if row is None:
        db.add(PlatformSetting(key=SERIES_KEY, value=json.dumps(cleaned)))
    else:
        row.value = json.dumps(cleaned)
    return cleaned


async def record_consent(db: AsyncSession, lead: SalesLead, *, email: str, source: str) -> bool:
    """The shop said yes to email. Create or link its Mailing contact.

    Returns False when the address is not valid. The caller commits.
    """
    cleaned = normalize_email(email)
    if cleaned is None:
        return False
    now = utcnow()
    label = CATEGORY_LABELS.get(lead.vertical, CATEGORY_LABELS["general"])
    category = await db.scalar(select(ContactCategory).where(ContactCategory.name == label))
    if category is None:
        category = ContactCategory(name=label, color="violet", description="Shops that agreed to get emails")
        db.add(category)
        await db.flush()
    contact = await db.scalar(select(Contact).where(Contact.email == cleaned))
    name = sales_leads.known_name(lead)
    if contact is None:
        contact = Contact(
            email=cleaned,
            user_id=await db.scalar(select(User.id).where(func.lower(User.email) == cleaned)),
            source="lead",
        )
        db.add(contact)
    contact.company = contact.company or name
    contact.phone = contact.phone or lead.phone
    contact.category_id = contact.category_id or category.id
    if contact.consent_at is None:
        contact.consent_at, contact.consent_source = now, source[:60]
    await db.flush()
    lead.email, lead.contact_id = cleaned, contact.id
    lead.email_consent_at, lead.email_consent_source = now, source[:40]
    # "Stop" in the bot also stops email; a new yes in the bot undoes only that.
    # An unsubscribe link, bounce or complaint is never undone here.
    row = await db.scalar(select(EmailSuppression).where(func.lower(EmailSuppression.email) == cleaned))
    if row is not None and row.reason == "lead_stop":
        await db.delete(row)
    sales_leads.score_lead(lead)
    return True


async def withdraw(db: AsyncSession, lead: SalesLead, *, reason: str) -> None:
    """The shop said stop: no more email either. The caller commits."""
    lead.email_consent_at = None
    if lead.email and await db.scalar(select(EmailSuppression.id).where(func.lower(EmailSuppression.email) == lead.email)) is None:
        db.add(EmailSuppression(email=lead.email, reason=reason))


async def opted_out(db: AsyncSession, lead: SalesLead) -> bool:
    """True when the shop used the unsubscribe link, so no channel may push."""
    return bool(lead.email and lead.email.lower() in await mailing.suppressed_emails(db, [lead.email]))


async def record_click(db: AsyncSession, email: str, when: datetime) -> None:
    """A click in the series moves the lead up and lets sales follow up now."""
    lead = await db.scalar(
        select(SalesLead).where(func.lower(SalesLead.email) == email.strip().lower(), SalesLead.email_consent_at.is_not(None)).limit(1)
    )
    if lead is None or lead.email_clicked_at is not None:
        return
    lead.email_clicked_at = when
    sales_leads.score_lead(lead)
    if lead.status in {"contacted", "replied"}:
        lead.next_follow_up_at = when


async def mark_signed_up(db: AsyncSession) -> int:
    """Leads whose address now belongs to an account are won."""
    leads = (
        await db.execute(
            select(SalesLead)
            .join(Contact, Contact.id == SalesLead.contact_id)
            .where(Contact.user_id.is_not(None), SalesLead.status.not_in(["won", "do_not_contact"]))
        )
    ).scalars().all()
    for lead in leads:
        lead.status, lead.next_follow_up_at = "won", None
    return len(leads)


def render_step(step: dict[str, Any], *, vertical: str, name: str | None) -> tuple[str, str]:
    """``(subject, html)`` for one lead. Everything typed or stored is escaped."""
    from app.services.agent_team import BENEFITS

    benefit, benefit_km = BENEFITS.get(vertical, BENEFITS["general"])

    def fill(text: str) -> str:
        for token, value in (("{{benefit_km}}", benefit_km), ("{{benefit}}", benefit)):
            text = text.replace(token, value)
        if name:
            return text.replace("{{name}}", name)
        return text.replace(" {{name}}", "").replace("{{name}}", "")

    subject = fill(step["subject"])
    paragraphs = [escape(part.strip()).replace("\n", "<br>") for part in fill(step["body"]).split("\n\n") if part.strip()]
    return subject, marketing_email(
        heading=escape(subject),
        preview=escape(subject),
        paragraphs=paragraphs,
        cta_label="Open Chmaba",
        cta_href=settings.frontend_url.rstrip("/"),
        why="You are receiving this because you agreed to get tips and offers from Chmaba.",
    )


async def run_lead_series(db: AsyncSession, *, now: datetime | None = None) -> dict[str, int]:
    """Queue each step that is due. Commits.

    The delivery ledger is unique per (contact, step), so a repeated run never
    sends a step twice. One email per lead per pass, at least a day apart.
    """
    now = now or utcnow()
    stats = {"queued": 0, "won": await mark_signed_up(db)}
    await db.commit()
    series = await load_series(db)
    window = (await mailing.load_drip_config(db))["send_window"]
    if not series["enabled"] or not mailing.within_send_window(window, now):
        return stats
    rows = (
        await db.execute(
            select(SalesLead, Contact)
            .join(Contact, Contact.id == SalesLead.contact_id)
            .where(
                SalesLead.email_consent_at.is_not(None),
                SalesLead.email_consent_at > now - timedelta(days=90),
                Contact.consent_at.is_not(None),
                Contact.user_id.is_(None),
                SalesLead.status.not_in(STOPPED_STATUSES),
                SalesLead.needs_person.is_(False),
                SalesLead.bot_state.is_distinct_from("person"),
            )
            .order_by(SalesLead.email_consent_at)
            .limit(500)
        )
    ).all()
    blocked = await mailing.suppressed_emails(db, [contact.email for _, contact in rows])
    sent: dict[Any, dict[str, datetime]] = {}
    for contact_id, step_id, sent_at in (
        await db.execute(
            select(MailingDripDelivery.contact_id, MailingDripDelivery.step_id, MailingDripDelivery.sent_at).where(
                MailingDripDelivery.contact_id.in_([contact.id for _, contact in rows]), MailingDripDelivery.step_id.like("lead-%")
            )
        )
    ).all():
        sent.setdefault(contact_id, {})[step_id] = sent_at
    for lead, contact in rows:
        if contact.email.lower() in blocked:
            continue
        done = sent.get(contact.id, {})
        if done and max(done.values()) > now - timedelta(hours=20):
            continue
        step = next((item for item in series["steps"] if item["id"] not in done), None)
        if step is None or now < lead.email_consent_at + timedelta(days=step["day"]):
            continue
        subject, html = render_step(step, vertical=lead.vertical, name=sales_leads.known_name(lead))
        html = html.replace("{{unsubscribe}}", mailing.unsubscribe_url(mailing.create_unsubscribe_token(contact.email)))
        db.add(MailingDripDelivery(contact_id=contact.id, step_id=step["id"], sent_at=now))
        db.add(EmailSend(recipient_email=contact.email, subject=subject[:300], body_html=html, status="queued", source=SOURCE))
        sent.setdefault(contact.id, {})[step["id"]] = now
        stats["queued"] += 1
    await db.commit()
    return stats
