"""Inventory managers can manage stock but cannot create sales."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_inventory_manager_cannot_create_a_sale() -> None:
    company_id = None
    email = None
    inv_email = f"sales-guard-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Sales Guard Store", "Main", plan="starter", email_prefix="sales-guard")
            email, company_id = ctx["email"], ctx["company_id"]
            owner = ctx["store_headers"]
            product = (await client.post("/api/v1/products", headers=owner, json={"name": "Guard Item", "sku": f"SG-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5})).json()
            invite = await client.post("/api/v1/team/invitations", headers=owner, json={"email": inv_email, "role": "inventory_manager", "store_ids": [ctx["store_id"]]})
            assert invite.status_code == 201, invite.text
            accepted = await client.post("/api/v1/team/invitations/accept", json={"token": invite.json()["dev_invitation_token"], "full_name": "Guard Inv", "password": "strong-password"})
            assert accepted.status_code == 200, accepted.text
            inv_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}

            sale = await client.post(
                "/api/v1/orders",
                headers=inv_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 403, sale.text

            assert (await client.post("/api/v1/shifts/open", headers=inv_headers, json={"opening_float": "0.00"})).status_code == 403
            assert (
                await client.post(
                    "/api/v1/held-orders",
                    headers=inv_headers,
                    json={"items": [{"product_id": product["id"], "quantity": 1}], "order_type": "takeaway"},
                )
            ).status_code == 403
            assert (await client.post("/api/v1/customers", headers=inv_headers, json={"name": "Nope", "phone": "+855100000199"})).status_code == 403
            assert (await client.get("/api/v1/customers", headers=inv_headers)).status_code == 403
            assert (await client.get("/api/v1/deliveries", headers=inv_headers)).status_code == 403

            owner_sale = await client.post(
                "/api/v1/orders",
                headers=owner,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert owner_sale.status_code == 201, owner_sale.text
            order_id = owner_sale.json()["id"]
            detail = (await client.get(f"/api/v1/orders/{order_id}", headers=owner)).json()
            item = detail["items"][0]

            refund = await client.post(
                f"/api/v1/orders/{order_id}/refund",
                headers=inv_headers,
                json={"method": "cash", "items": [{"product_id": item["product_id"], "order_item_id": item["id"], "quantity": 1}]},
            )
            assert refund.status_code == 403, refund.text
            assert (await client.post(f"/api/v1/orders/{order_id}/cancel", headers=inv_headers)).status_code == 403
    finally:
        if company_id:
            await cleanup_company(company_id, [email, inv_email])
