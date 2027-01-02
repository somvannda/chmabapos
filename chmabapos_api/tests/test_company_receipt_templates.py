from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.mark.asyncio
async def test_shared_receipt_templates_round_trip_across_stores() -> None:
    """Named receipt layouts are stored on the company, so a template saved
    from one store is visible when another store reads the workspace."""
    email = f"receipt-templates-{uuid.uuid4().hex[:10]}@example.com"
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        register = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Template Owner", "password": "strong-password"})
        assert register.status_code == 201
        verify = await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
        assert verify.status_code == 200
        login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        setup = await client.post(
            "/api/v1/workspaces/setup",
            headers=headers,
            json={"company_name": "Template Co", "store_name": "Main", "country": "Cambodia", "currency_code": "USD", "plan_code": "pro"},
        )
        assert setup.status_code == 201, setup.text
        workspace = setup.json()
        store_one = workspace["store"]["id"]
        assert workspace["company"]["receipt_templates"] == {}
        assert workspace["company"]["buyback_receipt_templates"] == {}

        paid = await client.post(f"/api/v1/mock/chamabapay/{workspace['billing_payment']['external_id']}/complete")
        assert paid.status_code == 204
        second = await client.post("/api/v1/stores", headers=headers, json={"name": "Branch Two", "currency_code": "USD", "timezone": "Asia/Phnom_Penh"})
        assert second.status_code == 201, second.text
        store_two = second.json()["id"]

        sales_layout = [{"id": "logo", "type": "logo", "enabled": True, "align": "center", "span": "3"}]
        buyback_layout = [{"id": "device", "type": "device", "enabled": True, "align": "left", "span": "3"}]
        updated = await client.patch(
            "/api/v1/company",
            headers=headers,
            json={
                "receipt_templates": {"Compact": sales_layout},
                "buyback_receipt_templates": {"Trade-in": buyback_layout},
            },
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["receipt_templates"] == {"Compact": sales_layout}
        assert body["buyback_receipt_templates"] == {"Trade-in": buyback_layout}

        for store_id in (store_one, store_two):
            current = await client.get("/api/v1/workspaces/current", headers={**headers, "X-Store-ID": store_id})
            assert current.status_code == 200
            company = current.json()["company"]
            assert company["receipt_templates"] == {"Compact": sales_layout}
            assert company["buyback_receipt_templates"] == {"Trade-in": buyback_layout}

        # An empty map clears the shared templates back to the built-in fallback.
        cleared = await client.patch(
            "/api/v1/company",
            headers=headers,
            json={"receipt_templates": {}, "buyback_receipt_templates": {}},
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["receipt_templates"] == {}
        assert cleared.json()["buyback_receipt_templates"] == {}
