"""Allocating a company-wide expense across stores by percentage."""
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
async def test_company_wide_expense_allocated_by_percentage() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Allocation Store", "Main", plan="pro", email_prefix="alloc")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["headers"]
            store1_id = ctx["store_id"]
            store1 = ctx["store_headers"]
            second = await client.post(
                "/api/v1/stores",
                headers=headers,
                json={"name": "Branch", "currency_code": "USD", "timezone": "Asia/Phnom_Penh"},
            )
            assert second.status_code == 201, second.text
            store2_id = second.json()["id"]
            store2 = {**headers, "X-Store-ID": store2_id}
            today = date.today().isoformat()
            month = today[:7]
            rent = _category((await client.get("/api/v1/expense-categories", headers=store1)).json(), "Rent")

            created = await client.post(
                "/api/v1/expenses",
                headers=store1,
                json={
                    "spent_on": today,
                    "amount": "100.00",
                    "category_id": rent,
                    "store_id": None,
                    "allocations": [
                        {"store_id": store1_id, "percent": "60.00"},
                        {"store_id": store2_id, "percent": "40.00"},
                    ],
                },
            )
            assert created.status_code == 201, created.text
            expense = created.json()
            assert expense["store_id"] is None
            assert {row["store_id"]: row["percent"] for row in expense["allocations"]} == {store1_id: "60.00", store2_id: "40.00"}
            assert next(row["store_name"] for row in expense["allocations"] if row["store_id"] == store2_id) == "Branch"

            pnl1 = (await client.get(f"/api/v1/reports/profit-loss?from_date={today}&to_date={today}", headers=store1)).json()
            pnl2 = (await client.get(f"/api/v1/reports/profit-loss?from_date={today}&to_date={today}", headers=store2)).json()
            assert Decimal(pnl1["expenses_total"]) == Decimal("60.00")
            assert Decimal(pnl2["expenses_total"]) == Decimal("40.00")
            assert Decimal(pnl1["net_profit"]) == Decimal("-60.00")
            assert Decimal(pnl2["net_profit"]) == Decimal("-40.00")
            assert Decimal(pnl1["by_category"][0]["amount"]) == Decimal("60.00")

            # Budget actuals follow the same share.
            for headers_for_store, budget, actual in ((store1, "100.00", "60.00"), (store2, "100.00", "40.00")):
                saved = await client.put(
                    "/api/v1/expense-budgets",
                    headers=headers_for_store,
                    json={"month": month, "items": [{"category_id": rent, "amount": budget}]},
                )
                assert saved.status_code == 200, saved.text
                report = (await client.get(f"/api/v1/expense-budgets?month={month}", headers=headers_for_store)).json()
                rent_row = next(row for row in report["rows"] if row["category_name"] == "Rent")
                assert Decimal(rent_row["actual"]) == Decimal(actual)

            # The consolidated statement counts the shared cost once.
            consolidated = (await client.get(f"/api/v1/reports/consolidated/profit-loss?from_date={today}&to_date={today}", headers=headers)).json()
            assert Decimal(consolidated["company_expenses"]) == Decimal("100.00")
            assert Decimal(consolidated["expenses_total"]) == Decimal("100.00")
            assert Decimal(consolidated["net_profit"]) == Decimal("-100.00")
            assert all(Decimal(row["expenses"]) == Decimal("0.00") for row in consolidated["per_store"])

            # Allocations on a posted expense are immutable like its amount: correct it
            # by voiding and recording the replacement.
            assert (
                await client.patch(
                    f"/api/v1/expenses/{expense['id']}",
                    headers=store1,
                    json={"allocations": [{"store_id": store1_id, "percent": "100.00"}]},
                )
            ).status_code == 409
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_allocation_validation() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Allocation Guard", "Main", plan="pro", email_prefix="alloc-guard")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["headers"]
            store_id = ctx["store_id"]
            today = date.today().isoformat()
            rent = _category((await client.get("/api/v1/expense-categories", headers=headers)).json(), "Rent")

            def payload(**overrides):
                body = {"spent_on": today, "amount": "100.00", "category_id": rent, "store_id": None}
                body.update(overrides)
                return body

            # A store-scoped expense cannot carry a split.
            store_scoped = await client.post(
                "/api/v1/expenses",
                headers=headers,
                json=payload(store_id=store_id, allocations=[{"store_id": store_id, "percent": "100.00"}]),
            )
            assert store_scoped.status_code == 400
            assert (await client.post("/api/v1/expenses", headers=headers, json=payload(allocations=[{"store_id": store_id, "percent": "90.00"}]))).status_code == 400
            assert (await client.post("/api/v1/expenses", headers=headers, json=payload(allocations=[{"store_id": store_id, "percent": "50"}, {"store_id": store_id, "percent": "50"}]))).status_code == 400
            assert (await client.post("/api/v1/expenses", headers=headers, json=payload(allocations=[{"store_id": str(uuid.uuid4()), "percent": "100.00"}]))).status_code == 400

            # A draft can be re-allocated or cleared before it is posted.
            draft = await client.post(
                "/api/v1/expenses",
                headers=headers,
                json=payload(allocations=[{"store_id": store_id, "percent": "100.00"}], submit=False),
            )
            assert draft.status_code == 201, draft.text
            assert draft.json()["status"] == "draft"
            cleared = await client.patch(f"/api/v1/expenses/{draft.json()['id']}", headers=headers, json={"allocations": []})
            assert cleared.status_code == 200, cleared.text
            assert cleared.json()["allocations"] == []
            reallocated = await client.patch(
                f"/api/v1/expenses/{draft.json()['id']}",
                headers=headers,
                json={"allocations": [{"store_id": store_id, "percent": "100.00"}]},
            )
            assert reallocated.status_code == 200, reallocated.text
            assert len(reallocated.json()["allocations"]) == 1
            bad_update = await client.patch(
                f"/api/v1/expenses/{draft.json()['id']}",
                headers=headers,
                json={"allocations": [{"store_id": store_id, "percent": "90.00"}]},
            )
            assert bad_update.status_code == 400

            ok = await client.post("/api/v1/expenses", headers=headers, json=payload(allocations=[{"store_id": store_id, "percent": "100.00"}]))
            assert ok.status_code == 201, ok.text
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
