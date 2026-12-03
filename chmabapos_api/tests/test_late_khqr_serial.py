"""A KHQR can settle after its QR expired.

ChmabaPay expires a QR after a few minutes but can still report the payment as
paid later. The till used to stop watching at expiry, and the API released the
serial back to stock. A late settlement then completed the sale without the
unit: the paid order had no serial, the serial stayed sellable, and a second
sale could take it. These tests pin the repair.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


def event(payment_id: str, status: str, amount: str) -> dict:
    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "payment.test",
        "created": datetime.now(timezone.utc).isoformat(),
        "data": {
            "payment": {
                "id": payment_id,
                "status": status,
                "amount": amount,
                "currency": "USD",
                "reference_id": "late-khqr",
                "approved_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    }


async def _serial_row(serial_number: str) -> tuple[str, str | None]:
    async with SessionLocal() as db:
        row = (await db.execute(text("SELECT status, order_item_id FROM product_serials WHERE serial_number = :number"), {"number": serial_number})).one()
    return row[0], str(row[1]) if row[1] else None


async def _on_hand(client: AsyncClient, store_headers: dict[str, str], product_id: str) -> float:
    products = (await client.get("/api/v1/products", headers=store_headers)).json()
    return next(product["on_hand"] for product in products if product["id"] == product_id)


async def _prepare_serial_sale(client: AsyncClient, ctx: dict, serial_number: str) -> tuple[str, str]:
    """Create a serial-tracked product + one unit, then a pending KHQR sale."""
    linked = await client.patch(
        "/api/v1/company",
        headers=ctx["headers"],
        json={"aba_payway_link": "https://link.payway.com.kh/ABAPAYlate123"},
    )
    assert linked.status_code == 200, linked.text
    product = await client.post(
        "/api/v1/products",
        headers=ctx["store_headers"],
        json={"name": "Late MacBook", "sku": f"LATE-{uuid.uuid4().hex[:8]}", "price": "100.00", "opening_stock": 0, "track_serials": True},
    )
    assert product.status_code == 201, product.text
    product_id = product.json()["id"]
    added = await client.post(f"/api/v1/products/{product_id}/serials", headers=ctx["store_headers"], json={"serials": [{"serial_number": serial_number}]})
    assert added.status_code == 201, added.text
    order = await client.post(
        "/api/v1/orders",
        headers=ctx["store_headers"],
        json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "khqr"},
    )
    assert order.status_code == 201, order.text
    assert order.json()["status"] == "payment_pending"
    return product_id, order.json()


@pytest.mark.asyncio
async def test_late_payment_after_expiry_marks_the_released_serial_sold(monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.signature_is_valid", lambda *args, **kwargs: True)
    email = None
    company_id = None
    serial = f"LATE-{uuid.uuid4().hex[:10]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Late KHQR Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product_id, order = await _prepare_serial_sale(client, ctx, serial)
            external_id = order["payments"][0]["external_id"]
            amount = order["total"]

            expired = await client.post("/api/v1/webhooks/chamabapay", json=event(external_id, "expired", amount))
            assert expired.status_code == 200, expired.text
            after_expiry = await client.get(f"/api/v1/orders/{order['id']}", headers=ctx["store_headers"])
            assert after_expiry.status_code == 200, after_expiry.text
            assert after_expiry.json()["status"] == "payment_expired"
            # The unit is back on the shelf, but the order still claims it so a
            # late settlement can sell that exact unit.
            assert (await _serial_row(serial))[0] == "in_stock"
            assert (await _serial_row(serial))[1] is not None

            paid = await client.post("/api/v1/webhooks/chamabapay", json=event(external_id, "paid", amount))
            assert paid.status_code == 200, paid.text
            settled = await client.get(f"/api/v1/orders/{order['id']}", headers=ctx["store_headers"])
            assert settled.status_code == 200, settled.text
            body = settled.json()
            assert body["status"] == "paid"
            assert [row for item in body["items"] for row in item["serials"]] == [serial]

            status, order_item_id = await _serial_row(serial)
            assert status == "sold"
            assert order_item_id == body["items"][0]["id"]
            assert await _on_hand(client, ctx["store_headers"], product_id) == 0

            # The paid unit cannot be sold a second time.
            again = await client.post(
                "/api/v1/orders",
                headers=ctx["store_headers"],
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert again.status_code == 409, again.text
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_late_payment_reports_a_unit_that_was_already_resold(monkeypatch) -> None:
    monkeypatch.setattr("app.api.v1.signature_is_valid", lambda *args, **kwargs: True)
    email = None
    company_id = None
    serial = f"RESOLD-{uuid.uuid4().hex[:10]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Resold KHQR Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product_id, order = await _prepare_serial_sale(client, ctx, serial)
            external_id = order["payments"][0]["external_id"]
            amount = order["total"]

            assert (await client.post("/api/v1/webhooks/chamabapay", json=event(external_id, "expired", amount))).status_code == 200

            # The released unit is sold to a second customer before the late
            # payment arrives. The new sale owns the serial now.
            resold = await client.post(
                "/api/v1/orders",
                headers=ctx["store_headers"],
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert resold.status_code == 201, resold.text
            assert resold.json()["status"] == "paid"
            status, resold_item_id = await _serial_row(serial)
            assert status == "sold"
            assert resold_item_id == resold.json()["items"][0]["id"]
            assert await _on_hand(client, ctx["store_headers"], product_id) == 0

            # The original QR settles late. The money is real, so the order is
            # paid, but the stock must not be drawn twice and the manager must
            # be told to refund or replace.
            assert (await client.post("/api/v1/webhooks/chamabapay", json=event(external_id, "paid", amount))).status_code == 200
            settled = await client.get(f"/api/v1/orders/{order['id']}", headers=ctx["store_headers"])
            assert settled.status_code == 200, settled.text
            assert settled.json()["status"] == "paid"
            assert settled.json()["items"][0]["serials"] == []
            assert await _on_hand(client, ctx["store_headers"], product_id) == 0
            assert (await _serial_row(serial))[1] == resold_item_id

            notifications = await client.get("/api/v1/notifications", headers=ctx["headers"])
            assert notifications.status_code == 200, notifications.text
            assert any(row["type"] == "late_payment_review" and order["order_number"] in row["title"] for row in notifications.json())
    finally:
        await cleanup_company(company_id, [email] if email else [])
