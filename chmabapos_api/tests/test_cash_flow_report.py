"""Cash in and cash out, with non-cash money deliberately excluded."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import SessionLocal
from app.main import app
from app.models import TradeIn
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_cash_flow_counts_only_cash_movements() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cash Flow Store", "Main", plan="starter", email_prefix="cash-flow")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            today = date.today().isoformat()
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Cash Flow Item", "sku": f"CF-{uuid.uuid4().hex[:8]}", "price": "110.00", "category_id": category_id, "opening_stock": 20},
                )
            ).json()
            rent = next(
                row["id"]
                for row in (await client.get("/api/v1/expense-categories", headers=store_headers)).json()
                if row["name"] == "Rent"
            )
            user_id = (await client.get("/api/v1/auth/me", headers=headers)).json()["id"]

            cash_sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 2}], "payment_method": "cash"},
            )
            assert cash_sale.status_code == 201, cash_sale.text
            cash_total = Decimal(str(cash_sale.json()["total"]))
            refunded_sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert refunded_sale.status_code == 201, refunded_sale.text
            refunded_total = Decimal(str(refunded_sale.json()["total"]))
            detail = (await client.get(f"/api/v1/orders/{refunded_sale.json()['id']}", headers=store_headers)).json()
            item = detail["items"][0]
            refund = await client.post(
                f"/api/v1/orders/{refunded_sale.json()['id']}/refund",
                headers=store_headers,
                json={"method": "cash", "items": [{"product_id": item["product_id"], "order_item_id": item["id"], "quantity": 1}]},
            )
            assert refund.status_code == 201, refund.text

            cash_expense = await client.post(
                "/api/v1/expenses",
                headers=store_headers,
                json={"spent_on": today, "amount": "15.00", "category_id": rent, "payment_method": "cash"},
            )
            assert cash_expense.status_code == 201, cash_expense.text
            digital_expense = await client.post(
                "/api/v1/expenses",
                headers=store_headers,
                json={"spent_on": today, "amount": "9.00", "category_id": rent, "payment_method": "khqr"},
            )
            assert digital_expense.status_code == 201, digital_expense.text

            async with SessionLocal() as db:
                db.add(
                    TradeIn(
                        company_id=uuid.UUID(company_id),
                        store_id=uuid.UUID(ctx["store_id"]),
                        product_id=uuid.UUID(product["id"]),
                        serial_number=f"CF-{uuid.uuid4().hex[:8]}",
                        assessed_value=Decimal("25.00"),
                        kind="buyback",
                        payout_method="cash",
                        status="accepted",
                        created_by=uuid.UUID(user_id),
                    )
                )
                await db.commit()

            report = (await client.get("/api/v1/reports/cash-flow", headers=store_headers)).json()
            # Both cash sales count in, including the one later refunded; the refund
            # is its own cash-out line. The KHQR expense is absent.
            assert Decimal(report["cash_sales"]) == cash_total + refunded_total
            assert Decimal(report["cash_refunds"]) == refunded_total
            assert Decimal(report["cash_expenses"]) == Decimal("15.00")
            assert Decimal(report["cash_buybacks"]) == Decimal("25.00")
            assert Decimal(report["cash_in"]) == cash_total + refunded_total
            assert Decimal(report["cash_out"]) == refunded_total + Decimal("40.00")
            assert Decimal(report["net_cash"]) == cash_total - Decimal("40.00")
            assert report["previous"] is not None
            assert sum(Decimal(point["net_cash"]) for point in report["series"]) == Decimal(report["net_cash"])
            assert len(report["series"]) >= 1
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
