"""Consolidated profit and loss across stores, translated to the base currency."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


def _category(categories: list[dict], name: str) -> str:
    return next(row["id"] for row in categories if row["name"] == name)


@pytest.mark.asyncio
async def test_consolidated_profit_loss_translates_each_store() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Consolidated PL", "Main USD", plan="pro", email_prefix="consol-pl")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["headers"]
            store1 = ctx["store_headers"]
            today = date.today().isoformat()

            # Second store in KHR, with a USD/KHR rate of 4,000.
            currencies = await client.put(
                "/api/v1/settings/currencies",
                headers=headers,
                json={"primary_code": "USD", "enabled_codes": ["USD", "KHR"]},
            )
            assert currencies.status_code == 200, currencies.text
            rate = await client.post(
                "/api/v1/exchange-rates",
                headers=headers,
                json={"base_currency_code": "USD", "quote_currency_code": "KHR", "rate": "4000"},
            )
            assert rate.status_code == 201, rate.text
            second = await client.post(
                "/api/v1/stores",
                headers=headers,
                json={"name": "Branch KHR", "currency_code": "KHR", "timezone": "Asia/Phnom_Penh"},
            )
            assert second.status_code == 201, second.text
            store2 = {**headers, "X-Store-ID": second.json()["id"]}

            categories = (await client.get("/api/v1/categories", headers=headers)).json()
            category_id = categories[0]["id"]
            expense_categories = (await client.get("/api/v1/expense-categories", headers=store1)).json()
            rent = _category(expense_categories, "Rent")

            usd_product = (
                await client.post(
                    "/api/v1/products",
                    headers=store1,
                    json={"name": "USD Item", "sku": f"US-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "40.00", "category_id": category_id, "opening_stock": 10},
                )
            ).json()
            khr_product = (
                await client.post(
                    "/api/v1/products",
                    headers=store2,
                    json={"name": "KHR Item", "sku": f"KH-{uuid.uuid4().hex[:8]}", "price": "4000", "cost_price": "2000", "category_id": category_id, "opening_stock": 10},
                )
            ).json()

            usd_sale = await client.post("/api/v1/orders", headers=store1, json={"items": [{"product_id": usd_product["id"], "quantity": 1}], "payment_method": "cash"})
            assert usd_sale.status_code == 201, usd_sale.text
            khr_sale = await client.post("/api/v1/orders", headers=store2, json={"items": [{"product_id": khr_product["id"], "quantity": 1}], "payment_method": "cash"})
            assert khr_sale.status_code == 201, khr_sale.text
            assert khr_sale.json()["currency_code"] == "KHR"

            for headers_for_store, amount in ((store1, "30.00"), (store2, "4000")):
                expense = await client.post(
                    "/api/v1/expenses",
                    headers=headers_for_store,
                    json={"spent_on": today, "amount": amount, "category_id": rent},
                )
                assert expense.status_code == 201, expense.text
            shared = await client.post(
                "/api/v1/expenses",
                headers=store1,
                json={"spent_on": today, "amount": "10.00", "category_id": rent, "store_id": None},
            )
            assert shared.status_code == 201, shared.text

            report = await client.get(f"/api/v1/reports/consolidated/profit-loss?from_date={today}&to_date={today}", headers=headers)
            assert report.status_code == 200, report.text
            body = report.json()
            assert body["base_currency_code"] == "USD"
            assert body["stores_count"] == 2

            rows = {row["store_name"]: row for row in body["per_store"]}
            usd_row = rows["Main USD"]
            khr_row = rows["Branch KHR"]
            # 110.00 USD incl. tax, 40.00 cost, 30.00 rent.
            assert Decimal(usd_row["revenue"]) == Decimal("110.00")
            assert Decimal(usd_row["cost_of_goods"]) == Decimal("40.00")
            assert Decimal(usd_row["expenses"]) == Decimal("30.00")
            assert Decimal(usd_row["net_profit"]) == Decimal("40.00")
            # 4,400 KHR = 1.10 USD; 2,000 KHR cost = 0.50 USD; 4,000 KHR rent = 1.00 USD.
            assert khr_row["currency_code"] == "KHR"
            assert Decimal(khr_row["revenue"]) == Decimal("1.10")
            assert Decimal(khr_row["cost_of_goods"]) == Decimal("0.50")
            assert Decimal(khr_row["expenses"]) == Decimal("1.00")
            assert Decimal(khr_row["net_profit"]) == Decimal("-0.40")

            assert Decimal(body["revenue"]) == Decimal("111.10")
            assert Decimal(body["cost_of_goods"]) == Decimal("40.50")
            assert Decimal(body["gross_profit"]) == Decimal("70.60")
            assert Decimal(body["store_expenses"]) == Decimal("31.00")
            assert Decimal(body["company_expenses"]) == Decimal("10.00")
            assert Decimal(body["expenses_total"]) == Decimal("41.00")
            assert Decimal(body["accrued_bills"]) == Decimal("0.00")
            assert Decimal(body["net_profit"]) == Decimal("29.60")

            statement_csv = await client.get(f"/api/v1/reports/consolidated/profit-loss.csv?from_date={today}&to_date={today}", headers=headers)
            assert statement_csv.status_code == 200, statement_csv.text
            assert statement_csv.headers["content-type"].startswith("text/csv")
            csv_text = statement_csv.text
            assert "Chmaba consolidated profit & loss" in csv_text
            assert "By store,Revenue,Cost of goods" in csv_text
            assert "Branch KHR" in csv_text
            assert "29.60" in csv_text

            # Consolidated cash flow: cash only, company-wide costs excluded.
            cash = await client.get(f"/api/v1/reports/consolidated/cash-flow?from_date={today}&to_date={today}", headers=headers)
            assert cash.status_code == 200, cash.text
            cash_body = cash.json()
            assert cash_body["base_currency_code"] == "USD"
            assert Decimal(cash_body["cash_sales"]) == Decimal("111.10")
            assert Decimal(cash_body["cash_expenses"]) == Decimal("31.00")
            assert Decimal(cash_body["cash_in"]) == Decimal("111.10")
            assert Decimal(cash_body["cash_out"]) == Decimal("31.00")
            assert Decimal(cash_body["net_cash"]) == Decimal("80.10")
            cash_rows = {row["store_name"]: row for row in cash_body["per_store"]}
            assert Decimal(cash_rows["Main USD"]["cash_sales"]) == Decimal("110.00")
            assert Decimal(cash_rows["Main USD"]["cash_expenses"]) == Decimal("30.00")
            assert Decimal(cash_rows["Main USD"]["net_cash"]) == Decimal("80.00")
            assert Decimal(cash_rows["Branch KHR"]["cash_sales"]) == Decimal("1.10")
            assert Decimal(cash_rows["Branch KHR"]["cash_expenses"]) == Decimal("1.00")
            assert Decimal(cash_rows["Branch KHR"]["net_cash"]) == Decimal("0.10")
            scoped_cash = await client.get(
                f"/api/v1/reports/consolidated/cash-flow?from_date={today}&to_date={today}",
                headers=headers,
                params=[("store_ids", second.json()["id"])],
            )
            assert scoped_cash.status_code == 200, scoped_cash.text
            assert scoped_cash.json()["stores_count"] == 1
            assert Decimal(scoped_cash.json()["net_cash"]) == Decimal("0.10")

            cash_csv = await client.get(f"/api/v1/reports/consolidated/cash-flow.csv?from_date={today}&to_date={today}", headers=headers)
            assert cash_csv.status_code == 200, cash_csv.text
            assert cash_csv.headers["content-type"].startswith("text/csv")
            assert "Chmaba consolidated cash flow" in cash_csv.text
            assert "By store,Cash sales" in cash_csv.text
            assert "Branch KHR" in cash_csv.text
            assert "80.10" in cash_csv.text

            # An open bill is accrued per store and once in the total.
            accrual_bill = await client.post(
                "/api/v1/supplier-bills",
                headers=store1,
                json={"vendor_name": "Accrual Co", "category_id": rent, "invoice_number": "B-1", "issued_on": today, "due_on": today, "amount": "20.00"},
            )
            assert accrual_bill.status_code == 201, accrual_bill.text
            accrued_report = (await client.get(f"/api/v1/reports/consolidated/profit-loss?from_date={today}&to_date={today}", headers=headers)).json()
            assert Decimal(accrued_report["accrued_bills"]) == Decimal("20.00")
            assert Decimal(accrued_report["net_profit"]) == Decimal("9.60")
            accrual_row = next(row for row in accrued_report["per_store"] if row["store_name"] == "Main USD")
            assert Decimal(accrual_row["accrued_bills"]) == Decimal("20.00")
            assert Decimal(accrual_row["net_profit"]) == Decimal("20.00")

            scoped = await client.get(
                f"/api/v1/reports/consolidated/profit-loss?from_date={today}&to_date={today}",
                headers=headers,
                params=[("store_ids", ctx["store_id"])],
            )
            assert scoped.status_code == 200, scoped.text
            assert scoped.json()["stores_count"] == 1
            assert Decimal(scoped.json()["revenue"]) == Decimal("110.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
