"""Owner Z-report email on shift close."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.db import SessionLocal
from app.main import app
from app.models import EmailSend, TradeIn
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_shift_close_emails_owner_the_summary() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Shift Report Store", "Main", plan="starter", email_prefix="shift-report")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product_id = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Shift Latte", "sku": f"SR-{uuid.uuid4().hex[:8]}", "price": "4.50", "category_id": category_id, "opening_stock": 10},
                )
            ).json()["id"]
            opened = await client.post("/api/v1/shifts/open", headers=store_headers, json={"opening_float": 0})
            assert opened.status_code == 201, opened.text
            order = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text

            await client.patch(f"/api/v1/stores/{ctx['store_id']}", headers=headers, json={"preferences": {"notifications": {"shift_report": True}}})
            closed = await client.post(f"/api/v1/shifts/{opened.json()['id']}/close", headers=store_headers, json={"counted_cash": "4.50"})
            assert closed.status_code == 200, closed.text

            async with SessionLocal() as db:
                rows = (
                    await db.execute(
                        select(EmailSend).where(EmailSend.recipient_email == email, EmailSend.source == "store_note")
                    )
                ).scalars().all()
            reports = [row for row in rows if row.subject.startswith("Shift closed")]
            assert len(reports) == 1
            assert "<!DOCTYPE html>" in reports[0].body_html
            assert "Expected cash" in reports[0].body_html
    finally:
        if email:
            async with SessionLocal() as db:
                await db.execute(text("DELETE FROM email_sends WHERE recipient_email = :email"), {"email": email})
                await db.commit()
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_shift_expected_cash_subtracts_cash_expenses_and_buybacks() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Shift Cash Out Store", "Main", plan="starter", email_prefix="shift-cash-out")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product_id = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Shift Cash Out Item", "sku": f"SC-{uuid.uuid4().hex[:8]}", "price": "20.00", "category_id": category_id, "opening_stock": 10},
                )
            ).json()["id"]
            rent = next(
                row["id"]
                for row in (await client.get("/api/v1/expense-categories", headers=store_headers)).json()
                if row["name"] == "Rent"
            )
            today = date.today().isoformat()
            user_id = (await client.get("/api/v1/auth/me", headers=headers)).json()["id"]

            opened = await client.post("/api/v1/shifts/open", headers=store_headers, json={"opening_float": 100})
            assert opened.status_code == 201, opened.text
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            sale_total = Decimal(str(sale.json()["total"]))

            cash_expense = await client.post(
                "/api/v1/expenses",
                headers=store_headers,
                json={"spent_on": today, "amount": "5.00", "category_id": rent, "payment_method": "cash"},
            )
            assert cash_expense.status_code == 201, cash_expense.text
            # A KHQR expense did not leave the drawer.
            digital_expense = await client.post(
                "/api/v1/expenses",
                headers=store_headers,
                json={"spent_on": today, "amount": "7.00", "category_id": rent, "payment_method": "khqr"},
            )
            assert digital_expense.status_code == 201, digital_expense.text

            async with SessionLocal() as db:
                db.add(
                    TradeIn(
                        company_id=uuid.UUID(company_id),
                        store_id=uuid.UUID(ctx["store_id"]),
                        product_id=uuid.UUID(product_id),
                        serial_number=f"BUY-{uuid.uuid4().hex[:8]}",
                        assessed_value=Decimal("10.00"),
                        kind="buyback",
                        payout_method="cash",
                        status="accepted",
                        created_by=uuid.UUID(user_id),
                    )
                )
                await db.commit()

            expected = Decimal("100.00") + sale_total - Decimal("5.00") - Decimal("10.00")
            closed = await client.post(
                f"/api/v1/shifts/{opened.json()['id']}/close",
                headers=store_headers,
                json={"counted_cash": str(expected)},
            )
            assert closed.status_code == 200, closed.text
            body = closed.json()
            assert Decimal(body["cash_expenses"]) == Decimal("5.00")
            assert Decimal(body["cash_buybacks"]) == Decimal("10.00")
            assert Decimal(body["expected_cash"]) == expected
            assert Decimal(body["difference"]) == Decimal("0.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_shift_expected_cash_reconciles_a_full_cash_refund() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Shift Refund Store", "Main", plan="starter", email_prefix="shift-refund")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product_id = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Shift Refund Item", "sku": f"SR-{uuid.uuid4().hex[:8]}", "price": "4.50", "category_id": category_id, "opening_stock": 10},
                )
            ).json()["id"]
            opened = await client.post("/api/v1/shifts/open", headers=store_headers, json={"opening_float": 0})
            assert opened.status_code == 201, opened.text

            order = (await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"})).json()
            refund = await client.post(f"/api/v1/orders/{order['id']}/refund", headers=store_headers, json={"method": "cash", "items": [{"product_id": product_id, "quantity": 1}]})
            assert refund.status_code == 201, refund.text

            closed = await client.post(f"/api/v1/shifts/{opened.json()['id']}/close", headers=store_headers, json={"counted_cash": "0.00"})
            assert closed.status_code == 200, closed.text
            body = closed.json()
            # Cash in equals cash out: the drawer is back to the opening float.
            assert float(body["expected_cash"]) == 0.0
            assert float(body["difference"]) == 0.0
            # The (later refunded) sale still counts as gross sales.
            assert float(body["sales_total"]) == float(order["total"])
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
