"""Reports must agree with each other and explain every number.

Pins the fixes for the report trust pass: the discount bridge from gross to net,
net-of-discount category totals, unassessed stock kept out of graded revenue,
projection gating, supplier bills shown inside cash expenses, and real filter
choices for the custom report builder.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_report_numbers_reconcile_and_unassessed_stock_is_separate() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Trust Report Store", "Main", plan="pro", email_prefix="trust-report")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers, store_id = ctx["headers"], ctx["store_headers"], ctx["store_id"]
            today = date.today().isoformat()

            # No service tax, so gross - discounts = net exactly like the report case.
            configured = await client.patch(f"/api/v1/stores/{store_id}", headers=headers, json={"service_tax_rate": 0})
            assert configured.status_code == 200, configured.text

            category = (await client.get("/api/v1/categories", headers=headers)).json()[0]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={
                        "name": "MacBook Pro 14",
                        "sku": f"MB-{uuid.uuid4().hex[:8]}",
                        "price": "950.00",
                        "cost_price": "750.00",
                        "category_id": category["id"],
                        "opening_stock": 5,
                    },
                )
            ).json()
            order = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "discount": "20.00", "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text

            summary = (await client.get(f"/api/v1/reports/summary?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert Decimal(str(summary["gross_sales"])) == Decimal("950.00")
            assert Decimal(str(summary["discounts"])) == Decimal("20.00")
            assert Decimal(str(summary["refunds"])) == Decimal("0.00")
            assert Decimal(str(summary["net_after_refunds"])) == Decimal("930.00")
            assert Decimal(str(summary["category_sales"][0]["amount"])) == Decimal("930.00")
            assert Decimal(str(summary["top_products"][0]["amount"])) == Decimal("930.00")
            assert summary["projection_ready"] is False
            assert summary["days_with_sales"] == 1
            assert Decimal(str(summary["projected_next_30_days_low"])) <= Decimal(str(summary["projected_next_30_days_high"]))
            assert summary["previous"] is not None

            margin = (await client.get(f"/api/v1/reports/margin?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert Decimal(str(margin["by_category"][0]["revenue"])) == Decimal("930.00")
            assert Decimal(str(margin["by_category"][0]["margin"])) == Decimal("180.00")

            pnl = (await client.get(f"/api/v1/reports/profit-loss?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert Decimal(str(pnl["gross_before_discounts"])) == Decimal("950.00")
            assert Decimal(str(pnl["discounts"])) == Decimal("20.00")
            assert Decimal(str(pnl["refunds"])) == Decimal("0.00")
            assert Decimal(str(pnl["net_revenue"])) == Decimal("930.00")
            assert Decimal(str(pnl["net_profit"])) == Decimal("180.00")

            condition = (await client.get(f"/api/v1/reports/condition?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert Decimal(str(condition["revenue"])) == Decimal("0.00")
            assert Decimal(str(condition["unassessed_revenue"])) == Decimal("930.00")
            assert Decimal(str(condition["unassessed_cost"])) == Decimal("750.00")
            assert Decimal(str(condition["unassessed_margin"])) == Decimal("180.00")

            custom = (await client.get(f"/api/v1/reports/custom?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert any(option["value"] == category["id"] for option in custom["filter_options"]["categories"])
            assert any(option["value"] == product["id"] for option in custom["filter_options"]["products"])
            assert any(option["value"] == "cash" for option in custom["filter_options"]["payment_methods"])
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_paid_supplier_bill_shows_in_cash_expenses_without_double_counting() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Supplier Cash Store", "Main", plan="pro", email_prefix="supplier-cash")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            today = date.today().isoformat()
            rent = next(
                row["id"]
                for row in (await client.get("/api/v1/expense-categories", headers=store_headers)).json()
                if row["name"] == "Rent"
            )
            bill = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={
                    "vendor_name": "Supplier Co",
                    "category_id": rent,
                    "invoice_number": f"INV-{uuid.uuid4().hex[:6]}",
                    "issued_on": today,
                    "due_on": today,
                    "amount": "50.00",
                },
            )
            assert bill.status_code == 201, bill.text
            paid = await client.post(
                f"/api/v1/supplier-bills/{bill.json()['id']}/pay",
                headers=store_headers,
                json={"paid_on": today, "payment_method": "cash"},
            )
            assert paid.status_code == 200, paid.text

            cash = (await client.get(f"/api/v1/reports/cash-flow?from_date={today}&to_date={today}", headers=store_headers)).json()
            assert Decimal(str(cash["cash_expenses"])) == Decimal("50.00")
            assert Decimal(str(cash["cash_supplier_bills"])) == Decimal("50.00")
            assert Decimal(str(cash["cash_out"])) == Decimal("50.00")
            assert Decimal(str(cash["net_cash"])) == Decimal("-50.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
