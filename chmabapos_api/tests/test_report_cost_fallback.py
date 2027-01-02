"""Reports fall back to real receipt costs when a legacy sale has no snapshot."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _clear_order_cost(order_id: str) -> None:
    async with SessionLocal() as db:
        await db.execute(text("UPDATE order_items SET cost_price = NULL WHERE order_id = :order_id"), {"order_id": uuid.UUID(order_id)})
        await db.commit()


@pytest.mark.asyncio
async def test_reports_use_serial_cost_when_a_sale_has_no_frozen_cost() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Report Serial Store", "Main", plan="starter", email_prefix="report-serial")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Report Laptop", "sku": f"RL-{uuid.uuid4().hex[:8]}", "price": "950.00", "cost_price": "804.85", "track_serials": True},
                )
            ).json()
            serial = f"RL-{uuid.uuid4().hex[:8]}"
            restocked = await client.post(
                f"/api/v1/inventory/{product['id']}/restock",
                headers=store_headers,
                json={"quantity": 1, "unit_cost": "750.00", "serials": [{"serial_number": serial, "unit_cost": "750.00"}]},
            )
            assert restocked.status_code == 200, restocked.text
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            await _clear_order_cost(sale.json()["id"])

            margin = (await client.get("/api/v1/reports/margin", headers=store_headers)).json()
            row = next(item for item in margin["rows"] if item["product_id"] == product["id"])
            assert Decimal(str(row["cost"])) == Decimal("750.00")
            assert Decimal(str(row["margin"])) == Decimal("200.00")
            assert row["lines"][0]["cost_source"] == "serial"

            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(str(pnl["cost_of_goods"])) == Decimal("750.00")

            condition = (await client.get("/api/v1/reports/condition", headers=store_headers)).json()
            # The laptop was never graded, so its cost lands in unassessed stock.
            assert Decimal(str(condition["unassessed_cost"])) == Decimal("750.00")

            custom = (
                await client.get(
                    "/api/v1/reports/custom",
                    headers=store_headers,
                    params={"metrics": "revenue,cost,margin", "group_by": "product"},
                )
            ).json()
            custom_row = next(item for item in custom["rows"] if item["label"] == "Report Laptop")
            assert Decimal(str(custom_row["cost"])) == Decimal("750.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_reports_use_weighted_receipt_cost_when_a_plain_sale_has_no_frozen_cost() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Report Weighted Store", "Main", plan="starter", email_prefix="report-weighted")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Report Widget", "sku": f"RW-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "60.00"},
                )
            ).json()
            for cost in ("40.00", "60.00"):
                restocked = await client.post(
                    f"/api/v1/inventory/{product['id']}/restock",
                    headers=store_headers,
                    json={"quantity": 2, "unit_cost": cost},
                )
                assert restocked.status_code == 200, restocked.text
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            await _clear_order_cost(sale.json()["id"])

            margin = (await client.get("/api/v1/reports/margin", headers=store_headers)).json()
            row = next(item for item in margin["rows"] if item["product_id"] == product["id"])
            assert Decimal(str(row["cost"])) == Decimal("50.00")
            assert row["lines"][0]["cost_source"] == "weighted_average"

            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(str(pnl["cost_of_goods"])) == Decimal("50.00")

            custom = (
                await client.get(
                    "/api/v1/reports/custom",
                    headers=store_headers,
                    params={"metrics": "cost", "group_by": "product"},
                )
            ).json()
            custom_row = next(item for item in custom["rows"] if item["label"] == "Report Widget")
            assert Decimal(str(custom_row["cost"])) == Decimal("50.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])
