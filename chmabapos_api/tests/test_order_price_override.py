"""A sale line can carry an approved price, but only a manager may set one.

Repair invoices must charge what the customer approved even when the catalogue
price has moved; letting any cashier send a price would be a hole in the till.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _product(client, headers, store_headers) -> dict:
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Priced item {uuid.uuid4().hex[:6]}", "sku": f"PR-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "40.00", "opening_stock": 10},
    )
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_owner_can_price_a_line_without_changing_its_cost() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Price Override", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _product(client, headers, store_headers)

            # Without an override the catalogue price applies.
            plain = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"})
            assert plain.status_code == 201, plain.text
            assert Decimal(str(plain.json()["items"][0]["unit_price"])) == Decimal("100.00")

            priced = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 2, "unit_price": "90.00"}], "payment_method": "cash"},
            )
            assert priced.status_code == 201, priced.text
            line = priced.json()["items"][0]
            assert Decimal(str(line["unit_price"])) == Decimal("90.00")
            assert Decimal(str(line["line_total"])) == Decimal("180.00")
            assert Decimal(str(priced.json()["subtotal"])) == Decimal("180.00")

            # The approved price changes revenue, not what the unit cost.
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["cost_of_goods"]) == Decimal("120.00")  # 1 + 2 units at 40
            assert Decimal(pnl["net_revenue"]) == Decimal(str(plain.json()["total"])) + Decimal(str(priced.json()["total"]))
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_cashier_cannot_set_a_line_price() -> None:
    company_id: str | None = None
    email: str | None = None
    cashier_email = f"priced-cashier-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Price Guard", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _product(client, headers, store_headers)

            invite = await client.post("/api/v1/team/invitations", headers=headers, json={"email": cashier_email, "role": "cashier", "store_ids": [ctx["store_id"]]})
            assert invite.status_code == 201, invite.text
            accepted = await client.post("/api/v1/team/invitations/accept", json={"token": invite.json()["dev_invitation_token"], "full_name": "Priced Cashier", "password": "strong-password"})
            assert accepted.status_code == 200, accepted.text
            cashier = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}

            refused = await client.post("/api/v1/orders", headers=cashier, json={"items": [{"product_id": product["id"], "quantity": 1, "unit_price": "1.00"}], "payment_method": "cash"})
            assert refused.status_code == 403, refused.text
            assert "price" in refused.json()["detail"].lower()

            # A normal sale at the catalogue price still goes through.
            normal = await client.post("/api/v1/orders", headers=cashier, json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"})
            assert normal.status_code == 201, normal.text
            assert Decimal(str(normal.json()["items"][0]["unit_price"])) == Decimal("100.00")
    finally:
        await cleanup_company(company_id, [email, cashier_email] if email else [cashier_email])
