"""A serial unit without a receipt cost must not inherit an unrelated layer."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_serial_without_cost_uses_the_product_cost() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Fallback Store", "Main", plan="starter", email_prefix="serial-fallback")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={
                        "name": "Fallback Phone",
                        "sku": f"FB-{uuid.uuid4().hex[:8]}",
                        "price": "300.00",
                        "cost_price": "200.00",
                        "opening_stock": 0,
                        "track_serials": True,
                    },
                )
            ).json()
            # A cheap receipt layer at 100 (like a trade-in) so a pooled average
            # would be 100 if the serial's own cost were ignored.
            cheap = await client.post(
                f"/api/v1/inventory/{product['id']}/restock",
                headers=store_headers,
                json={"quantity": 1, "unit_cost": "100.00", "serials": [{"serial_number": f"CHEAP-{uuid.uuid4().hex[:6]}", "unit_cost": "100.00"}]},
            )
            assert cheap.status_code == 200, cheap.text
            # Add a second unit without any cost. The catalogue cost is 200.
            serial = f"NOCOST-{uuid.uuid4().hex[:8]}"
            added = await client.post(
                f"/api/v1/products/{product['id']}/serials",
                headers=store_headers,
                json={"serials": [{"serial_number": serial}]},
            )
            assert added.status_code in (200, 201), added.text
            assert Decimal(str(added.json()[0]["cost_price"])) == Decimal("200.00")
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            margin = (await client.get("/api/v1/reports/margin", headers=store_headers)).json()
            row = next(item for item in margin["rows"] if item["product_id"] == product["id"])
            assert Decimal(str(row["cost"])) == Decimal("200.00")
            assert Decimal(str(row["revenue"])) == Decimal("300.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
