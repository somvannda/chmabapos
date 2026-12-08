"""Cashiers must not read financial reports through the API."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_cashier_cannot_read_reports() -> None:
    company_id = None
    email = None
    cashier_email = f"report-cashier-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Report Guard Store", "Main", plan="starter", email_prefix="report-guard")
            email, company_id = ctx["email"], ctx["company_id"]
            owner = ctx["store_headers"]
            invite = await client.post(
                "/api/v1/team/invitations",
                headers=owner,
                json={"email": cashier_email, "role": "cashier", "store_ids": [ctx["store_id"]]},
            )
            assert invite.status_code == 201, invite.text
            accepted = await client.post(
                "/api/v1/team/invitations/accept",
                json={"token": invite.json()["dev_invitation_token"], "full_name": "Report Cashier", "password": "strong-password"},
            )
            assert accepted.status_code == 200, accepted.text
            cashier = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}

            assert (await client.get("/api/v1/reports/summary", headers=cashier)).status_code == 200
            assert (await client.get("/api/v1/reports/margin", headers=cashier)).status_code == 403
            assert (await client.get("/api/v1/reports/condition", headers=cashier)).status_code == 403

            owner_report = await client.get("/api/v1/reports/summary", headers=owner)
            assert owner_report.status_code == 200, owner_report.text
    finally:
        if company_id:
            await cleanup_company(company_id, [email, cashier_email] if email else [cashier_email])
