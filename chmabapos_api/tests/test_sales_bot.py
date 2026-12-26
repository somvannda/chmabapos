"""Telegram sales bot and the lead-to-Mailing bridge.

Telegram and the AI provider are faked at the network edge; the rest is real.
"""
from __future__ import annotations

import asyncio
import itertools
import json
import uuid
from datetime import timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.main import app
from app.models import AgentAction, Contact, EmailSend, EmailSuppression, LeadMessage, SalesLead, ShopperAccount, User, utcnow
from app.services import agent_team, lead_mailing, mail_events, mailing, sales_bot, sales_leads, telegram_approvals
from app.services import ai as ai_service
from app.services import support as support_service
from tests.test_agent_team import BASE, add_lead, age_company, drafts, fake_ai, run
from tests.test_support_chat import cleanup, create_workspace, promote_to_admin

SECRET = "hook-secret"
HOOK = "/api/v1/webhooks/telegram/sales-bot"
TOKEN = "123456789:" + "A" * 35
_ids = itertools.count(uuid.uuid4().int % 10**9)


@pytest.fixture(autouse=True)
async def _clean():
    async def wipe():
        support_service._rate_windows.clear()
        async with SessionLocal() as db:
            for table in ("agent_actions", "agent_runs", "lead_messages", "sales_leads", "telegram_updates"):
                await db.execute(text(f"DELETE FROM {table}"))
            await db.execute(text("DELETE FROM platform_settings WHERE key LIKE 'sales_bot%' OR key IN ('agent_team_config', 'lead_email_series', 'google_places_api_key')"))
            await db.execute(text("DELETE FROM email_sends WHERE source = 'lead_series'"))
            await db.execute(text("DELETE FROM contacts WHERE source = 'lead'"))
            await db.execute(text("DELETE FROM email_suppressions WHERE email LIKE '%@leads.example.com'"))
            await db.execute(text("UPDATE users SET telegram_chat_id = NULL"))
            await db.commit()

    await wipe()
    yield
    await wipe()


class Telegram:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.fail: Exception | None = None
        self.webhook = ""

    async def __call__(self, token, method, payload=None):
        if self.fail and method == "sendMessage":
            raise self.fail
        self.calls.append((method, payload or {}))
        if method == "sendMessage" and str(payload["chat_id"]).startswith("-"):
            return {"message_id": 9000 + len(self.calls)}
        if method == "getChat":
            return {"type": "supergroup", "title": "Chmaba"}
        if method == "getWebhookInfo":
            return {"url": self.webhook}
        return {"username": "chmaba_test_bot"} if method == "getMe" else True

    def sent(self, chat: int | None = None) -> list[str]:
        return [p["text"] for m, p in self.calls if m == "sendMessage" and chat in (None, p["chat_id"])]


@pytest.fixture
async def telegram(monkeypatch):
    fake = Telegram()
    monkeypatch.setattr(sales_bot, "call", fake)
    async with SessionLocal() as db:
        await sales_bot._save(db, {sales_bot.TOKEN_KEY: TOKEN, sales_bot.SECRET_KEY: SECRET, sales_bot.USERNAME_KEY: "chmaba_test_bot", sales_bot.ENABLED_KEY: "1"})
        await db.commit()
    return fake


def bot_ai(monkeypatch, reply: str = "Yes, it tracks IMEI numbers.", needs_person: bool = False):
    calls = []

    async def complete_chat(db, **kwargs):
        calls.append(kwargs)
        return {"content": json.dumps({"reply": reply, "needs_person": needs_person}), "provider": "fake", "model": "fake", "usage": {}}

    monkeypatch.setattr(ai_service, "complete_chat", complete_chat)
    return calls


async def write(chat: int, body: str | None = None, **extra) -> None:
    message = {"chat": {"id": chat, "type": "private"}, "from": {"id": chat, "first_name": "Dara", "username": "dara_shop"}, **extra}
    if body is not None:
        message["text"] = body
    await sales_bot.handle_update({"update_id": next(_ids), "message": message})


