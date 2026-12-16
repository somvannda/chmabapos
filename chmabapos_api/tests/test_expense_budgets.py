"""Monthly expense budgets compared with the posted ledger."""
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
async def test_budget_compares_plan_with_posted_spend() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Budget Store", "Main", plan="starter", email_prefix="budget")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            today = date.today().isoformat()
            month = today[:7]
            categories = (await client.get("/api/v1/expense-categories", headers=headers)).json()
            rent = _category(categories, "Rent")
            utilities = _category(categories, "Utilities")
            supplies = _category(categories, "Supplies")

            empty = (await client.get(f"/api/v1/expense-budgets?month={month}", headers=headers)).json()
            assert empty["month"] == month
            assert Decimal(empty["total_budget"]) == Decimal("0.00")
            assert any(row["category_name"] == "Rent" and row["amount"] == "0.00" for row in empty["rows"])

            saved = await client.put(
                "/api/v1/expense-budgets",
                headers=headers,
                json={
                    "month": month,
                    "items": [
                        {"category_id": rent, "amount": "300.00"},
                        {"category_id": utilities, "amount": "100.00"},
                    ],
                },
            )
            assert saved.status_code == 200, saved.text
            body = saved.json()
            assert Decimal(body["total_budget"]) == Decimal("400.00")

            # Rent is store-level, utilities overspends, supplies has no budget,
            # and the last cost is company-wide so it must land in the same view.
            for payload in (
                {"spent_on": today, "amount": "120.00", "category_id": rent},
                {"spent_on": today, "amount": "130.00", "category_id": utilities},
                {"spent_on": today, "amount": "40.00", "category_id": supplies},
                {"spent_on": today, "amount": "10.00", "category_id": rent, "store_id": None},
            ):
                created = await client.post("/api/v1/expenses", headers=headers, json=payload)
                assert created.status_code == 201, created.text

            report = (await client.get(f"/api/v1/expense-budgets?month={month}", headers=headers)).json()
            rows = {row["category_name"]: row for row in report["rows"]}
            assert Decimal(rows["Rent"]["amount"]) == Decimal("300.00")
            assert Decimal(rows["Rent"]["actual"]) == Decimal("130.00")  # 120 store + 10 shared
            assert Decimal(rows["Rent"]["variance"]) == Decimal("170.00")
            assert rows["Rent"]["over_budget"] is False
            assert Decimal(rows["Utilities"]["actual"]) == Decimal("130.00")
            assert Decimal(rows["Utilities"]["variance"]) == Decimal("-30.00")
            assert rows["Utilities"]["over_budget"] is True
            assert rows["Utilities"]["variance_percent"] == 130.0
            assert Decimal(rows["Supplies"]["amount"]) == Decimal("0.00")
            assert Decimal(rows["Supplies"]["actual"]) == Decimal("40.00")
            assert Decimal(report["total_budget"]) == Decimal("400.00")
            assert Decimal(report["total_actual"]) == Decimal("300.00")
            assert Decimal(report["unallocated_actual"]) == Decimal("40.00")
            assert report["over_budget"] is True

            budget_csv = await client.get(f"/api/v1/reports/expense-budget.csv?month={month}", headers=headers)
            assert budget_csv.status_code == 200, budget_csv.text
            assert budget_csv.headers["content-type"].startswith("text/csv")
            assert "Chmaba budget vs actual" in budget_csv.text
            assert "Category,Budget,Actual,Variance" in budget_csv.text
            assert "Rent,300.00,130.00,170.00" in budget_csv.text
            assert "Utilities,100.00,130.00,-30.00" in budget_csv.text
            assert "Over budget,yes" in budget_csv.text

            # Zero removes the plan, leaving the spend as unallocated.
            cleared = await client.put(
                "/api/v1/expense-budgets",
                headers=headers,
                json={"month": month, "items": [{"category_id": rent, "amount": "0"}]},
            )
            assert cleared.status_code == 200, cleared.text
            after = (await client.get(f"/api/v1/expense-budgets?month={month}", headers=headers)).json()
            after_rows = {row["category_name"]: row for row in after["rows"]}
            assert Decimal(after_rows["Rent"]["amount"]) == Decimal("0.00")
            assert Decimal(after["total_budget"]) == Decimal("100.00")
            assert Decimal(after["unallocated_actual"]) == Decimal("170.00")

            assert (await client.get("/api/v1/expense-budgets?month=2026-13", headers=headers)).status_code == 400
            unknown = await client.put(
                "/api/v1/expense-budgets",
                headers=headers,
                json={"month": month, "items": [{"category_id": str(uuid.uuid4()), "amount": "5.00"}]},
            )
            assert unknown.status_code == 400
            duplicate = await client.put(
                "/api/v1/expense-budgets",
                headers=headers,
                json={"month": month, "items": [{"category_id": rent, "amount": "5"}, {"category_id": rent, "amount": "6"}]},
            )
            assert duplicate.status_code == 400
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_budget_is_owner_or_manager_only() -> None:
    company_id = None
    email = None
    cashier_email = f"budget-cashier-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Budget Guard Store", "Main", plan="starter", email_prefix="budget-guard")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            invite = await client.post(
                "/api/v1/team/invitations",
                headers=headers,
                json={"email": cashier_email, "role": "cashier", "store_ids": [ctx["store_id"]]},
            )
            assert invite.status_code == 201, invite.text
            accepted = await client.post(
                "/api/v1/team/invitations/accept",
                json={"token": invite.json()["dev_invitation_token"], "full_name": "Budget Cashier", "password": "strong-password"},
            )
            assert accepted.status_code == 200, accepted.text
            cashier = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}
            assert (await client.get("/api/v1/expense-budgets", headers=cashier)).status_code == 403
            assert (await client.put("/api/v1/expense-budgets", headers=cashier, json={"month": date.today().isoformat()[:7], "items": []})).status_code == 403
    finally:
        if company_id:
            await cleanup_company(company_id, [email, cashier_email] if email else [cashier_email])
