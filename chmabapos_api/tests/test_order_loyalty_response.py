"""The order payload reports loyalty earned/redeemed."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_order_read_includes_loyalty_fields() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Loyalty Response Store", "Main", plan="starter", email_prefix="loyalty-read")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            customer = (await client.post("/api/v1/customers", headers=headers, json={"name": "Loyal Reader", "email": f"lr-{uuid.uuid4().hex[:8]}@example.com"})).json()
            product = (await client.post("/api/v1/products", headers=headers, json={"name": "Loyal Item", "sku": f"LR-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5})).json()
            order = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "customer_id": customer["id"], "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text
            body = order.json()
            assert body["loyalty_awarded"] == 11
            assert body["redeemed_points"] == 0
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
