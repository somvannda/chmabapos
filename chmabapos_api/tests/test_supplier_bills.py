"""Vendor bills: due/overdue tracking and paying a bill into the expense ledger."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


def _category(categories: list[dict], name: str) -> str:
    return next(row["id"] for row in categories if row["name"] == name)


@pytest.mark.asyncio
async def test_paid_bill_moves_from_accrual_to_expense_in_its_period() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Accrual Store", "Main", plan="starter", email_prefix="accrual")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            today = date.today()
            issued = today - timedelta(days=5)
            due = today + timedelta(days=10)
            rent = _category((await client.get("/api/v1/expense-categories", headers=store_headers)).json(), "Rent")

            bill = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={
                    "vendor_name": "Accrual Vendor",
                    "category_id": rent,
                    "invoice_number": "ACC-1",
                    "issued_on": issued.isoformat(),
                    "due_on": due.isoformat(),
                    "amount": "80.00",
                },
            )
            assert bill.status_code == 201, bill.text

            issued_pnl = (await client.get(f"/api/v1/reports/profit-loss?from_date={issued.isoformat()}&to_date={issued.isoformat()}", headers=store_headers)).json()
            assert Decimal(issued_pnl["accrued_bills"]) == Decimal("80.00")
            assert Decimal(issued_pnl["expenses_total"]) == Decimal("0.00")
            assert Decimal(issued_pnl["net_profit"]) == Decimal("-80.00")
            today_pnl = (await client.get(f"/api/v1/reports/profit-loss?from_date={today.isoformat()}&to_date={today.isoformat()}", headers=store_headers)).json()
            assert Decimal(today_pnl["accrued_bills"]) == Decimal("0.00")

            paid = await client.post(
                f"/api/v1/supplier-bills/{bill.json()['id']}/pay",
                headers=store_headers,
                json={"paid_on": today.isoformat(), "payment_method": "cash"},
            )
            assert paid.status_code == 200, paid.text
            expenses = (await client.get(f"/api/v1/expenses?from_date={issued.isoformat()}&to_date={issued.isoformat()}", headers=store_headers)).json()["items"]
            assert expenses[0]["spent_on"] == issued.isoformat()

            # The expense replaces the accrual in the issue period; the cost is not counted twice.
            issued_after = (await client.get(f"/api/v1/reports/profit-loss?from_date={issued.isoformat()}&to_date={issued.isoformat()}", headers=store_headers)).json()
            assert Decimal(issued_after["accrued_bills"]) == Decimal("0.00")
            assert issued_after["accrued_bill_count"] == 0
            assert Decimal(issued_after["expenses_total"]) == Decimal("80.00")
            assert Decimal(issued_after["net_profit"]) == Decimal("-80.00")

            # Cash moved on the payment day, not the issue day.
            issued_cash = (await client.get(f"/api/v1/reports/cash-flow?from_date={issued.isoformat()}&to_date={issued.isoformat()}", headers=store_headers)).json()
            assert Decimal(issued_cash["cash_expenses"]) == Decimal("0.00")
            today_cash = (await client.get(f"/api/v1/reports/cash-flow?from_date={today.isoformat()}&to_date={today.isoformat()}", headers=store_headers)).json()
            assert Decimal(today_cash["cash_expenses"]) == Decimal("80.00")
            assert Decimal(today_cash["net_cash"]) == Decimal("-80.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_supplier_bill_lifecycle_and_bills_due_report() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Bills Store", "Main", plan="starter", email_prefix="bills")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            today = date.today()
            today_iso = today.isoformat()
            rent = _category((await client.get("/api/v1/expense-categories", headers=store_headers)).json(), "Rent")
            supplier = (
                await client.post("/api/v1/suppliers", headers=store_headers, json={"name": "Paper Co", "phone": "012345"})
            ).json()

            created = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={
                    "supplier_id": supplier["id"],
                    "category_id": rent,
                    "invoice_number": "INV-1",
                    "issued_on": today_iso,
                    "due_on": (today + timedelta(days=15)).isoformat(),
                    "amount": "100.00",
                    "tax_amount": "10.00",
                    "notes": "Monthly stationery",
                },
            )
            assert created.status_code == 201, created.text
            bill = created.json()
            assert bill["status"] == "open"
            assert bill["vendor_name"] == "Paper Co"
            assert bill["category_name"] == "Rent"
            assert bill["is_overdue"] is False

            # An open bill is accrued in the period it was issued, before any cash moves.
            before_pay = (await client.get(f"/api/v1/reports/profit-loss?from_date={today_iso}&to_date={today_iso}", headers=store_headers)).json()
            assert Decimal(before_pay["accrued_bills"]) == Decimal("100.00")
            assert before_pay["accrued_bill_count"] == 1
            assert Decimal(before_pay["expenses_total"]) == Decimal("0.00")
            assert Decimal(before_pay["net_profit"]) == Decimal("-100.00")

            report = (await client.get(f"/api/v1/reports/bills-due?as_of_date={today_iso}", headers=store_headers)).json()
            assert Decimal(report["total_open"]) == Decimal("100.00")
            assert report["open_count"] == 1
            assert Decimal(report["total_overdue"]) == Decimal("0.00")
            assert Decimal(report["total_due_soon"]) == Decimal("100.00")
            assert report["due_soon_count"] == 1
            assert report["aging"][0]["label"] == "Current"
            assert Decimal(report["aging"][0]["amount"]) == Decimal("100.00")
            assert report["by_vendor"][0]["vendor_name"] == "Paper Co"

            paid = await client.post(
                f"/api/v1/supplier-bills/{bill['id']}/pay",
                headers=store_headers,
                json={"paid_on": today_iso, "payment_method": "cash"},
            )
            assert paid.status_code == 200, paid.text
            paid_bill = paid.json()
            assert paid_bill["status"] == "paid"
            assert paid_bill["expense_id"]
            assert paid_bill["paid_on"] == today_iso
            assert paid_bill["payment_method"] == "cash"

            # Before payment the open bill was accrued in P&L; after payment the
            # expense replaces it in the same period, so the net cost is counted once.
            pnl = (await client.get(f"/api/v1/reports/profit-loss?from_date={today_iso}&to_date={today_iso}", headers=store_headers)).json()
            assert Decimal(pnl["expenses_total"]) == Decimal("100.00")
            assert Decimal(pnl["accrued_bills"]) == Decimal("0.00")
            assert pnl["accrued_bill_count"] == 0
            assert Decimal(pnl["net_profit"]) == Decimal("-100.00")

            # Paying a bill records one posted expense with the bill's details.
            expenses = (await client.get(f"/api/v1/expenses?from_date={today_iso}&to_date={today_iso}", headers=store_headers)).json()["items"]
            assert len(expenses) == 1
            expense = expenses[0]
            assert expense["id"] == paid_bill["expense_id"]
            assert expense["status"] == "posted"
            assert expense["payee"] == "Paper Co"
            assert expense["amount"] == "100.00"
            assert expense["tax_amount"] == "10.00"
            assert expense["spent_on"] == today_iso
            assert expense["category_name"] == "Rent"
            assert expense["reference"] == "INV-1"

            # The cost reaches profit and loss and the cash statement once.
            pnl = (await client.get(f"/api/v1/reports/profit-loss?from_date={today_iso}&to_date={today_iso}", headers=store_headers)).json()
            assert Decimal(pnl["expenses_total"]) == Decimal("100.00")
            cash = (await client.get(f"/api/v1/reports/cash-flow?from_date={today_iso}&to_date={today_iso}", headers=store_headers)).json()
            assert Decimal(cash["cash_expenses"]) == Decimal("100.00")

            # A paid bill cannot be paid, edited or voided again.
            assert (await client.post(f"/api/v1/supplier-bills/{bill['id']}/pay", headers=store_headers, json={"paid_on": today_iso})).status_code == 409
            assert (await client.patch(f"/api/v1/supplier-bills/{bill['id']}", headers=store_headers, json={"amount": "99.00"})).status_code == 409
            assert (await client.post(f"/api/v1/supplier-bills/{bill['id']}/void", headers=store_headers)).status_code == 409

            # An overdue bill lands in the 1-30 day aging bucket.
            overdue = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={
                    "vendor_name": "Late Vendor, Ltd",
                    "category_id": rent,
                    "invoice_number": "INV-2",
                    "issued_on": (today - timedelta(days=40)).isoformat(),
                    "due_on": (today - timedelta(days=10)).isoformat(),
                    "amount": "50.00",
                },
            )
            assert overdue.status_code == 201, overdue.text
            overdue_report = (await client.get(f"/api/v1/reports/bills-due?as_of_date={today_iso}", headers=store_headers)).json()
            assert Decimal(overdue_report["total_open"]) == Decimal("50.00")
            assert Decimal(overdue_report["total_overdue"]) == Decimal("50.00")
            assert overdue_report["overdue_count"] == 1
            assert overdue_report["bills"][0]["vendor_name"] == "Late Vendor, Ltd"
            assert overdue_report["bills"][0]["days_overdue"] == 10
            assert overdue_report["bills"][0]["is_overdue"] is True
            buckets = {row["label"]: row for row in overdue_report["aging"]}
            assert Decimal(buckets["1-30 days"]["amount"]) == Decimal("50.00")
            assert buckets["1-30 days"]["count"] == 1

            dues_csv = await client.get(f"/api/v1/reports/bills-due.csv?as_of_date={today_iso}", headers=store_headers)
            assert dues_csv.status_code == 200, dues_csv.text
            assert dues_csv.headers["content-type"].startswith("text/csv")
            csv_text = dues_csv.text
            assert "Chmaba bills due" in csv_text
            assert "Aging,Amount,Count" in csv_text
            assert "1-30 days" in csv_text
            assert '"Late Vendor, Ltd"' in csv_text
            assert "overdue" in csv_text

            # Voiding removes an open bill from the due report; editing works while open.
            edited = await client.patch(f"/api/v1/supplier-bills/{overdue.json()['id']}", headers=store_headers, json={"amount": "55.00"})
            assert edited.status_code == 200, edited.text
            assert edited.json()["amount"] == "55.00"
            voided = await client.post(f"/api/v1/supplier-bills/{overdue.json()['id']}/void", headers=store_headers)
            assert voided.status_code == 200, voided.text
            assert voided.json()["status"] == "void"
            assert Decimal((await client.get(f"/api/v1/reports/bills-due?as_of_date={today_iso}", headers=store_headers)).json()["total_open"]) == Decimal("0.00")

            # Validation: dates, tax and unknown suppliers.
            bad_dates = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={"vendor_name": "X", "category_id": rent, "invoice_number": "X1", "issued_on": today_iso, "due_on": (today - timedelta(days=1)).isoformat(), "amount": "10.00"},
            )
            assert bad_dates.status_code == 422
            bad_tax = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={"vendor_name": "X", "category_id": rent, "invoice_number": "X2", "issued_on": today_iso, "due_on": today_iso, "amount": "10.00", "tax_amount": "11.00"},
            )
            assert bad_tax.status_code == 422
            missing_vendor = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={"category_id": rent, "invoice_number": "X3", "issued_on": today_iso, "due_on": today_iso, "amount": "10.00"},
            )
            assert missing_vendor.status_code == 400
            unknown_supplier = await client.post(
                "/api/v1/supplier-bills",
                headers=store_headers,
                json={"supplier_id": str(uuid.uuid4()), "category_id": rent, "invoice_number": "X4", "issued_on": today_iso, "due_on": today_iso, "amount": "10.00"},
            )
            assert unknown_supplier.status_code == 400
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