async def lead_for(chat: int) -> SalesLead:
    async with SessionLocal() as db:
        return await db.scalar(select(SalesLead).where(SalesLead.telegram_chat_id == chat))


async def test_webhook_needs_the_secret_and_handles_each_update_once(telegram) -> None:
    update = {"update_id": next(_ids), "message": {"chat": {"id": 501, "type": "private"}, "from": {"id": 501, "first_name": "Dara"}, "text": "/start website"}}
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(HOOK, json=update)).status_code == 401
        assert (await client.post(HOOK, json=update, headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})).status_code == 401
        for _ in range(2):
            assert (await client.post(HOOK, json=update, headers={"X-Telegram-Bot-Api-Secret-Token": SECRET})).status_code == 200
    lead = await lead_for(501)
    assert (lead.status, lead.came_from, lead.bot_state) == ("replied", "website", "active")
    assert len(telegram.sent(501)) == 2, "one greeting and one question, not repeated"


async def test_bot_answers_in_their_language_and_ignores_groups(telegram, monkeypatch) -> None:
    calls = bot_ai(monkeypatch)
    await write(502, "/start")
    await write(502, "Can it track phones?")
    assert telegram.sent(502)[-1] == "Yes, it tracks IMEI numbers."
    assert "4.99" in calls[0]["system"], "real plan prices come from the database"
    await write(502, "តើតម្លៃប៉ុន្មាន?")
    assert (await lead_for(502)).bot_language == "km" and "Khmer" in calls[1]["system"]
    await sales_bot.handle_update({"update_id": next(_ids), "message": {"chat": {"id": -9, "type": "group"}, "from": {"id": 1}, "text": "hi"}})
    assert telegram.sent(-9) == []


@pytest.mark.parametrize("claim", ["It is only $1 a month!", "You will earn 50% more", "See https://evil.example"])
async def test_made_up_answers_go_to_a_person_instead(telegram, monkeypatch, claim) -> None:
    bot_ai(monkeypatch, claim)
    await write(503, "/start")
    await write(503, "Tell me more")
    assert not any(claim in body for body in telegram.sent(503))
    lead = await lead_for(503)
    assert lead.needs_person and lead.bot_state == "person"


async def test_person_takes_over_and_bot_stays_quiet(telegram, monkeypatch) -> None:
    alerts = []

    async def alert(body, **_):
        alerts.append(body)
        return True

    monkeypatch.setattr(sales_bot, "send_telegram_message", alert)
    calls = bot_ai(monkeypatch)
    await write(504, "/start")
    await write(504, sales_bot.BTN_PERSON)
    await write(504, "Hello? Anyone?")
    assert len(alerts) == 1 and calls == []
    lead = await lead_for(504)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        admin, headers, workspace = await create_workspace(client, "BotAdmin")
        try:
            assert (await client.get(f"{BASE}/bot/chats", headers=headers)).status_code == 403
            await promote_to_admin(admin)
            assert (await client.get(f"{BASE}/bot/chats", headers=headers)).json()[0]["needs_person"] is True
            reply = await client.post(f"{BASE}/leads/{lead.id}/messages", headers=headers, json={"body": "Hi, I am Sok"})
            assert reply.json()["needs_person"] is False and telegram.sent(504)[-1] == "Hi, I am Sok"
            authors = [row["author"] for row in (await client.get(f"{BASE}/leads/{lead.id}/messages", headers=headers)).json()]
            assert authors[-1] == "team" and "shop" in authors
            await client.post(f"{BASE}/leads/{lead.id}/bot", headers=headers, json={"state": "active"})
            await write(504, "Does it track IMEI?")
            assert len(calls) == 1
            assert TOKEN not in (await client.get(BASE, headers=headers)).text
        finally:
            await cleanup(admin, workspace["company"]["id"])


