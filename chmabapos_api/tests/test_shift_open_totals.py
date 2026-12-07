"""The live open-shift read must include sales made during the shift."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_open_shift_reports_live_totals_before_close() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Live Shift Store", "Main", plan="starter", email_prefix="live-shift")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Shift Item", "sku": f"SH-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
                )
            ).json()
            opened = await client.post("/api/v1/shifts/open", headers=store_headers, json={"opening_float": "100.00"})
            assert opened.status_code == 201, opened.text
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            live = await client.get("/api/v1/shifts/open", headers=store_headers)
            assert live.status_code == 200, live.text
            body = live.json()
            assert Decimal(str(body["sales_total"])) == Decimal("11.00")
            assert Decimal(str(body["cash_received"])) == Decimal("11.00")
            assert Decimal(str(body["expected_cash"])) == Decimal("111.00")
            assert body["orders_count"] == 1

            closed = await client.post(f"/api/v1/shifts/{body['id']}/close", headers=store_headers, json={"counted_cash": "111.00"})
            assert closed.status_code == 200, closed.text
            assert Decimal(str(closed.json()["difference"])) == Decimal("0.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
