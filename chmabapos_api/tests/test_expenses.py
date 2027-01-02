"""Expenses, recurring bills and the profit-and-loss statement."""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app
from app.services.expenses import next_occurrence, run_recurring_expenses
from tests.test_lifecycle import cleanup_company, register_and_setup


def _category_id(categories: list[dict], name: str) -> str:
    return next(row["id"] for row in categories if row["name"] == name)


@pytest.mark.asyncio
async def test_expenses_and_profit_loss() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Expense Store", "Main", plan="starter", email_prefix="expense-pl")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            today = date.today().isoformat()

            categories = (await client.get("/api/v1/expense-categories", headers=headers)).json()
            # The starter chart of accounts is seeded with the workspace.
            assert {"Rent", "Utilities", "Salaries & wages"} <= {row["name"] for row in categories}
            rent = _category_id(categories, "Rent")

            product = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={
                        "name": "P&L Item",
                        "sku": f"PL-{uuid.uuid4().hex[:8]}",
                        "price": "100.00",
                        "cost_price": "40.00",
                        "opening_stock": 5,
                    },
                )
            ).json()
            sale = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product["id"], "quantity": 2}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            created = await client.post(
                "/api/v1/expenses",
                headers=headers,
                json={
                    "spent_on": today,
                    "amount": "30.00",
                    "category_id": rent,
                    "payee": "Landlord",
                    "payment_method": "cash",
                    "note": "December rent",
                },
            )
            assert created.status_code == 201, created.text
            expense = created.json()
            assert expense["status"] == "posted"
            assert expense["store_id"] == ctx["store_id"]
            assert expense["currency_code"] == "USD"

            report = (await client.get("/api/v1/reports/profit-loss", headers=headers)).json()
            # Two 100.00 lines plus the store's 10% service tax, at a frozen
            # 40.00 cost, and one 30.00 bill.
            assert Decimal(report["gross_sales"]) == Decimal("220.00")
            assert Decimal(report["refunds"]) == Decimal("0.00")
            assert Decimal(report["net_revenue"]) == Decimal("220.00")
            assert Decimal(report["cost_of_goods"]) == Decimal("80.00")
            assert Decimal(report["gross_profit"]) == Decimal("140.00")
            assert Decimal(report["expenses_total"]) == Decimal("30.00")
            assert Decimal(report["net_profit"]) == Decimal("110.00")
            assert report["gross_margin_percent"] == 63.64
            assert report["net_margin_percent"] == 50.0
            assert report["previous"] is not None
            rent_row = next(row for row in report["by_category"] if row["category_name"] == "Rent")
            assert Decimal(rent_row["amount"]) == Decimal("30.00")
            assert sum(Decimal(point["net_profit"]) for point in report["series"]) == Decimal("110.00")

            # P&L cost of goods must agree with the margin report, which is the
            # other reader of the same frozen line cost.
            margin = (await client.get("/api/v1/reports/margin", headers=headers)).json()
            assert Decimal(margin["cost"]) == Decimal(report["cost_of_goods"])

            listing = (
                await client.get(f"/api/v1/expenses?from_date={today}&to_date={today}", headers=headers)
            ).json()
            assert Decimal(listing["summary"]["posted_total"]) == Decimal("30.00")
            assert listing["summary"]["posted_count"] == 1

            # A draft is saved but never reduces profit.
            draft = await client.post(
                "/api/v1/expenses",
                headers=headers,
                json={"spent_on": today, "amount": "15.00", "category_id": rent, "submit": False},
            )
            assert draft.status_code == 201, draft.text
            assert draft.json()["status"] == "draft"
            still = (await client.get("/api/v1/reports/profit-loss", headers=headers)).json()
            assert Decimal(still["expenses_total"]) == Decimal("30.00")
            draft_listing = (
                await client.get(f"/api/v1/expenses?from_date={today}&to_date={today}", headers=headers)
            ).json()
            assert Decimal(draft_listing["summary"]["draft_total"]) == Decimal("15.00")

            # Voiding removes it from the statement and stops its schedule.
            voided = await client.post(f"/api/v1/expenses/{expense['id']}/void", headers=headers)
            assert voided.status_code == 200, voided.text
            assert voided.json()["status"] == "void"
            after_void = (await client.get("/api/v1/reports/profit-loss", headers=headers)).json()
            assert Decimal(after_void["expenses_total"]) == Decimal("0.00")
            assert Decimal(after_void["net_profit"]) == Decimal("140.00")

            # A company-wide cost (explicit null) is included in the store view.
            shared = await client.post(
                "/api/v1/expenses",
                headers=headers,
                json={"spent_on": today, "amount": "20.00", "category_id": rent, "store_id": None},
            )
            assert shared.status_code == 201, shared.text
            assert shared.json()["store_id"] is None
            shared_report = (await client.get("/api/v1/reports/profit-loss", headers=headers)).json()
            assert Decimal(shared_report["expenses_total"]) == Decimal("20.00")
            assert Decimal(shared_report["net_profit"]) == Decimal("120.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_expense_approval_and_recurring_bills() -> None:
    company_id = None
    email = None
    manager_email = f"expense-manager-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Expense Approval Store", "Main", plan="starter", email_prefix="expense-ap")
            email, company_id = ctx["email"], ctx["company_id"]
            owner_headers = ctx["store_headers"]
            today = date.today().isoformat()
            rent = _category_id((await client.get("/api/v1/expense-categories", headers=owner_headers)).json(), "Rent")

            policy = await client.put(
                "/api/v1/approval-policy",
                headers=owner_headers,
                json={
                    "enabled": True,
                    "maker_checker": True,
                    "expiry_minutes": 60,
                    "notify_in_app": True,
                    "notify_telegram": False,
                    "rules": {"expense": {"mode": "approval", "threshold": "0", "approvers": ["owner", "manager"]}},
                },
            )
            assert policy.status_code == 200, policy.text

            invite = await client.post(
                "/api/v1/team/invitations",
                headers=owner_headers,
                json={"email": manager_email, "role": "manager", "store_ids": [ctx["store_id"]]},
            )
            assert invite.status_code == 201, invite.text
            accepted = await client.post(
                "/api/v1/team/invitations/accept",
                json={"token": invite.json()["dev_invitation_token"], "full_name": "Expense Manager", "password": "strong-password"},
            )
            assert accepted.status_code == 200, accepted.text
            manager_headers = {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": ctx["store_id"]}

            pending = await client.post(
                "/api/v1/expenses",
                headers=manager_headers,
                json={"spent_on": today, "amount": "500.00", "category_id": rent, "payee": "Big Bill"},
            )
            assert pending.status_code == 201, pending.text
            pending_expense = pending.json()
            assert pending_expense["status"] == "pending"
            assert pending_expense["approval_request_id"]

            # Nothing is deducted until an owner approves it.
            not_yet = (await client.get("/api/v1/reports/profit-loss", headers=owner_headers)).json()
            assert Decimal(not_yet["expenses_total"]) == Decimal("0.00")

            requests = (await client.get("/api/v1/approvals", headers=owner_headers)).json()
            request = next(row for row in requests if row["action"] == "expense" and row["payload"]["expense_id"] == pending_expense["id"])
            approved = await client.post(f"/api/v1/approvals/{request['id']}/approve", headers=owner_headers, json={"reason": "checked"})
            assert approved.status_code == 200, approved.text
            posted = (await client.get(f"/api/v1/expenses/{pending_expense['id']}", headers=owner_headers)).json()
            assert posted["status"] == "posted"
            now = (await client.get("/api/v1/reports/profit-loss", headers=owner_headers)).json()
            assert Decimal(now["expenses_total"]) == Decimal("500.00")

            # Rejection keeps the row as rejected and out of the statement.
            rejected_expense = await client.post(
                "/api/v1/expenses",
                headers=manager_headers,
                json={"spent_on": today, "amount": "25.00", "category_id": rent, "payee": "Doubtful Bill"},
            )
            assert rejected_expense.status_code == 201, rejected_expense.text
            pending_requests = (await client.get("/api/v1/approvals", headers=owner_headers)).json()
            second = next(row for row in pending_requests if row["payload"].get("expense_id") == rejected_expense.json()["id"])
            rejected = await client.post(f"/api/v1/approvals/{second['id']}/reject", headers=owner_headers, json={"reason": "not ours"})
            assert rejected.status_code == 200, rejected.text
            refused = (await client.get(f"/api/v1/expenses/{rejected_expense.json()['id']}", headers=owner_headers)).json()
            assert refused["status"] == "rejected"

            # Recurring: a due bill is cloned once, then the schedule advances.
            # Keep the end date ahead of today so the due-row check stays valid.
            recurring = await client.post(
                "/api/v1/expenses",
                headers=owner_headers,
                json={"spent_on": "2026-01-15", "amount": "40.00", "category_id": rent, "recurrence": "monthly", "recurrence_end_on": (date.today() + timedelta(days=365)).isoformat()},
            )
            assert recurring.status_code == 201, recurring.text
            assert recurring.json()["next_due_on"] == "2026-02-15"
            assert next_occurrence(date(2026, 1, 31), "monthly") == date(2026, 2, 28)

            async with SessionLocal() as db:
                await db.execute(
                    text("UPDATE expenses SET next_due_on = :due WHERE id = :id"),
                    {"due": datetime.now(timezone.utc).date(), "id": recurring.json()["id"]},
                )
                await db.commit()
                first = await run_recurring_expenses(db)
                second_run = await run_recurring_expenses(db)
            assert first["created"] == 1
            assert second_run["created"] == 0
            async with SessionLocal() as db:
                clones = (
                    await db.execute(
                        text("SELECT count(*) FROM expenses WHERE source_expense_id = :id"),
                        {"id": recurring.json()["id"]},
                    )
                ).scalar_one()
            assert clones == 1
    finally:
        if company_id:
            await cleanup_company(company_id, [email, manager_email] if email else [manager_email])