async def test_no_ai_key_hands_over(telegram, monkeypatch) -> None:
    async def missing(db, **_):
        raise ai_service.AINotConfiguredError("No AI")

    monkeypatch.setattr(ai_service, "complete_chat", missing)
    await write(505, "/start")
    await write(505, "Hello")
    assert (await lead_for(505)).needs_person


async def test_invite_link_and_shared_phone_join_the_existing_lead(telegram) -> None:
    known = await add_lead(name="Sok Phone Shop")
    await write(506, f"/start {sales_bot.lead_start(known.id)}")
    assert (await lead_for(506)).id == known.id

    listed = await add_lead(name="Dara Mart", vertical="mart", phone="099 888 777")
    await write(507, "/start facebook")
    await write(507, contact={"phone_number": "+85511222333", "user_id": 1})
    assert (await lead_for(507)).phone is None, "someone else's contact card is not theirs"
    await write(507, contact={"phone_number": "85599888777", "user_id": 507})
    lead = await lead_for(507)
    assert lead.id == listed.id and lead.name == "Dara Mart" and lead.status == "replied"
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count(SalesLead.id))) == 2
        assert await db.scalar(select(func.count(LeadMessage.id)).where(LeadMessage.lead_id == listed.id)) >= 4


async def agree(chat: int, email: str) -> SalesLead:
    await write(chat, "/start")
    await write(chat, sales_bot.BTN_EMAIL)
    await write(chat, email)
    return await lead_for(chat)


async def switch_series_on() -> None:
    async with SessionLocal() as db:
        await lead_mailing.save_series(db, {"enabled": True, "steps": []})
        config = await mailing.load_drip_config(db)
        config["send_window"] = {**config["send_window"], "enabled": False}
        await db.commit()


@pytest.fixture
def any_hour(monkeypatch):
    monkeypatch.setattr(mailing, "within_send_window", lambda window, now: True)


async def series(days: float = 0) -> dict:
    async with SessionLocal() as db:
        return await lead_mailing.run_lead_series(db, now=utcnow() + timedelta(days=days))


async def test_only_agreed_shops_get_the_series_once_each(telegram, any_hour) -> None:
    await add_lead(name="Never asked", email="never@leads.example.com")
    lead = await agree(508, "Dara@Leads.example.com")
    assert lead.email_consent_at and lead.contact_id
    assert (await series())["queued"] == 0, "off until an admin switches it on"
    await switch_series_on()
    assert (await series())["queued"] == 1
    assert (await series())["queued"] == 0
    assert [(await series(day))["queued"] for day in (1, 3, 3.1, 7, 30)] == [0, 1, 0, 1, 0]
    async with SessionLocal() as db:
        rows = (await db.execute(select(EmailSend).where(EmailSend.source == "lead_series"))).scalars().all()
    assert {row.recipient_email for row in rows} == {"dara@leads.example.com"} and len(rows) == 3
    assert all("{{" not in row.body_html and "agreed to get tips" in row.body_html and "unsubscribe" in row.body_html for row in rows)


async def test_bad_email_and_normal_talk_do_not_count_as_a_yes(telegram, monkeypatch) -> None:
    bot_ai(monkeypatch)
    assert (await agree(509, "not@an email")).email_consent_at is None
    await write(509, "Actually, does it work offline?")
    lead = await lead_for(509)
    assert not lead.bot_awaiting_email
    await write(509, "me@leads.example.com is my address, but do not email me")
    assert (await lead_for(509)).email_consent_at is None


async def test_stop_in_telegram_stops_both_channels(telegram, any_hour, monkeypatch) -> None:
    calls = bot_ai(monkeypatch)
    await switch_series_on()
    lead = await agree(510, "stop@leads.example.com")
    await write(510, "stop")
    count = len(telegram.sent(510))
    await write(510, "hello")
    assert len(telegram.sent(510)) == count and calls == [], "silent after stop"
    assert (await series())["queued"] == 0
    async with SessionLocal() as db:
        assert await db.scalar(select(EmailSuppression.reason).where(EmailSuppression.email == "stop@leads.example.com")) == "lead_stop"
        assert (await db.get(SalesLead, lead.id)).status == "do_not_contact"
    lead = await agree(510, "stop@leads.example.com")
    assert lead.email_consent_at, "a new clear yes works again"
    assert (await series())["queued"] == 1


