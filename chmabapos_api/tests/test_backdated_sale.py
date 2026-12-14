"""A sale can carry the day it happened, not the day it was keyed in.

The till was offline (or the shop was closed), so yesterday's cash is being
entered today. The sale must report in yesterday's period, while the drawer that
actually took the cash still reconciles today.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


def _day(days_ago: int) -> str:
    return (datetime.now(timezone.utc).date() - timedelta(days=days_ago)).isoformat()


async def _product(client, store_headers) -> dict:
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Backdate Item {uuid.uuid4().hex[:6]}", "sku": f"BD-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _sell(client, store_headers, product: dict, **extra):
    return await client.post(
        "/api/v1/orders",
        headers=store_headers,
        json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash", **extra},
    )


@pytest.mark.asyncio
async def test_backdated_sale_reports_on_its_date_and_reconciles_to_the_current_drawer() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Backdate Store", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            product = await _product(client, store_headers)
            opened = await client.post("/api/v1/shifts/open", headers=store_headers, json={"opening_float": "100.00"})
            assert opened.status_code == 201, opened.text

            yesterday = _day(1)
            sold = await _sell(client, store_headers, product, sale_date=yesterday, backdate_reason="Till was offline")
            assert sold.status_code == 201, sold.text
            order = sold.json()
            assert order["status"] == "paid"

            paid_at = datetime.fromisoformat(order["paid_at"].replace("Z", "+00:00"))
            recorded_at = datetime.fromisoformat(order["recorded_at"].replace("Z", "+00:00"))
            assert recorded_at > paid_at + timedelta(hours=12)
            assert abs((datetime.now(timezone.utc) - recorded_at).total_seconds()) < 120

            # Revenue belongs to yesterday ...
            previous = await client.get("/api/v1/reports/summary", headers=store_headers, params={"from_date": yesterday, "to_date": yesterday})
            assert previous.status_code == 200, previous.text
            assert previous.json()["transactions"] == 1
            assert Decimal(str(previous.json()["gross_sales"])) == Decimal(str(order["subtotal"]))

            # ... and not to today.
            today = _day(0)
            current = await client.get("/api/v1/reports/summary", headers=store_headers, params={"from_date": today, "to_date": today})
            assert current.status_code == 200, current.text
            assert current.json()["transactions"] == 0

            # The cash, however, is in this drawer.
            live = await client.get("/api/v1/shifts/open", headers=store_headers)
            assert live.status_code == 200, live.text
            shift = live.json()
            assert shift["orders_count"] == 1
            assert Decimal(str(shift["sales_total"])) == Decimal(str(order["total"]))
            assert Decimal(str(shift["expected_cash"])) == Decimal("100.00") + Decimal(str(order["total"]))

            counted = (Decimal("100.00") + Decimal(str(order["total"]))).quantize(Decimal("0.01"))
            closed = await client.post(f"/api/v1/shifts/{shift['id']}/close", headers=store_headers, json={"counted_cash": str(counted)})
            assert closed.status_code == 200, closed.text
            assert Decimal(str(closed.json()["difference"])) == Decimal("0.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_backdated_sale_guards() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Backdate Guards", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            product = await _product(client, store_headers)

            no_reason = await _sell(client, store_headers, product, sale_date=_day(1))
            assert no_reason.status_code == 400, no_reason.text
            assert "reason" in no_reason.json()["detail"].lower()

            future = await _sell(client, store_headers, product, sale_date=_day(-1), backdate_reason="typo")
            assert future.status_code == 400, future.text
            assert "future" in future.json()["detail"].lower()

            too_old = await _sell(client, store_headers, product, sale_date=_day(4), backdate_reason="late entry")
            assert too_old.status_code == 400, too_old.text
            assert "3 days" in too_old.json()["detail"]

            # A QR sale settles when the provider says so, so it cannot be dated
            # by hand; the guard fires before any provider call.
            qr = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "khqr", "sale_date": _day(1), "backdate_reason": "offline"},
            )
            assert qr.status_code == 400, qr.text
            assert "paid in full now" in qr.json()["detail"].lower()

            # Nothing above created a sale or moved stock.
            today = _day(0)
            summary = await client.get("/api/v1/reports/summary", headers=store_headers, params={"from_date": today, "to_date": today})
            assert summary.json()["transactions"] == 0
            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == product["id"])["on_hand"])) == Decimal("5")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_backdated_sale_anchors_the_serial_warranty_on_the_sale_date() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Backdate Serial", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"Backdate Serial {uuid.uuid4().hex[:6]}", "sku": f"BS-{uuid.uuid4().hex[:8]}", "price": "800.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
                )
            ).json()
            serial_number = f"SN-{uuid.uuid4().hex[:10]}"
            added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": serial_number, "customer_warranty_months": 12}]})
            assert added.status_code == 201, added.text

            yesterday = _day(1)
            sold = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash", "sale_date": yesterday, "backdate_reason": "offline"},
            )
            assert sold.status_code == 201, sold.text

            serial = next(row for row in (await client.get(f"/api/v1/products/{product['id']}/serials", headers=store_headers)).json() if row["serial_number"] == serial_number)
            assert serial["status"] == "sold"
            # The warranty clock starts on the real sale date, not on today.
            sold_at = datetime.fromisoformat(serial["sold_at"].replace("Z", "+00:00"))
            assert sold_at < datetime.now(timezone.utc) - timedelta(hours=12)
            assert serial["customer_warranty_until"] is not None
    finally:
        await cleanup_company(company_id, [email] if email else [])
