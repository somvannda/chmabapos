"""AI agent team: drafts only, approval sends, and stale drafts never go out.

The AI provider and the map search are always faked. Everything else runs
against the real app and database.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text

from app.db import SessionLocal
from app.main import app
from app.models import AgentAction, AgentRun, Company, EmailSend, SalesLead, SupportChatMessage, utcnow
from app.services import agent_team, sales_leads
from app.services import ai as ai_service
from tests.test_support_chat import cleanup, create_workspace, promote_to_admin

BASE = "/api/v1/admin/agents"


@pytest.fixture(autouse=True)
async def _clean_agent_tables():
    async def wipe():
        async with SessionLocal() as db:
            await db.execute(text("DELETE FROM agent_actions"))
            await db.execute(text("DELETE FROM agent_runs"))
            await db.execute(text("DELETE FROM sales_leads"))
            await db.execute(text("DELETE FROM platform_settings WHERE key IN ('agent_team_config', 'google_places_api_key')"))
            await db.commit()

    await wipe()
    yield
    await wipe()


@pytest.fixture
def client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


def fake_ai(monkeypatch, body: str, title: str = "A quick hand"):
    calls = []

    async def complete_chat(db, **kwargs):
        calls.append(kwargs)
        return {"content": json.dumps({"title": title, "body": body}), "provider": "fake", "model": "fake", "usage": {}}

    monkeypatch.setattr(ai_service, "complete_chat", complete_chat)
    return calls


async def age_company(company_id: str, days: int = 3) -> None:
    async with SessionLocal() as db:
        company = await db.get(Company, uuid.UUID(company_id))
        company.created_at = utcnow() - timedelta(days=days)
        await db.commit()


async def drafts(**where) -> list[AgentAction]:
    async with SessionLocal() as db:
        query = select(AgentAction)
        for key, value in where.items():
            query = query.where(getattr(AgentAction, key) == value)
        return list((await db.execute(query)).scalars().all())


async def agent_messages(company_id: str) -> int:
    async with SessionLocal() as db:
        return await db.scalar(
            text(
                "SELECT count(*) FROM support_chat_messages m JOIN support_chat_conversations c ON c.id = m.conversation_id "
                "WHERE c.company_id = :company AND m.author_type = 'agent'"
            ),
            {"company": company_id},
        )


async def run(agent: str) -> AgentRun:
    async with SessionLocal() as db:
        row = await agent_team.start_run(db, agent, "manual")
    await agent_team.execute_run(row.id, agent)
    async with SessionLocal() as db:
        return await db.get(AgentRun, row.id)


async def add_lead(**values) -> SalesLead:
    async with SessionLocal() as db:
        lead = await sales_leads.create_lead(db, {"name": "Sok Phone Shop", "vertical": "electronics", "phone": "012 345 678", **values})
        await db.commit()
        return lead


@pytest.mark.asyncio
async def test_team_is_admin_only_and_off_by_default(client) -> None:
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentGate")
        try:
            for method, path in [("GET", ""), ("GET", "/actions"), ("GET", "/leads"), ("POST", "/sales/run"), ("PATCH", "/config")]:
                response = await client.request(method, f"{BASE}{path}", headers=headers, json={} if method == "PATCH" else None)
                assert response.status_code == 403, path
            await promote_to_admin(email)
            team = (await client.get(BASE, headers=headers)).json()
            assert not any(agent["enabled"] for agent in team["config"]["agents"].values())
            noon = datetime(2026, 12, 25, 5, tzinfo=timezone.utc)
            assert await agent_team.run_due_agents(noon) == []
        finally:
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_activation_drafts_then_sends_only_after_approval(client, monkeypatch) -> None:
    fake_ai(monkeypatch, "Hello! Shall we add your first product together?")
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentStall")
        admin, admin_headers, admin_workspace = await create_workspace(client, "AgentBoss")
        company = workspace["company"]["id"]
        try:
            await promote_to_admin(admin)
            await age_company(company)
            assert (await run("activation")).status == "ok"
            [draft] = await drafts(company_id=uuid.UUID(company))
            assert draft.status == "pending" and draft.guard["stage"] == "catalogue"
            assert await agent_messages(company) == 0, "drafting must not send"

            await run("activation")
            assert len(await drafts(company_id=uuid.UUID(company))) == 1, "a second run must not repeat it"

            url = f"{BASE}/actions/{draft.id}/approve"
            # A double click: exactly one of the two may send.
            first, second = await asyncio.gather(
                client.post(url, headers=admin_headers, json={"body": "Edited by a person"}),
                client.post(url, headers=admin_headers, json={"body": "Edited by a person"}),
            )
            assert sorted([first.status_code, second.status_code]) == [200, 409]
            assert await agent_messages(company) == 1
            async with SessionLocal() as db:
                assert await db.scalar(select(SupportChatMessage.body).where(SupportChatMessage.body == "Edited by a person"))
                assert await db.scalar(select(func.count(EmailSend.id)).where(EmailSend.recipient_email == email, EmailSend.source == "support_chat_reply")) == 1
        finally:
            await cleanup(email, company)
            await cleanup(admin, admin_workspace["company"]["id"])


@pytest.mark.asyncio
async def test_activation_draft_expires_when_the_merchant_moved_on(client, monkeypatch) -> None:
    fake_ai(monkeypatch, "Hello! Shall we add your first product together?")
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentMoved")
        admin, admin_headers, admin_workspace = await create_workspace(client, "AgentBossTwo")
        company = workspace["company"]["id"]
        try:
            await promote_to_admin(admin)
            await age_company(company)
            await run("activation")
            [draft] = await drafts(company_id=uuid.UUID(company))
            store_id = workspace["store"]["id"]
            created = await client.post(
                "/api/v1/products",
                headers={**headers, "X-Store-ID": store_id},
                json={"name": "Latte", "sku": f"L-{uuid.uuid4().hex[:6]}", "price": "2.50"},
            )
            assert created.status_code == 201, created.text
            response = await client.post(f"{BASE}/actions/{draft.id}/approve", headers=admin_headers, json={})
            assert response.status_code == 409 and "moved on" in response.json()["detail"]
            assert await agent_messages(company) == 0
            assert (await drafts(id=draft.id))[0].status == "expired"
        finally:
            await cleanup(email, company)
            await cleanup(admin, admin_workspace["company"]["id"])


@pytest.mark.asyncio
async def test_activation_skips_unsubscribed_owner_and_uses_template_without_ai(client, monkeypatch) -> None:
    async def not_configured(db, **kwargs):
        raise ai_service.AINotConfiguredError("No AI")

    monkeypatch.setattr(ai_service, "complete_chat", not_configured)
    async with client:
        email, _, workspace = await create_workspace(client, "AgentTemplate")
        quiet, _, quiet_workspace = await create_workspace(client, "AgentQuiet")
        try:
            await age_company(workspace["company"]["id"])
            await age_company(quiet_workspace["company"]["id"])
            async with SessionLocal() as db:
                await db.execute(text("INSERT INTO email_suppressions (id, email, reason, created_at) VALUES (gen_random_uuid(), :email, 'unsubscribed', now())"), {"email": quiet})
                await db.commit()
            await run("activation")
            [draft] = await drafts(company_id=uuid.UUID(workspace["company"]["id"]))
            assert draft.source == "template" and "សួស្តី" in draft.body and "Hi " in draft.body
            assert "\n\n\n" not in draft.body
            assert await drafts(company_id=uuid.UUID(quiet_workspace["company"]["id"])) == []
        finally:
            async with SessionLocal() as db:
                await db.execute(text("DELETE FROM email_suppressions WHERE email = :email"), {"email": quiet})
                await db.commit()
            await cleanup(email, workspace["company"]["id"])
            await cleanup(quiet, quiet_workspace["company"]["id"])


@pytest.mark.asyncio
async def test_support_reply_is_drafted_and_refused_when_the_chat_moved(client, monkeypatch) -> None:
    async def complete_chat(db, **kwargs):
        return {"content": "Open Orders, choose the order, then Refund.", "provider": "fake", "model": "fake", "usage": {}}

    monkeypatch.setattr(ai_service, "complete_chat", complete_chat)
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentChat")
        admin, admin_headers, admin_workspace = await create_workspace(client, "AgentBossChat")
        company = workspace["company"]["id"]
        try:
            await promote_to_admin(admin)
            started = await client.post("/api/v1/support/chat/conversations", headers=headers, json={"body": "How do I refund an order?"})
            assert started.status_code == 201, started.text
            chat = started.json()["id"]
            handoff = await client.post(f"/api/v1/support/chat/conversations/{chat}/handoff", headers=headers, json={})
            assert handoff.status_code in {200, 201}, handoff.text

            await run("support")
            [old] = await drafts(conversation_id=uuid.UUID(chat), status="pending")
            assert await agent_messages(company) == 0
            await run("support")
            assert len(await drafts(conversation_id=uuid.UUID(chat))) == 1

            await client.post(f"/api/v1/support/chat/conversations/{chat}/messages", headers=headers, json={"body": "It was paid by KHQR"})
            stale = await client.post(f"{BASE}/actions/{old.id}/approve", headers=admin_headers, json={})
            assert stale.status_code == 409 and await agent_messages(company) == 0

            await run("support")
            [fresh] = await drafts(conversation_id=uuid.UUID(chat), status="pending")
            sent = await client.post(f"{BASE}/actions/{fresh.id}/approve", headers=admin_headers, json={})
            assert sent.status_code == 200 and sent.json()["status"] == "sent"
            assert await agent_messages(company) == 1
        finally:
            await cleanup(email, company)
            await cleanup(admin, admin_workspace["company"]["id"])


@pytest.mark.asyncio
async def test_lead_message_is_sent_by_hand_then_followed_up_then_stops(client, monkeypatch) -> None:
    fake_ai(monkeypatch, "Hello from Chmaba. Would you like to try it? https://chmaba.com")
    lead = await add_lead()
    async with client:
        admin, headers, workspace = await create_workspace(client, "AgentSales")
        try:
            await promote_to_admin(admin)
            for expected in range(1, agent_team.MAX_LEAD_MESSAGES + 1):
                await run("sales")
                [draft] = await drafts(lead_id=lead.id, status="pending")
                early = await client.post(f"{BASE}/actions/{draft.id}/sent", headers=headers)
                assert early.status_code == 409, "cannot be marked sent before approval"
                approved = await client.post(f"{BASE}/actions/{draft.id}/approve", headers=headers, json={})
                assert approved.json()["status"] == "ready"
                async with SessionLocal() as db:
                    assert (await db.get(SalesLead, lead.id)).contact_count == expected - 1
                assert (await client.post(f"{BASE}/actions/{draft.id}/sent", headers=headers)).status_code == 200
                await run("sales")
                assert await drafts(lead_id=lead.id, status="pending") == [], "no follow-up before it is due"
                async with SessionLocal() as db:
                    row = await db.get(SalesLead, lead.id)
                    assert row.status == "contacted" and row.contact_count == expected
                    if row.next_follow_up_at:
                        row.next_follow_up_at = utcnow() - timedelta(minutes=1)
                    await db.commit()
            await run("sales")
            assert await drafts(lead_id=lead.id, status="pending") == [], "stop after the last follow-up"
        finally:
            await cleanup(admin, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_do_not_contact_closes_drafts_and_blocks_new_ones(client, monkeypatch) -> None:
    fake_ai(monkeypatch, "Hello from Chmaba.")
    lead = await add_lead()
    await run("sales")
    [draft] = await drafts(lead_id=lead.id)
    async with client:
        admin, headers, workspace = await create_workspace(client, "AgentStop")
        try:
            await promote_to_admin(admin)
            assert (await client.patch(f"{BASE}/leads/{lead.id}", headers=headers, json={"status": "do_not_contact"})).status_code == 200
            assert (await client.post(f"{BASE}/actions/{draft.id}/approve", headers=headers, json={})).status_code == 409
            await run("sales")
            assert await drafts(lead_id=lead.id, status="pending") == []
        finally:
            await cleanup(admin, workspace["company"]["id"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claim",
    ["Only $1.99 a month!", "Sales grow 40% with us", "Join at https://chmaba.com.evil.example", "តម្លៃ 3 ដុល្លារ"],
)
async def test_sales_draft_with_a_made_up_claim_is_replaced(monkeypatch, claim) -> None:
    fake_ai(monkeypatch, claim)
    lead = await add_lead()
    await run("sales")
    [draft] = await drafts(lead_id=lead.id)
    assert draft.source == "template" and claim not in draft.body and "replaced" in draft.reason


def test_real_plan_price_and_own_link_are_allowed() -> None:
    assert agent_team.broken_claim("Starter is $4.99 a month. https://chmaba.com", prices={"4.99"}, links=True) is None


@pytest.mark.asyncio
async def test_daily_limit_and_unread_pile_pause_the_agent(monkeypatch) -> None:
    calls = fake_ai(monkeypatch, "Hello from Chmaba.")
    for index in range(4):
        await add_lead(name=f"Shop {index}", phone=f"01234567{index}")
    async with SessionLocal() as db:
        await agent_team.save_config(db, {"agents": {"sales": {"limit": 2}}})
        await db.commit()
    await run("sales")
    assert len(await drafts(agent="sales")) == 2 and len(calls) == 2
    assert "Paused" in (await run("sales")).summary
    assert len(calls) == 2, "a paused agent must not spend AI calls"


class FakeGoogle:
    """Stands in for places.googleapis.com and records what was asked."""

    def __init__(self, monkeypatch, per_search: int = 8) -> None:
        self.calls: list[tuple] = []

        async def google(method, path, key, fields, body=None):
            self.calls.append((method, path, fields, dict(body or {})))
            if method == "GET":
                return {
                    "displayName": {"text": "Secret Listing Name"}, "formattedAddress": "Street 1",
                    "internationalPhoneNumber": "+855 12 999 111", "websiteUri": "https://www.facebook.com/dara",
                    "googleMapsUri": "https://maps.google.com/?cid=1", "businessStatus": "OPERATIONAL",
                }
            query = body["textQuery"]
            if body.get("pageToken"):
                return {"places": [{"id": f"{query}-page2"}]}
            return {"places": [{"id": f"{query}-{index}"} for index in range(per_search)], "nextPageToken": "more"}

        monkeypatch.setattr(sales_leads, "_google", google)


async def set_google_key() -> None:
    async with SessionLocal() as db:
        await sales_leads.save_google_key(db, "test-key")
        await db.commit()


@pytest.mark.asyncio
async def test_lead_finder_keeps_only_place_ids_and_adds_each_once(monkeypatch) -> None:
    google = FakeGoogle(monkeypatch)
    missing = await run("leads")
    assert missing.status == "failed" and "Google Maps key" in missing.summary
    await set_google_key()
    assert (await run("leads")).stats["added"] == 40
    assert all(fields == "places.id,nextPageToken" for _, _, fields, _ in google.calls), "asking for more costs money and cannot be stored"
    async with SessionLocal() as db:
        rows = (await db.execute(select(SalesLead))).scalars().all()
        assert {row.vertical for row in rows} == {"electronics", "coffee", "restaurant", "mart", "shop"}
        assert all(row.phone is None and row.address is None and sales_leads.known_name(row) is None for row in rows)
        assert len({row.source_ref for row in rows}) == 40
    assert "limit" in (await run("leads")).summary, "one day's limit holds however often it runs"
    async with SessionLocal() as db:
        await db.execute(text("UPDATE sales_leads SET created_at = now() - interval '2 days'"))
        await db.commit()
    await run("leads")
    async with SessionLocal() as db:
        refs = list((await db.execute(select(SalesLead.source_ref))).scalars())
    assert len(refs) == len(set(refs)) == 80


@pytest.mark.asyncio
async def test_google_details_are_shown_live_and_never_saved_or_sent_to_ai(client, monkeypatch) -> None:
    FakeGoogle(monkeypatch)
    calls = fake_ai(monkeypatch, "Hello from Chmaba.")
    await set_google_key()
    async with SessionLocal() as db:
        await agent_team.save_config(db, {"agents": {"leads": {"limit": 1}}})
        await db.commit()
    await run("leads")
    async with client:
        admin, headers, workspace = await create_workspace(client, "AgentGoogle")
        try:
            await promote_to_admin(admin)
            assert (await client.put(f"{BASE}/google-key", headers=headers, json={"key": "x"})).status_code == 403, "super admin only"
            [lead] = (await client.get(f"{BASE}/leads", headers=headers)).json()["items"]
            assert lead["on_google"] is True
            details = await client.get(f"{BASE}/leads/{lead['id']}/google", headers=headers)
            assert details.json()["name"] == "Secret Listing Name" and details.json()["phone"] == "+85512999111"
            assert details.headers["cache-control"] == "no-store"
            await run("sales")
            assert "Secret Listing" not in json.dumps(calls)
            async with SessionLocal() as db:
                stored = await db.scalar(text("SELECT string_agg(l::text, ' ') FROM sales_leads l"))
                stored += await db.scalar(text("SELECT string_agg(a::text, ' ') FROM agent_actions a"))
            assert "Secret Listing" not in stored and "999111" not in stored
            assert "test-key" not in (await client.get(BASE, headers=headers)).text
        finally:
            await cleanup(admin, workspace["company"]["id"])


async def open_waiting_chat(client, headers, question: str) -> str:
    chat = (await client.post("/api/v1/support/chat/conversations", headers=headers, json={"body": "Hello"})).json()["id"]
    await client.post(f"/api/v1/support/chat/conversations/{chat}/handoff", headers=headers, json={})
    await say(client, headers, chat, question)
    return chat


async def say(client, headers, chat: str, message: str) -> None:
    sent = await client.post(f"/api/v1/support/chat/conversations/{chat}/messages", headers=headers, json={"body": message})
    assert sent.status_code == 201, sent.text


async def set_support(**values) -> None:
    async with SessionLocal() as db:
        await agent_team.save_config(db, {"auto_reply": values.pop("auto_reply", False), "agents": {"support": {"enabled": True, **values}}})
        await db.commit()


def fake_answer(monkeypatch, *, matched: bool = True, body: str = "Open Orders, choose the order, then Refund.") -> list:
    calls = []

    async def suggest_reply(db, conversation):
        calls.append(conversation.id)
        return {"body": body, "matched": matched, "guide_ids": ["refund"], "provider": "fake", "model": "fake"}

    monkeypatch.setattr(agent_team.support_chat_service, "suggest_reply", suggest_reply)
    return calls


async def assistant_messages(chat: str) -> int:
    async with SessionLocal() as db:
        return await db.scalar(
            select(func.count(SupportChatMessage.id)).where(SupportChatMessage.conversation_id == uuid.UUID(chat), SupportChatMessage.author_type == "assistant")
        )


@pytest.mark.asyncio
async def test_always_on_support_answers_at_night_then_hands_over(client, monkeypatch) -> None:
    calls = fake_answer(monkeypatch)
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentNight")
        try:
            await set_support(always=True, auto_reply=True)
            assert "support" not in await agent_team.run_due_agents(), "idle when nobody is waiting"
            chat = await open_waiting_chat(client, headers, "How do I refund an order?")
            for count in range(1, agent_team.MAX_AUTO_REPLIES_IN_A_ROW + 1):
                assert "support" in await agent_team.run_due_agents()
                assert await assistant_messages(chat) == count
                assert "support" not in await agent_team.run_due_agents(), "one answer per message"
                await say(client, headers, chat, f"And how about step {count}?")
            assert len(calls) == agent_team.MAX_AUTO_REPLIES_IN_A_ROW
            await agent_team.run_due_agents()
            assert await assistant_messages(chat) == agent_team.MAX_AUTO_REPLIES_IN_A_ROW
            [draft] = await drafts(conversation_id=uuid.UUID(chat), status="pending")
            assert draft.reason.startswith("Needs you")
            assert await agent_messages(workspace["company"]["id"]) == 0, "never poses as a teammate"
        finally:
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("question", "matched", "body"),
    [
        ("I was charged twice for my plan", True, "Open Billing."),
        ("ខ្ញុំភ្លេចពាក្យសម្ងាត់", True, "Open Settings."),
        ("Can it fly a drone?", False, "Something"),
        ("How do I refund?", True, "I am not sure, please contact support."),
    ],
)
async def test_risky_or_unclear_questions_wait_for_a_person(client, monkeypatch, question, matched, body) -> None:
    fake_answer(monkeypatch, matched=matched, body=body)
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentRisk")
        try:
            await set_support(always=True, auto_reply=True)
            chat = await open_waiting_chat(client, headers, question)
            await agent_team.run_due_agents()
            assert await assistant_messages(chat) == 0
            assert len(await drafts(conversation_id=uuid.UUID(chat), status="pending")) == 1
        finally:
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_auto_answer_is_dropped_when_the_merchant_writes_again_meanwhile(client, monkeypatch) -> None:
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentRace")
        try:
            chat = await open_waiting_chat(client, headers, "How do I refund?")

            async def slow_reply(db, conversation):
                await say(client, headers, chat, "Wait, I mean an exchange")
                return {"body": "Open Orders.", "matched": True, "guide_ids": []}

            monkeypatch.setattr(agent_team.support_chat_service, "suggest_reply", slow_reply)
            await set_support(auto_reply=True)
            await run("support")
            assert await assistant_messages(chat) == 0
        finally:
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_online_teammate_gets_the_first_chance(client, monkeypatch) -> None:
    fake_answer(monkeypatch)
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentOnline")
        try:
            await set_support(always=True, auto_reply=True)
            chat = await open_waiting_chat(client, headers, "How do I refund?")
            agent_team.support_chat_service.mark_admin_present(uuid.uuid4())
            assert "support" not in await agent_team.run_due_agents()
            agent_team.support_chat_service.reset_presence()
            assert "support" in await agent_team.run_due_agents()
            assert await assistant_messages(chat) == 1
        finally:
            agent_team.support_chat_service.reset_presence()
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_broken_ai_does_not_loop(client, monkeypatch) -> None:
    calls = []

    async def broken(db, conversation):
        calls.append(1)
        raise ai_service.AIError("down")

    monkeypatch.setattr(agent_team.support_chat_service, "suggest_reply", broken)
    async with client:
        email, headers, workspace = await create_workspace(client, "AgentDown")
        try:
            await set_support(always=True, auto_reply=True)
            await open_waiting_chat(client, headers, "How do I refund?")
            for _ in range(5):
                await agent_team.run_due_agents()
            assert len(calls) == 1
        finally:
            await cleanup(email, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_failed_search_is_reported_not_hidden(monkeypatch) -> None:
    async def google(*args, **kwargs):
        raise sales_leads.LeadSearchError("The map search failed")

    monkeypatch.setattr(sales_leads, "_google", google)
    await set_google_key()
    result = await run("leads")
    assert result.status == "failed" and "map search failed" in result.summary


@pytest.mark.asyncio
async def test_import_reports_bad_rows_and_duplicates(client) -> None:
    async with client:
        admin, headers, workspace = await create_workspace(client, "AgentImport")
        try:
            await promote_to_admin(admin)
            rows = "name\ttype\tphone\ttelegram\nលក្ខណា កាហ្វេ\tcoffee\t096 111 2222\t@lakcafe\nSame\tcoffee\t0961112222\t\nBroken\tmart\t12\t\n"
            result = (await client.post(f"{BASE}/leads/import", headers=headers, json={"text": rows})).json()
            assert (result["created"], result["skipped"], len(result["errors"])) == (1, 2, 2)
            page = (await client.get(f"{BASE}/leads", headers=headers)).json()
            assert page["items"][0]["name"] == "លក្ខណា កាហ្វេ" and page["items"][0]["telegram"] == "lakcafe"
            assert (await client.post(f"{BASE}/leads/import", headers=headers, json={"text": "phone\n012"})).status_code == 422
        finally:
            await cleanup(admin, workspace["company"]["id"])


@pytest.mark.asyncio
async def test_config_run_and_brief_through_the_api(client) -> None:
    async with client:
        admin, headers, workspace = await create_workspace(client, "AgentConfig")
        try:
            await promote_to_admin(admin)
            config = await client.patch(f"{BASE}/config", headers=headers, json={"agents": {"manager": {"enabled": True, "always": True}}, "language": "km", "areas": ["siem_reap", "nowhere"]})
            assert config.status_code == 200, config.text
            assert config.json()["agents"]["manager"] == {"enabled": True, "limit": 1, "always": False}
            assert config.json()["areas"] == ["siem_reap"] and config.json()["agents"]["sales"]["enabled"] is False
            assert (await client.post(f"{BASE}/manager/run", headers=headers)).status_code == 202
            team = (await client.get(BASE, headers=headers)).json()
            assert team["last_runs"]["manager"]["status"] == "ok"
            assert "daily brief" in team["last_runs"]["manager"]["summary"]
        finally:
            await cleanup(admin, workspace["company"]["id"])


def test_schedule() -> None:
    morning = datetime(2026, 12, 25, 1, 30, tzinfo=timezone.utc)  # 08:30 in Phnom Penh
    night = datetime(2026, 12, 24, 20, tzinfo=timezone.utc)  # 03:00
    assert agent_team.is_due("sales", None, night, always=True)
    assert not agent_team.is_due("sales", night - timedelta(minutes=30), night, always=True)
    assert agent_team.is_due("support", None, night) and not agent_team.is_due("manager", None, night)
    assert agent_team.is_due("manager", morning - timedelta(days=1), morning)
    assert not agent_team.is_due("manager", morning - timedelta(minutes=20), morning)
    assert not agent_team.is_due("leads", morning - timedelta(days=6), morning)
    assert agent_team.is_due("leads", morning - timedelta(days=7), morning)