async def test_email_unsubscribe_also_ends_telegram_follow_ups(telegram, monkeypatch) -> None:
    lead = await agree(511, "unsub@leads.example.com")
    async with SessionLocal() as db:
        await db.execute(text("UPDATE sales_leads SET next_follow_up_at = now() - interval '1 hour'"))
        await db.commit()
    fake_ai(monkeypatch, "Hello again from Chmaba.")
    await run("sales")
    [draft] = await drafts(lead_id=lead.id)
    assert draft.channel == "telegram_bot"
    async with SessionLocal() as db:
        await mailing.suppress(db, "unsub@leads.example.com")
        with pytest.raises(agent_team.ActionConflict, match="asked us to stop"):
            await agent_team.approve(db, draft.id, actor_id=None)
    assert "Hello again" not in " ".join(telegram.sent(511))
    async with SessionLocal() as db:
        await db.execute(text("DELETE FROM agent_actions"))
        await db.commit()
    await run("sales")
    assert await drafts(lead_id=lead.id) == []
    # The unsubscribe link is not undone from the bot.
    await agree(511, "unsub@leads.example.com")
    async with SessionLocal() as db:
        assert "unsub@leads.example.com" in await mailing.suppressed_emails(db, ["unsub@leads.example.com"])


async def test_approved_follow_up_goes_through_the_bot_unless_they_wrote_again(telegram, monkeypatch) -> None:
    fake_ai(monkeypatch, "Hello again from Chmaba.")
    await write(512, "/start")
    lead = await lead_for(512)

    async def draft_now() -> AgentAction:
        async with SessionLocal() as db:
            await db.execute(text("UPDATE sales_leads SET next_follow_up_at = now() - interval '1 hour'"))
            await db.commit()
        await run("sales")
        return (await drafts(lead_id=lead.id, status="pending"))[0]

    draft = await draft_now()
    bot_ai(monkeypatch)
    await write(512, "I have a question")
    async with SessionLocal() as db:
        with pytest.raises(agent_team.ActionConflict, match="wrote again"):
            await agent_team.approve(db, draft.id, actor_id=None)
    fake_ai(monkeypatch, "Hello again from Chmaba.")
    draft = await draft_now()
    async with SessionLocal() as db:
        assert (await agent_team.approve(db, draft.id, actor_id=None)).status == "sent"
        await db.commit()
    assert telegram.sent(512)[-1] == "Hello again from Chmaba."
    draft = await draft_now()
    telegram.fail = sales_bot.BotBlocked("blocked")
    async with SessionLocal() as db:
        with pytest.raises(agent_team.ActionConflict, match="blocked"):
            await agent_team.approve(db, draft.id, actor_id=None)
    assert (await lead_for(512)).bot_state == "stopped"


async def test_click_raises_the_lead_and_signup_ends_the_series(telegram, any_hour) -> None:
    await switch_series_on()
    lead = await agree(513, "click@leads.example.com")
    await series()
    async with SessionLocal() as db:
        await db.execute(text("UPDATE email_sends SET provider_message_id = 'msg-513' WHERE source = 'lead_series'"))
        await db.commit()
        await mail_events.apply_resend_event(db, "email.clicked", {"email_id": "msg-513", "to": ["click@leads.example.com"], "click": {"link": "https://chmaba.com"}})
    after = await lead_for(513)
    assert after.score == min(100, lead.score + 15) and after.next_follow_up_at <= utcnow()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        registered = await client.post("/api/v1/auth/register", json={"email": "click@leads.example.com", "full_name": "Click", "password": "strong-password"})
        assert registered.status_code == 201
    try:
        assert (await series(5)) == {"queued": 0, "won": 1}
        assert (await lead_for(513)).status == "won"
    finally:
        await cleanup("click@leads.example.com", None)


