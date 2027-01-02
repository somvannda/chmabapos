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
        assert workspace["company"]["receipt_active_template"] == ""
        assert workspace["company"]["receipt_default_template"] == ""
        assert workspace["company"]["buyback_receipt_active_template"] == ""
        assert workspace["company"]["buyback_receipt_default_template"] == ""
        assert workspace["company"]["receipt_preferences"] == {}
        assert workspace["company"]["buyback_receipt_preferences"] == {}

        paid = await client.post(f"/api/v1/mock/chamabapay/{workspace['billing_payment']['external_id']}/complete")
        assert paid.status_code == 204
        second = await client.post("/api/v1/stores", headers=headers, json={"name": "Branch Two", "currency_code": "USD", "timezone": "Asia/Phnom_Penh"})
        assert second.status_code == 201, second.text
        store_two = second.json()["id"]

        sales_layout = [{"id": "logo", "type": "logo", "enabled": True, "align": "center", "span": "3"}]
        buyback_layout = [{"id": "device", "type": "device", "enabled": True, "align": "left", "span": "3"}]
        sales_prefs = {
            "receipt_prefix": "AIS",
            "receipt_size": "a5",
            "receipt_template": "professional",
            "receipt_logo": "data:image/png;base64,abc",
            "receipt_language": "both",
            "receipt_labels": {"en": {"receipt_heading": "INVOICE"}, "km": {}},
            "receipt_note": "Shared note",
            "receipt_show_sku": False,
            "tax_label": "VAT",
            "tax_inclusive": False,
            "charge_tax": True,
        }
        buyback_prefs = {
            "buyback_receipt_prefix": "BB",
            "buyback_receipt_size": "a5",
            "buyback_receipt_template": "professional",
            "buyback_receipt_logo": "",
            "buyback_receipt_declaration": "Shared declaration",
            "buyback_receipt_note": "Shared buyback note",
        }
        updated = await client.patch(
            "/api/v1/company",
            headers=headers,
            json={
                "receipt_templates": {"Compact": sales_layout},
                "receipt_active_template": "Compact",
                "receipt_default_template": "Compact",
                "receipt_preferences": sales_prefs,
                "buyback_receipt_templates": {"Trade-in": buyback_layout},
                "buyback_receipt_active_template": "Trade-in",
                "buyback_receipt_default_template": "Trade-in",
                "buyback_receipt_preferences": buyback_prefs,
            },
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["receipt_templates"] == {"Compact": sales_layout}
        assert body["receipt_active_template"] == "Compact"
        assert body["receipt_default_template"] == "Compact"
        assert body["receipt_preferences"] == sales_prefs
        assert body["buyback_receipt_templates"] == {"Trade-in": buyback_layout}
        assert body["buyback_receipt_active_template"] == "Trade-in"
        assert body["buyback_receipt_default_template"] == "Trade-in"
        assert body["buyback_receipt_preferences"] == buyback_prefs

        for store_id in (store_one, store_two):
            current = await client.get("/api/v1/workspaces/current", headers={**headers, "X-Store-ID": store_id})
            assert current.status_code == 200
            current_body = current.json()
            company = current_body["company"]
            assert company["receipt_templates"] == {"Compact": sales_layout}
            assert company["receipt_active_template"] == "Compact"
            assert company["receipt_default_template"] == "Compact"
            assert company["receipt_preferences"] == sales_prefs
            assert company["buyback_receipt_templates"] == {"Trade-in": buyback_layout}
            assert company["buyback_receipt_active_template"] == "Trade-in"
            assert company["buyback_receipt_default_template"] == "Trade-in"
            assert company["buyback_receipt_preferences"] == buyback_prefs
            store_prefs = current_body["store"]["preferences"]
            for key, value in {**sales_prefs, **buyback_prefs}.items():
                assert store_prefs[key] == value

        # A store created after the design was saved inherits the shared fields
        # that backend order numbering/tax calculation read from store preferences.
        third = await client.post("/api/v1/stores", headers=headers, json={"name": "Branch Three", "currency_code": "USD", "timezone": "Asia/Phnom_Penh"})
        assert third.status_code == 201, third.text
        for key, value in {**sales_prefs, **buyback_prefs}.items():
            assert third.json()["preferences"][key] == value

        # An empty map clears the shared templates back to the built-in fallback.
        cleared = await client.patch(
            "/api/v1/company",
            headers=headers,
            json={
                "receipt_templates": {},
                "receipt_active_template": "",
                "receipt_default_template": "",
                "buyback_receipt_templates": {},
                "buyback_receipt_active_template": "",
                "buyback_receipt_default_template": "",
            },
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["receipt_templates"] == {}
        assert cleared.json()["buyback_receipt_templates"] == {}
        assert cleared.json()["receipt_active_template"] == ""
        assert cleared.json()["receipt_default_template"] == ""
        assert cleared.json()["buyback_receipt_active_template"] == ""
        assert cleared.json()["buyback_receipt_default_template"] == ""
