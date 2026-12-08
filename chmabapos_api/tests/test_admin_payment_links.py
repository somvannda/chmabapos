"""Admin -> Payment links: a riel-only merchant is visible and can be re-verified.

The health check reports a merchant link by currency ("Seangmeng (KHR)") and tells
the operator to fix it in Admin -> Payment links. That page used to list only
merchants with a legacy USD link, so the exact merchant in the alert was not
there, and the only action it offered ("Approve") relabelled the row without
asking ChmabaPay anything. These cover both halves of that gap.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text, update

from app.api import admin as admin_api
from app.db import SessionLocal
from app.main import app
from app.models import AuditLog, Company
from tests.test_admin_attention import cleanup, create_free_workspace, login_headers, promote_to_admin

LINK = "https://link.payway.com.kh/ABAPAYpe518710Y"


async def _make_platform_admin(client: AsyncClient, email: str) -> dict:
    register = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Platform Admin", "password": "strong-password"},
    )
    assert register.status_code == 201, register.text
    await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
    await promote_to_admin(email)
    return await login_headers(client, email)


async def _link_row(client: AsyncClient, admin_headers: dict, company_id: str) -> dict:
    response = await client.get("/api/v1/admin/payment-links", headers=admin_headers)
    assert response.status_code == 200, response.text
    rows = [row for row in response.json()["companies"] if row["id"] == company_id]
    assert rows, "the merchant with a saved link must be listed"
    return rows[0]


async def _force_error_status(company_id: str) -> None:
    """What a failed verification leaves behind: stored state, not a live probe."""
    async with SessionLocal() as db:
        await db.execute(
            update(Company)
            .where(Company.id == uuid.UUID(company_id))
            .values(aba_payway_links={"KHR": {"link": LINK, "status": "error"}})
        )
        await db.commit()


@pytest.mark.asyncio
async def test_a_khr_only_link_is_listed_and_re_verified() -> None:
    owner_email = f"admin-links-owner-{uuid.uuid4().hex[:10]}@example.com"
    admin_email = f"admin-links-staff-{uuid.uuid4().hex[:10]}@example.com"
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, merchant_headers = await create_free_workspace(client, owner_email, plan="starter")
            company_id = workspace["company"]["id"]
            admin_headers = await _make_platform_admin(client, admin_email)

            # A riel link only: the legacy USD columns stay empty.
            saved = await client.patch(
                "/api/v1/company",
                headers=merchant_headers,
                json={"aba_payway_links": {"KHR": LINK}},
            )
            assert saved.status_code == 200, saved.text
            assert saved.json()["aba_payway_link"] is None

            row = await _link_row(client, admin_headers, company_id)
            assert [entry["currency"] for entry in row["links"]] == ["KHR"]
            assert row["links"][0]["link"] == LINK
            assert row["links"][0]["status"] == "active"  # the mock provider accepts it

            # A link that failed verification is filterable and named by currency,
            # exactly as the health check names it.
            await _force_error_status(company_id)
            failed = await client.get("/api/v1/admin/payment-links?status=error", headers=admin_headers)
            assert failed.status_code == 200, failed.text
            broken = [item for item in failed.json()["companies"] if item["id"] == company_id]
            assert broken and broken[0]["links"][0]["status"] == "error"

            # Re-verify goes through ChmabaPay and clears the stored error.
            verified = await client.post(
                f"/api/v1/admin/payment-links/company/{company_id}/verify",
                headers=admin_headers,
                json={"currency": "KHR"},
            )
            assert verified.status_code == 200, verified.text
            payload = verified.json()
            assert payload["ok"] is True
            assert [(item["currency"], item["status"]) for item in payload["results"]] == [("KHR", "active")]
            assert payload["links"][0]["status"] == "active"

            row = await _link_row(client, admin_headers, company_id)
            assert row["links"][0]["status"] == "active"
    finally:
        await cleanup(admin_email, None)
        await cleanup(owner_email, company_id)


@pytest.mark.asyncio
async def test_approving_one_currency_leaves_the_other_alone() -> None:
    owner_email = f"admin-links-two-owner-{uuid.uuid4().hex[:10]}@example.com"
    admin_email = f"admin-links-two-staff-{uuid.uuid4().hex[:10]}@example.com"
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, merchant_headers = await create_free_workspace(client, owner_email, plan="starter")
            company_id = workspace["company"]["id"]
            saved = await client.patch(
                "/api/v1/company",
                headers=merchant_headers,
                json={"aba_payway_links": {"USD": LINK, "KHR": LINK}},
            )
            assert saved.status_code == 200, saved.text
            admin_headers = await _make_platform_admin(client, admin_email)

            moved = await client.patch(
                f"/api/v1/admin/payment-links/company/{company_id}",
                headers=admin_headers,
                json={"aba_payway_status": "pending", "currency": "KHR"},
            )
            assert moved.status_code == 200, moved.text
            statuses = {entry["currency"]: entry["status"] for entry in moved.json()["links"]}
            assert statuses == {"USD": "active", "KHR": "pending"}
            # The legacy column still mirrors USD, not the currency that moved.
            assert moved.json()["aba_payway_status"] == "active"

            # A currency with no saved link is a 404, not a silent no-op.
            missing = await client.patch(
                f"/api/v1/admin/payment-links/company/{company_id}",
                headers=admin_headers,
                json={"aba_payway_status": "active", "currency": "THB"},
            )
            assert missing.status_code == 404, missing.text
    finally:
        await cleanup(admin_email, None)
        await cleanup(owner_email, company_id)


async def _promote_to_super_admin(email: str) -> None:
    async with SessionLocal() as db:
        await db.execute(text("UPDATE users SET platform_role = 'super_admin' WHERE email = :email"), {"email": email})
        await db.commit()


@pytest.mark.asyncio
async def test_only_a_super_admin_can_replace_a_merchants_link() -> None:
    owner_email = f"admin-links-fix-owner-{uuid.uuid4().hex[:10]}@example.com"
    admin_email = f"admin-links-fix-staff-{uuid.uuid4().hex[:10]}@example.com"
    company_id: str | None = None
    corrected = "https://link.payway.com.kh/ABAPAYkhr991122X"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, merchant_headers = await create_free_workspace(client, owner_email, plan="starter")
            company_id = workspace["company"]["id"]
            saved = await client.patch(
                "/api/v1/company",
                headers=merchant_headers,
                json={"aba_payway_links": {"KHR": LINK}},
            )
            assert saved.status_code == 200, saved.text
            admin_headers = await _make_platform_admin(client, admin_email)

            # A normal platform admin can see and re-verify, but not move money.
            refused = await client.put(
                f"/api/v1/admin/payment-links/company/{company_id}/link",
                headers=admin_headers,
                json={"currency": "KHR", "link": corrected},
            )
            assert refused.status_code == 403, refused.text

            await _promote_to_super_admin(admin_email)
            super_headers = await login_headers(client, admin_email)
            fixed = await client.put(
                f"/api/v1/admin/payment-links/company/{company_id}/link",
                headers=super_headers,
                json={"currency": "KHR", "link": corrected},
            )
            assert fixed.status_code == 200, fixed.text
            result = fixed.json()
            assert result["ok"] is True
            assert [(item["currency"], item["status"]) for item in result["results"]] == [("KHR", "active")]
            assert result["links"][0]["link"] == corrected

            # The old and new URL are both in the audit trail: support acted on
            # the merchant's behalf, and it has to be reviewable afterwards.
            async with SessionLocal() as db:
                rows = (
                    await db.execute(
                        select(AuditLog)
                        .where(
                            AuditLog.action == "admin.payment_link_changed",
                            AuditLog.entity_id == uuid.UUID(company_id),
                        )
                        .order_by(AuditLog.created_at.desc())
                    )
                ).scalars().all()
            assert rows, "changing a payout link must be audited"
            assert rows[0].details["previous_link"] == LINK
            assert rows[0].details["link"] == corrected

            # A blank link is refused rather than silently disconnecting them.
            blank = await client.put(
                f"/api/v1/admin/payment-links/company/{company_id}/link",
                headers=super_headers,
                json={"currency": "KHR", "link": "   "},
            )
            assert blank.status_code == 422, blank.text
    finally:
        await cleanup(admin_email, None)
        await cleanup(owner_email, company_id)


@pytest.mark.asyncio
async def test_manual_payment_test_runs_without_paging(monkeypatch: pytest.MonkeyPatch) -> None:
    owner_email = f"admin-links-smoke-owner-{uuid.uuid4().hex[:10]}@example.com"
    admin_email = f"admin-links-smoke-staff-{uuid.uuid4().hex[:10]}@example.com"
    company_id: str | None = None
    seen: dict = {}

    async def _fake_smoke(db, *, notify: bool = True) -> dict:  # noqa: ANN001
        seen["notify"] = notify
        return {
            "status": "down",
            "summary": "Could not mint a test QR: ChmabaPay did not answer within 15s (ReadTimeout)",
            "notified": False,
        }

    monkeypatch.setattr(admin_api.health_service, "run_payment_smoke", _fake_smoke)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, _ = await create_free_workspace(client, owner_email)
            company_id = workspace["company"]["id"]
            admin_headers = await _make_platform_admin(client, admin_email)

            response = await client.post("/api/v1/admin/system-health/payment-test", headers=admin_headers)
            assert response.status_code == 200, response.text
            assert response.json() == {
                "status": "down",
                "summary": "Could not mint a test QR: ChmabaPay did not answer within 15s (ReadTimeout)",
                "notified": False,
            }
            # The manual run must never page the operations chat; only the
            # scheduled one may.
            assert seen["notify"] is False

            async with SessionLocal() as db:
                rows = (
                    await db.execute(
                        select(AuditLog).where(AuditLog.action == "system_health.payment_test")
                    )
                ).scalars().all()
            assert rows, "a manual payment test must be audited"
    finally:
        await cleanup(admin_email, None)
        await cleanup(owner_email, company_id)