async def test_admin_consent_needs_an_email_and_a_new_address_needs_a_new_yes(telegram) -> None:
    lead = await add_lead(name="Visited shop")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        admin, headers, workspace = await create_workspace(client, "BotConsent")
        url = f"{BASE}/leads/{lead.id}"
        try:
            await promote_to_admin(admin)
            assert (await client.patch(url, headers=headers, json={"email_consent": True})).status_code == 422
            agreed = await client.patch(url, headers=headers, json={"email": "visit@leads.example.com", "email_consent": True})
            assert agreed.json()["email_consent_at"]
            changed = await client.patch(url, headers=headers, json={"email": "other@leads.example.com"})
            assert changed.json()["email_consent_at"] is None
            denied = await client.patch(f"{BASE}/bot", headers=headers, json={"token": TOKEN})
            assert denied.status_code == 403, "super admin only"
            assert (await client.get("/api/v1/public/sales-bot")).json() == {"username": "chmaba_test_bot"}
        finally:
            await cleanup(admin, workspace["company"]["id"])


async def test_merchant_connects_telegram_and_gets_support_copies(telegram, monkeypatch) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        email, headers, workspace = await create_workspace(client, "BotMerchant")
        company = workspace["company"]["id"]
        try:
            link = (await client.post("/api/v1/support/telegram-link", headers=headers)).json()
            start = link["url"].split("start=")[1]
            assert len(start) <= 64 and link["connected"] is False
            await write(514, f"/start {start[:-2]}xx")
            async with SessionLocal() as db:
                assert await db.scalar(select(User.id).where(User.telegram_chat_id == 514)) is None, "a changed link is refused"
                await db.execute(text("DELETE FROM lead_messages"))
                await db.execute(text("DELETE FROM sales_leads"))
                await db.commit()
            await write(514, f"/start {start}")
            assert (await client.post("/api/v1/support/telegram-link", headers=headers)).json()["connected"] is True

            fake_ai(monkeypatch, "Shall we add your first product?")
            await age_company(company)
            await run("activation")
            [draft] = await drafts(company_id=uuid.UUID(company))
            async with SessionLocal() as db:
                await agent_team.approve(db, draft.id, actor_id=draft.user_id)
                await db.commit()
            await asyncio.gather(*sales_bot._background)
            assert "Shall we add your first product?" in telegram.sent(514)[-1]
            await write(514, "/stop")
            assert (await client.post("/api/v1/support/telegram-link", headers=headers)).json()["connected"] is False
            assert await lead_for(514) is None, "a merchant is not a lead"
        finally:
            await cleanup(email, company)


async def test_activation_waits_after_an_onboarding_email(client=None, monkeypatch=None) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        email, _, workspace = await create_workspace(client, "BotDrip")
        company = workspace["company"]["id"]
        try:
            await age_company(company)
            async with SessionLocal() as db:
                user_id = await db.scalar(select(User.id).where(User.email == email))
                db.add(EmailSend(user_id=user_id, recipient_email=email, subject="s", body_html="b", source="drip"))
                await db.commit()
            await run("activation")
            assert await drafts(company_id=uuid.UUID(company)) == []
        finally:
            await cleanup(email, company)


async def test_connect_checks_the_token_and_registers_the_webhook(telegram, monkeypatch) -> None:
    async with SessionLocal() as db:
        with pytest.raises(sales_bot.BotError, match="does not look like"):
            await sales_bot.connect(db, "hello")
        monkeypatch.setattr(sales_bot.settings, "api_public_url", "http://127.0.0.1:8000")
        with pytest.raises(sales_bot.BotError, match="https"):
            await sales_bot.connect(db, TOKEN)
        monkeypatch.setattr(sales_bot.settings, "api_public_url", "https://chmaba.com")
        monkeypatch.setattr(sales_bot.settings, "telegram_bot_token", None)
        assert await sales_bot.connect(db, TOKEN) == "chmaba_test_bot"
    method, payload = telegram.calls[-1]
    assert method == "setWebhook" and payload["url"] == f"https://chmaba.com{HOOK}" and len(payload["secret_token"]) > 30


