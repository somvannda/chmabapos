"""High-value repair quotes reuse the approval policy via the repair_quote action."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _add_manager(client: AsyncClient, company_id: str, store_id: str) -> tuple[dict[str, str], str]:
    email = f"repair-quote-mgr-{uuid.uuid4().hex[:10]}@example.com"
    register = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Repair Manager", "password": "strong-password"})
    assert register.status_code == 201, register.text
    await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
    login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}", "X-Store-ID": store_id}
    async with SessionLocal() as db:
        user_id = (await db.execute(text("SELECT id FROM users WHERE email = :email"), {"email": email})).scalar_one()
        membership_id = uuid.uuid4()
        await db.execute(
            text("INSERT INTO memberships (id, company_id, user_id, role, status, created_at) VALUES (:id, :company_id, :user_id, 'manager', 'active', now())"),
            {"id": membership_id, "company_id": uuid.UUID(company_id), "user_id": user_id},
        )
        await db.execute(text("INSERT INTO membership_stores (membership_id, store_id) VALUES (:membership_id, :store_id)"), {"membership_id": membership_id, "store_id": uuid.UUID(store_id)})
        await db.commit()
    return headers, email


def _policy(mode: str, threshold: str | None, approvers: list[str] | None = None, *, maker_checker: bool = True) -> dict:
    return {
        "enabled": True,
        "maker_checker": maker_checker,
        "expiry_minutes": 60,
        "notify_in_app": True,
        "notify_telegram": False,
        "rules": {"repair_quote": {"mode": mode, "threshold": threshold, "approvers": approvers or ["owner", "manager"]}},
    }


async def _quoted_job(client: AsyncClient, headers: dict[str, str], amount: str = "120.00") -> dict:
    job = await client.post("/api/v1/repair-orders", headers=headers, json={"device_description": "MacBook Pro", "issue": "No power"})
    assert job.status_code == 201, job.text
    job_id = job.json()["id"]
    line = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": amount})
    assert line.status_code == 201, line.text
    quoted = await client.post(f"/api/v1/repair-orders/{job_id}/quote", headers=headers)
    assert quoted.status_code == 200, quoted.text
    return quoted.json()


@pytest.mark.asyncio
async def test_high_value_quote_waits_for_approval_and_approval_approves_the_job() -> None:
    company_id: str | None = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Quote Approval", "Main", plan="starter", email_prefix="repair-quote")
            company_id = ctx["company_id"]
            emails = [ctx["email"]]
            owner, store_id = ctx["store_headers"], ctx["store_id"]
            manager_headers, manager_email = await _add_manager(client, company_id, store_id)
            emails.append(manager_email)

            # The default policy now carries a repair_quote rule.
            default_policy = await client.get("/api/v1/approval-policy", headers=owner)
            assert default_policy.status_code == 200, default_policy.text
            assert default_policy.json()["policy"]["rules"]["repair_quote"]["mode"] == "review"

            saved_policy = await client.put("/api/v1/approval-policy", headers=owner, json=_policy("approval", "50"))
            assert saved_policy.status_code == 200, saved_policy.text
            assert saved_policy.json()["policy"]["rules"]["repair_quote"]["mode"] == "approval"

            job = await _quoted_job(client, manager_headers, "120.00")
            requested = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert requested.status_code == 202, requested.text
            body = requested.json()
            assert body["status"] == "pending_approval"
            approval = body["approval_request"]
            assert approval["action"] == "repair_quote"
            assert approval["reason"].startswith(job["job_number"])
            request_id = approval["id"]

            # The job stays quoted until the request is decided.
            still_quoted = (await client.get(f"/api/v1/repair-orders/{job['id']}", headers=manager_headers)).json()
            assert still_quoted["status"] == "quoted"
            assert still_quoted["approved_at"] is None

            # Clicking Approve again reuses the same open request.
            repeated = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert repeated.status_code == 202, repeated.text
            assert repeated.json()["approval_request"]["id"] == request_id
            pending = (await client.get("/api/v1/approvals", headers=owner)).json()
            assert len([row for row in pending if row["action"] == "repair_quote" and row["status"] == "pending"]) == 1

            # A manager cannot approve their own request while maker-checker is on.
            self_approve = await client.post(f"/api/v1/approvals/{request_id}/approve", headers=manager_headers, json={})
            assert self_approve.status_code == 403, self_approve.text

            approved = await client.post(f"/api/v1/approvals/{request_id}/approve", headers=owner, json={"reason": "ok"})
            assert approved.status_code == 200, approved.text
            approved_body = approved.json()
            assert approved_body["repair_order_id"] == job["id"]
            assert approved_body["status"] == "approved"

            final = (await client.get(f"/api/v1/repair-orders/{job['id']}", headers=owner)).json()
            assert final["status"] == "approved"
            assert final["approved_at"]
            assert final["events"][-1]["to_status"] == "approved"
            assert "Customer approved the quote" in final["events"][-1]["note"]
            # The event names the approver who signed off the request.
            assert "approved by Lifecycle Owner" in final["events"][-1]["note"]

            # Work can now start.
            started = await client.post(f"/api/v1/repair-orders/{job['id']}/start", headers=owner)
            assert started.status_code == 200, started.text
            assert started.json()["status"] == "in_progress"
    finally:
        await cleanup_company(company_id, emails if company_id else [])


@pytest.mark.asyncio
async def test_owner_self_approves_and_below_threshold_runs_directly() -> None:
    company_id: str | None = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Quote Owner", "Main", plan="starter", email_prefix="repair-owner")
            company_id = ctx["company_id"]
            emails = [ctx["email"]]
            owner, store_id = ctx["store_headers"], ctx["store_id"]
            manager_headers, manager_email = await _add_manager(client, company_id, store_id)
            emails.append(manager_email)
            saved = await client.put("/api/v1/approval-policy", headers=owner, json=_policy("approval", "50", ["owner", "manager"]))
            assert saved.status_code == 200, saved.text

            # An owner is an allowed approver and may sign off directly.
            owner_job = await _quoted_job(client, manager_headers, "120.00")
            direct = await client.post(f"/api/v1/repair-orders/{owner_job['id']}/approve", headers=owner)
            assert direct.status_code == 200, direct.text
            assert direct.json()["status"] == "approved"

            # Below the threshold nothing is queued.
            small = await _quoted_job(client, manager_headers, "40.00")
            small_approved = await client.post(f"/api/v1/repair-orders/{small['id']}/approve", headers=manager_headers)
            assert small_approved.status_code == 200, small_approved.text
            assert small_approved.json()["status"] == "approved"
            pending = (await client.get("/api/v1/approvals", headers=owner)).json()
            assert [row for row in pending if row["action"] == "repair_quote" and row["status"] == "pending"] == []
    finally:
        await cleanup_company(company_id, emails if company_id else [])


@pytest.mark.asyncio
async def test_review_mode_approves_and_flags_the_quote_to_managers() -> None:
    company_id: str | None = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Quote Review", "Main", plan="starter", email_prefix="repair-review")
            company_id = ctx["company_id"]
            emails = [ctx["email"]]
            owner, store_id = ctx["store_headers"], ctx["store_id"]
            manager_headers, manager_email = await _add_manager(client, company_id, store_id)
            emails.append(manager_email)
            saved = await client.put("/api/v1/approval-policy", headers=owner, json=_policy("review", "50", ["owner"]))
            assert saved.status_code == 200, saved.text

            job = await _quoted_job(client, manager_headers, "120.00")
            approved = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert approved.status_code == 200, approved.text
            assert approved.json()["status"] == "approved"

            notifications = (await client.get("/api/v1/notifications", headers=owner)).json()
            flagged = [row for row in notifications if row["type"] == "repair_quote_review"]
            assert flagged
            assert job["job_number"] in flagged[0]["title"]
    finally:
        await cleanup_company(company_id, emails if company_id else [])


@pytest.mark.asyncio
async def test_quote_changes_and_declines_expire_open_approval_requests() -> None:
    company_id: str | None = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Quote Expiry", "Main", plan="starter", email_prefix="repair-expire")
            company_id = ctx["company_id"]
            emails = [ctx["email"]]
            owner, store_id = ctx["store_headers"], ctx["store_id"]
            manager_headers, manager_email = await _add_manager(client, company_id, store_id)
            emails.append(manager_email)
            saved = await client.put("/api/v1/approval-policy", headers=owner, json=_policy("approval", "50", ["owner"]))
            assert saved.status_code == 200, saved.text

            job = await _quoted_job(client, manager_headers, "100.00")
            first = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert first.status_code == 202, first.text
            first_id = first.json()["approval_request"]["id"]

            # Rejection leaves the job quoted; a new request can be raised.
            rejected = await client.post(f"/api/v1/approvals/{first_id}/reject", headers=owner, json={"reason": "too high"})
            assert rejected.status_code == 200, rejected.text
            again = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert again.status_code == 202, again.text
            second_id = again.json()["approval_request"]["id"]
            assert second_id != first_id

            # Changing the quote expires the open request raised for the old total.
            added = await client.post(f"/api/v1/repair-orders/{job['id']}/lines", headers=manager_headers, json={"kind": "labour", "description": "Cleaning", "quantity": 1, "unit_price": "20.00"})
            assert added.status_code == 201, added.text
            assert added.json()["quote_total"] == "120.00"
            stale = await client.post(f"/api/v1/approvals/{second_id}/approve", headers=owner, json={})
            assert stale.status_code == 409, stale.text
            expired = (await client.get("/api/v1/approvals?status=expired", headers=owner)).json()
            stale_row = next(row for row in expired if row["id"] == second_id)
            assert stale_row["decision_reason"] == "Quote total changed"

            # The new total raises a fresh request at 120.00 and approves cleanly.
            third = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=manager_headers)
            assert third.status_code == 202, third.text
            third_request = third.json()["approval_request"]
            assert third_request["id"] != second_id
            assert third_request["amount"] == "120.00"
            approved = await client.post(f"/api/v1/approvals/{third_request['id']}/approve", headers=owner, json={})
            assert approved.status_code == 200, approved.text
            final = (await client.get(f"/api/v1/repair-orders/{job['id']}", headers=owner)).json()
            assert final["status"] == "approved"

            # Declining a quoted job expires its open request too.
            other = await _quoted_job(client, manager_headers, "100.00")
            pending = await client.post(f"/api/v1/repair-orders/{other['id']}/approve", headers=manager_headers)
            assert pending.status_code == 202, pending.text
            pending_id = pending.json()["approval_request"]["id"]
            declined = await client.post(f"/api/v1/repair-orders/{other['id']}/decline", headers=manager_headers)
            assert declined.status_code == 200, declined.text
            assert declined.json()["status"] == "declined"
            after_decline = await client.post(f"/api/v1/approvals/{pending_id}/approve", headers=owner, json={})
            assert after_decline.status_code == 409, after_decline.text
    finally:
        await cleanup_company(company_id, emails if company_id else [])
