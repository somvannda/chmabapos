"""An out-of-warranty repair is a normal sale, not a warranty claim.

The lightweight path: a non-inventory service product for the labour fee plus a
normal stock line for the part on the same order. Revenue and the part's cost
land on the repair date, and nothing touches the warranty lines of the P&L.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_paid_repair_is_sold_as_labour_plus_part() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Paid Repair", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]

            service = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Laptop repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "80.00", "track_inventory": False},
            )
            assert service.status_code == 201, service.text
            part = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Battery part", "sku": f"PRT-{uuid.uuid4().hex[:8]}", "price": "120.00", "cost_price": "70.00", "opening_stock": 2},
            )
            assert part.status_code == 201, part.text

            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": service.json()["id"], "quantity": 1}, {"product_id": part.json()["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            total = Decimal(str(sale.json()["total"]))  # 80 + 120 + 10% service tax

            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["net_revenue"]) == total
            # The service line has no cost of goods; the part carries its own cost.
            assert Decimal(pnl["cost_of_goods"]) == Decimal("70.00")
            assert Decimal(pnl["gross_profit"]) == total - Decimal("70.00")
            # A paid repair is revenue, not warranty expense.
            assert Decimal(pnl["warranty_claims"]) == Decimal("0.00")
            assert Decimal(pnl["contribution_profit"]) == Decimal(pnl["gross_profit"])

            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            part_row = next((row for row in inventory if row["product_id"] == part.json()["id"]), None)
            assert part_row is not None and Decimal(str(part_row["on_hand"])) == Decimal("1")
            service_row = next((row for row in inventory if row["product_id"] == service.json()["id"]), None)
            # A service product is not stock, so it is never counted as an asset.
            assert service_row is None or Decimal(str(service_row["on_hand"])) == Decimal("0")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_warranty_and_paid_repair_guide_is_published() -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/public/guides/electronics/warranty-claims-and-paid-repairs")
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["slug"] == "warranty-claims-and-paid-repairs"
        assert "warranty" in body["title"].lower()
        assert len(body["sections"]) >= 3
        assert any("repair" in section["heading"].lower() for section in body["sections"])