async def test_platform_bot_can_be_reused_but_never_taken_from_another_service(telegram, monkeypatch) -> None:
    other = "987654321:" + "B" * 35
    monkeypatch.setattr(sales_bot.settings, "api_public_url", "https://chmaba.com")
    monkeypatch.setattr(sales_bot.settings, "telegram_bot_token", TOKEN)
    async with SessionLocal() as db:
        telegram.webhook = "https://pay.example.com/hook/secret-path"
        with pytest.raises(sales_bot.BotError, match="pay.example.com") as refused:
            await sales_bot.connect(db)
        assert "secret-path" not in str(refused.value) and "setWebhook" not in [method for method, _ in telegram.calls]
        telegram.webhook = f"https://chmaba.com{HOOK}"
        await sales_bot.connect(db)
        stored = await db.scalar(text("SELECT value FROM platform_settings WHERE key = 'sales_bot_token'"))
        assert stored == "shared", "the token is not copied into the database"
        monkeypatch.setattr(sales_bot.settings, "telegram_bot_token", other)
        assert (await sales_bot.load_bot(db))[sales_bot.TOKEN_KEY] == other, "follows the server's setting"
        monkeypatch.setattr(sales_bot.settings, "telegram_bot_token", "")
        assert not sales_bot.is_on(await sales_bot.load_bot(db))
        with pytest.raises(sales_bot.BotError, match="not set"):
            await sales_bot.connect(db)


async def test_shopper_is_not_saved_as_a_lead(telegram) -> None:
    async with SessionLocal() as db:
        db.add(ShopperAccount(telegram_id="515", full_name="Shopper"))
        await db.commit()
    try:
        await write(515, "Where is my order?")
        assert await lead_for(515) is None and "contact the shop" in telegram.sent(515)[0]
        await write(515, "/start website")
        assert await lead_for(515) is not None, "an owner can still start"
    finally:
        async with SessionLocal() as db:
            await db.execute(text("DELETE FROM shopper_accounts WHERE telegram_id = '515'"))
            await db.commit()


GROUP = -100777


async def press(user: int, data: str, message_id: int, chat: int = GROUP) -> None:
    await sales_bot.handle_update(
        {"update_id": next(_ids), "callback_query": {"id": "q", "from": {"id": user}, "data": data, "message": {"message_id": message_id, "chat": {"id": chat}}}}
    )


