"""Accountant-facing exports of the profit-and-loss statement and expense ledger."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_profit_loss_and_expense_exports_are_csv() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Export Store", "Main", plan="starter", email_prefix="finance-export")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            today = date.today().isoformat()
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Export Item", "sku": f"EX-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "40.00", "category_id": category_id, "opening_stock": 5},
                )
            ).json()
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            rent = next(
                row["id"]
                for row in (await client.get("/api/v1/expense-categories", headers=store_headers)).json()
                if row["name"] == "Rent"
            )
            created = await client.post(
                "/api/v1/expenses",
                headers=store_headers,
                json={
                    "spent_on": today,
                    "amount": "30.00",
                    "category_id": rent,
                    "payee": 'Landlord, "Main St"',
                    "note": "December rent",
                },
            )
            assert created.status_code == 201, created.text

            statement = await client.get(f"/api/v1/reports/profit-loss.csv?from_date={today}&to_date={today}", headers=store_headers)
            assert statement.status_code == 200, statement.text
            assert statement.headers["content-type"].startswith("text/csv")
            body = statement.text
            assert "Chmaba profit & loss" in body
            assert "Revenue (net of discounts and refunds)" in body
            assert "Discounts" in body
            assert "Cost of goods sold" in body
            assert "Net profit" in body
            assert "Rent" in body
            assert "30.00" in body

            ledger = await client.get(f"/api/v1/reports/expenses.csv?from_date={today}&to_date={today}", headers=store_headers)
            assert ledger.status_code == 200, ledger.text
            assert ledger.headers["content-type"].startswith("text/csv")
            text = ledger.text
            assert "Date,Category,Store,Paid to,Payment method" in text
            assert '"Landlord, ""Main St"""' in text
            assert "30.00" in text
            assert text.count("\n") >= 2

            assert (await client.get(f"/api/v1/reports/expenses.csv?status=nonsense&from_date={today}&to_date={today}", headers=store_headers)).status_code == 400
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
