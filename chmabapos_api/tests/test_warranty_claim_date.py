"""A warranty claim can be dated when the fault was reported.

A customer who came back last week should not have the claim cost land in this
month's report. The date is guarded: no future dates, a short window, and never
before the unit was sold.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import ProductSerial
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _create_serial_product(client, headers, store_headers) -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    product = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Claim date {uuid.uuid4().hex[:6]}", "sku": f"CD-{uuid.uuid4().hex[:8]}", "price": "800.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert product.status_code == 201, product.text
    return product.json()


async def _sell_one(client, store_headers, product: dict) -> dict:
    serial_number = f"SN-{uuid.uuid4().hex[:10]}"
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": serial_number, "cost_price": "700.00", "customer_warranty_months": 12}]})
    assert added.status_code == 201, added.text
    serial = next(row for row in added.json() if row["serial_number"] == serial_number)
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    return serial


async def _backdate_sale(serial_id: str, days: int) -> None:
    moment = datetime.now(timezone.utc) - timedelta(days=days)
    async with SessionLocal() as session:
        serial = (await session.execute(select(ProductSerial).where(ProductSerial.id == uuid.UUID(serial_id)))).scalar_one()
        serial.sold_at = moment
        serial.warranty_anchor_at = moment
        await session.commit()


@pytest.mark.asyncio
async def test_claim_date_defaults_to_today() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Claim Date Default", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            serial = await _sell_one(client, store_headers, product)

            claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "No power"})
            assert claim.status_code == 201, claim.text
            claimed_at = datetime.fromisoformat(claim.json()["claimed_at"].replace("Z", "+00:00"))
            assert abs((datetime.now(timezone.utc) - claimed_at).total_seconds()) < 120
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_backdated_claim_reports_in_the_chosen_period() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Claim Date Back", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            serial = await _sell_one(client, store_headers, product)
            # The sale happened a while ago; the customer reported the fault later.
            await _backdate_sale(serial["id"], 10)

            reported_on = (datetime.now(timezone.utc).date() - timedelta(days=3)).isoformat()
            claim = await client.post(
                "/api/v1/warranty-claims",
                headers=store_headers,
                json={"serial_id": serial["id"], "issue": "Battery swelling", "claimed_at": reported_on},
            )
            assert claim.status_code == 201, claim.text
            body = claim.json()

            resolved = await client.post(
                f"/api/v1/warranty-claims/{body['id']}/resolve",
                headers=store_headers,
                json={"resolution": "repair", "cost": "25.00"},
            )
            assert resolved.status_code == 200, resolved.text

            # The claim keeps the day the fault was reported, but the cost is
            # recognised when the claim is resolved — the day it is incurred.
            assert body["claimed_at"] != resolved.json()["resolved_at"]
            reported = await client.get("/api/v1/reports/summary", headers=store_headers, params={"from_date": reported_on, "to_date": reported_on})
            assert reported.status_code == 200, reported.text
            assert reported.json()["warranty_claim_count"] == 0

            today = (datetime.now(timezone.utc).date()).isoformat()
            current = await client.get("/api/v1/reports/summary", headers=store_headers, params={"from_date": today, "to_date": today})
            assert current.status_code == 200, current.text
            assert current.json()["warranty_claim_count"] == 1
            assert Decimal(str(current.json()["warranty_claim_cost"])) == Decimal("25.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_claim_date_rejects_the_future_and_the_distant_past() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Claim Date Guard", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            serial = await _sell_one(client, store_headers, product)

            tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=1)).isoformat()
            future = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "No power", "claimed_at": tomorrow})
            assert future.status_code == 400, future.text
            assert "future" in future.json()["detail"].lower()

            long_ago = (datetime.now(timezone.utc).date() - timedelta(days=10)).isoformat()
            stale = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "No power", "claimed_at": long_ago})
            assert stale.status_code == 400, stale.text
            assert "7 days" in stale.json()["detail"]

            # A claim cannot be dated before the unit was sold.
            yesterday = (datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat()
            early = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "No power", "claimed_at": yesterday})
            assert early.status_code == 400, early.text
            assert "before the unit was sold" in early.json()["detail"].lower()
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_claim_date_accepts_a_date_only_value() -> None:
    """A date-only input means the store's local day, not midnight UTC."""
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Claim Date Local", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            serial = await _sell_one(client, store_headers, product)
            await _backdate_sale(serial["id"], 10)

            day = date.today() - timedelta(days=2)
            claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "Keyboard", "claimed_at": day.isoformat()})
            assert claim.status_code == 201, claim.text
            # The stored instant is UTC; read in the store's timezone it is the day
            # that was picked, not the day before.
            stores = (await client.get("/api/v1/stores", headers=headers)).json()
            store = next(row for row in stores if row["id"] == ctx["store_id"])
            claimed_local = datetime.fromisoformat(claim.json()["claimed_at"].replace("Z", "+00:00")).astimezone(ZoneInfo(store["timezone"]))
            assert claimed_local.date() == day
    finally:
        await cleanup_company(company_id, [email] if email else [])