async def test_approve_in_the_group_only_by_a_connected_admin(telegram, monkeypatch) -> None:
    monkeypatch.setattr(sales_bot.settings, "telegram_chat_id", str(GROUP))
    monkeypatch.setattr(telegram_approvals, "alerts_enabled", lambda: True)
    monkeypatch.setattr(telegram_approvals, "_paused_until", 0.0)
    fake_ai(monkeypatch, "Hello again from Chmaba.")

    def edits() -> list[dict]:
        return [payload for method, payload in telegram.calls if method == "editMessageText"]

    def answers() -> list[str]:
        return [payload["text"] for method, payload in telegram.calls if method == "answerCallbackQuery"]

    async def sync(enabled: bool = True) -> int:
        async with SessionLocal() as db:
            return await telegram_approvals.sync(db, enabled=enabled)

    await write(601, "/start")
    lead = await lead_for(601)
    async with SessionLocal() as db:
        await db.execute(text("UPDATE sales_leads SET next_follow_up_at = now() - interval '1 hour'"))
        await db.commit()
    await run("sales")
    assert await sync(enabled=False) == 0, "off means nothing is posted"
    assert await sync() == 1 and await sync() == 0, "posted once"
    [draft] = await drafts(lead_id=lead.id)
    posted = [p for m, p in telegram.calls if m == "sendMessage" and p["chat_id"] == str(GROUP)][0]
    assert "Hello again from Chmaba." in posted["text"]
    data = posted["reply_markup"]["inline_keyboard"][0][0]["callback_data"]
    assert len(data) <= 64

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        admin, headers, workspace = await create_workspace(client, "GroupAdmin")
        try:
            async def pending() -> bool:
                return (await drafts(id=draft.id))[0].status == "pending"

            await press(701, data, draft.telegram_message_id)
            assert await pending() and "Only a connected" in answers()[-1]
            link = (await client.post("/api/v1/support/telegram-link", headers=headers)).json()["url"]
            await write(701, f"/start {link.split('start=')[1]}")
            await press(701, data, draft.telegram_message_id)
            assert await pending(), "a connected merchant is still not an admin"
            await promote_to_admin(admin)
            await press(701, data, draft.telegram_message_id, chat=-5)
            assert await pending(), "a copy in another chat does nothing"

            await press(701, data, draft.telegram_message_id)
            assert (await drafts(id=draft.id))[0].status == "sent"
            assert telegram.sent(601)[-1] == "Hello again from Chmaba."
            assert "Sent by GroupAdmin Owner" in edits()[-1]["text"] and edits()[-1]["reply_markup"]["inline_keyboard"] == []
            count = len(telegram.sent(601))
            await press(701, data, draft.telegram_message_id)
            assert len(telegram.sent(601)) == count and "already sent" in answers()[-1]
            async with SessionLocal() as db:
                assert await db.scalar(text("SELECT details->>'via' FROM audit_logs WHERE action = 'admin.agent_action_approved' ORDER BY created_at DESC LIMIT 1")) == "telegram"

            # A lead sent by hand: approve, then "I sent it". A decision in the panel also reaches the group.
            by_hand = await add_lead(name="Hand Shop", phone="092 111 222")
            other = await add_lead(name="Panel Shop", phone="092 111 333")
            await run("sales")
            assert await sync() == 2
            [first], [second] = await drafts(lead_id=by_hand.id), await drafts(lead_id=other.id)
            await press(701, f"ap:{first.id.hex}", first.telegram_message_id)
            assert (await drafts(id=first.id))[0].status == "ready"
            assert "https://t.me/+85592111222" in str(edits()[-1]["reply_markup"])
            await press(701, f"st:{first.id.hex}", first.telegram_message_id)
            assert (await drafts(id=first.id))[0].status == "sent"
            await client.post(f"{BASE}/actions/{second.id}/dismiss", headers=headers)
            assert await sync() == 1 and "Dismissed by" in edits()[-1]["text"]
        finally:
            await cleanup(admin, workspace["company"]["id"])


async def test_group_outage_backs_off(telegram, monkeypatch) -> None:
    monkeypatch.setattr(sales_bot.settings, "telegram_chat_id", str(GROUP))
    monkeypatch.setattr(telegram_approvals, "alerts_enabled", lambda: True)
    monkeypatch.setattr(telegram_approvals, "_paused_until", 0.0)
    fake_ai(monkeypatch, "Hello from Chmaba.")
    await add_lead()
    await run("sales")
    telegram.fail = sales_bot.BotError("Telegram did not answer")
    async with SessionLocal() as db:
        assert await telegram_approvals.sync(db, enabled=True) == 0
        telegram.fail = None
        assert await telegram_approvals.sync(db, enabled=True) == 0, "waits instead of retrying every pass"
        telegram_approvals._paused_until = 0.0
        assert await telegram_approvals.sync(db, enabled=True) == 1
    telegram_approvals._paused_until = 0.0


def test_lead_template_and_names() -> None:
    lead = SalesLead(name="Telegram: Dara", vertical="coffee", source="telegram_bot")
    subject, html = lead_mailing.render_step({"subject": "Hi {{name}}", "body": "<b>{{name}}</b> {{benefit}}"}, vertical="coffee", name="A<script>")
    assert "<script>" not in html and "drink sizes" in html and lead.name
    assert Contact is not None and sales_leads.LEAD_STATUSES[0] == "new"
