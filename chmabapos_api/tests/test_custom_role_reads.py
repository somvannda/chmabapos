"""A custom role only reaches the surfaces its permissions unlock."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_reports_only_role_cannot_read_catalog_inventory_or_orders() -> None:
    company_id = None
    email = None
    user_email = f"reports-only-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Reports Role Store", "Main", plan="pro", email_prefix="reports-role")
            email, company_id = ctx["email"], ctx["company_id"]
            owner = ctx["store_headers"]
            role = await client.post("/api/v1/roles", headers=owner, json={"name": "Reports only", "permissions": ["reports.view"]})
            assert role.status_code == 201, role.text
            key = role.json()["key"]
            invite = await client.post(
                "/api/v1/team/invitations",
                headers=owner,
                json={"email": user_email, "role": key, "store_ids": [ctx["store_id"]]},
            )
            assert invite.status_code == 201, invite.text
            accepted = await client.post(
                "/api/v1/team/invitations/accept",
                json={"token": invite.json()["dev_invitation_token"], "full_name": "Reports Only", "password": "strong-password"},
            )
            assert accepted.status_code == 200, accepted.text
            user = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}

            assert (await client.get("/api/v1/reports/summary", headers=user)).status_code == 200
            assert (await client.get("/api/v1/reports/margin", headers=user)).status_code == 200
            assert (await client.get("/api/v1/products", headers=user)).status_code == 403
            assert (await client.get("/api/v1/inventory", headers=user)).status_code == 403
            assert (await client.get("/api/v1/orders", headers=user)).status_code == 403
            assert (await client.get("/api/v1/customers", headers=user)).status_code == 403
    finally:
        if company_id:
            await cleanup_company(company_id, [email, user_email])
