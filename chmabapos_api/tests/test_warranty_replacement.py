"""A warranty replacement is an exchange, not a second sale.

The MacBook case: a customer's unit is faulty, a new machine of the same product
and variant goes to the customer, and the faulty one comes back to the shop. The
sale stays anchored on the original date, the shelf loses exactly one unit, and
the returned unit never becomes sellable stock.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import ProductSerial
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _create_serial_product(client, headers, store_headers, *, price: str = "800.00", name: str = "MacBook Pro") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    product = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"{name} {uuid.uuid4().hex[:6]}", "sku": f"WR-{uuid.uuid4().hex[:8]}", "price": price, "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert product.status_code == 201, product.text
    return product.json()


async def _add_serial(client, store_headers, product: dict, *, cost: str | None = None, months: int | None = 12) -> dict:
    serial_number = f"SN-{uuid.uuid4().hex[:10]}"
    body: dict = {"serial_number": serial_number}
    if cost is not None:
        body["cost_price"] = cost
    if months is not None:
        body["customer_warranty_months"] = months
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [body]})
    assert added.status_code == 201, added.text
    return next(row for row in added.json() if row["serial_number"] == serial_number)


async def _sell(client, store_headers, product: dict, serial_number: str) -> dict:
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    return sold.json()


async def _serials(client, store_headers, product_id: str) -> dict[str, dict]:
    rows = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
    return {row["serial_number"]: row for row in rows}


async def _stock(client, store_headers, product_id: str) -> Decimal:
    rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
    row = next(item for item in rows if item["product_id"] == product_id)
    return Decimal(str(row["on_hand"]))


async def _open_claim(client, store_headers, serial_id: str) -> dict:
    claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial_id, "issue": "Motherboard failure"})
    assert claim.status_code == 201, claim.text
    body = claim.json()
    approved = await client.post(f"/api/v1/warranty-claims/{body['id']}/decide", headers=store_headers, json={"approve": True, "resolution": "replace"})
    assert approved.status_code == 200, approved.text
    return approved.json()


async def _force_expired(serial_id: str) -> None:
    """Move a sold unit's warranty into the past, the way a late claim would find it."""
    now = datetime.now(timezone.utc)
    async with SessionLocal() as session:
        serial = (await session.execute(select(ProductSerial).where(ProductSerial.id == uuid.UUID(serial_id)))).scalar_one()
        serial.sold_at = now - timedelta(days=730)
        serial.warranty_anchor_at = now - timedelta(days=730)
        serial.customer_warranty_until = now - timedelta(days=365)
        await session.commit()


