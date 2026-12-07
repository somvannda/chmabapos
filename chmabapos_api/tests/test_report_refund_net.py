"""A fully refunded order must not be subtracted twice from net sales."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_full_refund_does_not_zero_or_double_subtract_net() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Refund Net Store", "Main", plan="starter", email_prefix="refund-net")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Refund Net Item", "sku": f"RN-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
                )
            ).json()

            keep = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert keep.status_code == 201, keep.text
            refunded = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert refunded.status_code == 201, refunded.text

            refunded_order = refunded.json()
            detail = (await client.get(f"/api/v1/orders/{refunded_order['id']}", headers=store_headers)).json()
            item = detail["items"][0]
            refund = await client.post(
                f"/api/v1/orders/{refunded_order['id']}/refund",
                headers=store_headers,
                json={
                    "method": "cash",
                    "items": [
                        {
                            "product_id": item["product_id"],
                            "order_item_id": item["id"],
                            "quantity": 1,
                        }
                    ],
                },
            )
            assert refund.status_code == 201, refund.text

            report = (await client.get("/api/v1/reports/summary", headers=store_headers)).json()
            # One 11.00 sale stays, the other is fully refunded: net is 11.00,
            # never 0.00 and never -11.00.
            assert Decimal(str(report["net_sales"])) == Decimal("11.00")
            assert Decimal(str(report["refunds"])) == Decimal("11.00")
            assert Decimal(str(report["net_after_refunds"])) == Decimal("11.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