@pytest.mark.asyncio
async def test_replacement_continues_the_sale_instead_of_minting_a_new_one() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Warranty Exchange", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)

            faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            spare = await _add_serial(client, store_headers, product, cost="950.00", months=12)
            order = await _sell(client, store_headers, product, faulty["serial_number"])
            assert await _stock(client, store_headers, product["id"]) == Decimal("1")
            orders_before = len((await client.get("/api/v1/orders", headers=store_headers)).json())

            sold_faulty = (await _serials(client, store_headers, product["id"]))[faulty["serial_number"]]
            assert sold_faulty["status"] == "sold"
            assert sold_faulty["sold_at"]

            claim = await _open_claim(client, store_headers, faulty["id"])
            assert claim["product_id"] == product["id"]

            resolved = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"], "warranty_policy": "carry_over"},
            )
            assert resolved.status_code == 200, resolved.text
            body = resolved.json()

            assert body["status"] == "replaced"
            assert body["resolution"] == "replace"
            assert body["replacement_serial_id"] == spare["id"]
            assert body["replacement_serial_number"] == spare["serial_number"]
            assert body["warranty_policy"] == "carry_over"
            assert body["exchanged_at"]
            # The shop bears the replacement machine's cost, not the old unit's.
            assert Decimal(str(body["cost"])) == Decimal("950.00")

            serials = await _serials(client, store_headers, product["id"])
            handed_over = serials[spare["serial_number"]]
            returned = serials[faulty["serial_number"]]

            # The replacement is sold, on the original sale's date.
            assert handed_over["status"] == "sold"
            assert handed_over["sold_at"] == sold_faulty["sold_at"]
            # Carry-over keeps the customer's original expiry, and the claim says so.
            assert handed_over["customer_warranty_until"] == sold_faulty["customer_warranty_until"]
            assert body["warranty_until"] == sold_faulty["customer_warranty_until"]

            # The faulty unit is back in the shop, in a bucket nobody can sell.
            assert returned["status"] == "defective"
            assert returned["sold_at"] is None
            assert returned["customer_warranty_until"] is None

            # Exactly one unit left the shelf and no new sale was created.
            assert await _stock(client, store_headers, product["id"]) == Decimal("0")
            orders_after = len((await client.get("/api/v1/orders", headers=store_headers)).json())
            assert orders_after == orders_before

            movements = (await client.get("/api/v1/inventory/movements", headers=store_headers, params={"product_id": product["id"]})).json()
            assert any(row["movement_type"] == "warranty_replacement" and row["reason"] == "warranty_out" for row in movements)
            assert Decimal(str(next(row for row in movements if row["movement_type"] == "warranty_replacement")["quantity"])) == Decimal("-1")

            # A later claim on the replacement still finds the original sale.
            follow_up = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": spare["id"], "issue": "Fan noise"})
            assert follow_up.status_code == 201, follow_up.text
            assert follow_up.json()["order_id"] == order["id"]
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_replacement_can_reset_the_warranty_term() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Warranty Reset", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            spare = await _add_serial(client, store_headers, product, cost="950.00", months=6)
            await _sell(client, store_headers, product, faulty["serial_number"])
            claim = await _open_claim(client, store_headers, faulty["id"])

            resolved = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"], "warranty_policy": "reset", "warranty_months": 6},
            )
            assert resolved.status_code == 200, resolved.text
            body = resolved.json()
            assert body["warranty_policy"] == "reset"

            exchanged = datetime.fromisoformat(body["exchanged_at"].replace("Z", "+00:00"))
            until = datetime.fromisoformat(body["warranty_until"].replace("Z", "+00:00"))
            assert until > exchanged + timedelta(days=150)

            handed = (await _serials(client, store_headers, product["id"]))[spare["serial_number"]]
            # The reset clock is new, while the sale date is still the original one.
            assert datetime.fromisoformat(handed["sold_at"].replace("Z", "+00:00")) < exchanged
            assert datetime.fromisoformat(handed["customer_warranty_until"].replace("Z", "+00:00")) == until

            # Editing the term later re-anchors on the exchange, never on the purchase.
            patched = await client.patch(f"/api/v1/serials/{spare['id']}", headers=store_headers, json={"customer_warranty_months": 12})
            assert patched.status_code == 200, patched.text
            reanchored = datetime.fromisoformat(patched.json()["customer_warranty_until"].replace("Z", "+00:00"))
            assert reanchored > until
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_expired_carry_over_must_be_resolved_as_a_reset() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Warranty Expired", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            spare = await _add_serial(client, store_headers, product, cost="950.00", months=12)
            await _sell(client, store_headers, product, faulty["serial_number"])
            await _force_expired(faulty["id"])

            claim = await _open_claim(client, store_headers, faulty["id"])
            carried = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"], "warranty_policy": "carry_over"},
            )
            assert carried.status_code == 400, carried.text
            assert "expired" in carried.json()["detail"].lower()

            # Nothing moved: the spare unit is still on the shelf.
            assert (await _serials(client, store_headers, product["id"]))[spare["serial_number"]]["status"] == "in_stock"

            reset = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"], "warranty_policy": "reset", "warranty_months": 6},
            )
            assert reset.status_code == 200, reset.text
            assert reset.json()["warranty_policy"] == "reset"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_replacement_must_be_an_in_stock_unit_of_the_same_product() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Warranty Guard", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            other = await _create_serial_product(client, headers, store_headers, name="Dell XPS")
            faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            spare = await _add_serial(client, store_headers, product, cost="950.00", months=12)
            wrong_product = await _add_serial(client, store_headers, other, cost="700.00", months=12)
            await _sell(client, store_headers, product, faulty["serial_number"])
            claim = await _open_claim(client, store_headers, faulty["id"])

            missing = await client.post(f"/api/v1/warranty-claims/{claim['id']}/resolve", headers=store_headers, json={"resolution": "replace"})
            assert missing.status_code == 400, missing.text

            mismatch = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": wrong_product["id"]},
            )
            assert mismatch.status_code == 400, mismatch.text
            assert "same product" in mismatch.json()["detail"]

            first = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"]},
            )
            assert first.status_code == 200, first.text

            # The same unit cannot be handed out twice.
            second_faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            await _sell(client, store_headers, product, second_faulty["serial_number"])
            second = await _open_claim(client, store_headers, second_faulty["id"])
            reused = await client.post(
                f"/api/v1/warranty-claims/{second['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"]},
            )
            assert reused.status_code == 409, reused.text
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_refund_resolution_requires_a_real_refund() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Warranty Refund", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _create_serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, product, cost="900.00", months=12)
            order = await _sell(client, store_headers, product, faulty["serial_number"])
            claim = await _open_claim(client, store_headers, faulty["id"])

            unresolvable = await client.post(f"/api/v1/warranty-claims/{claim['id']}/resolve", headers=store_headers, json={"resolution": "refund"})
            assert unresolvable.status_code == 400, unresolvable.text
            assert "refund" in unresolvable.json()["detail"].lower()

            refund = await client.post(
                f"/api/v1/orders/{order['id']}/refund",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "method": "cash", "reason": "Warranty refund"},
            )
            assert refund.status_code == 201, refund.text

            resolved = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "refund", "refund_id": refund.json()["id"]},
            )
            assert resolved.status_code == 200, resolved.text
            assert resolved.json()["status"] == "refunded"
            assert resolved.json()["refund_id"] == refund.json()["id"]
    finally:
        await cleanup_company(company_id, [email] if email else [])
