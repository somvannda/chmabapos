"""A purchase order can carry a selling price for the stock it receives.

The catalog variant/product price is never rewritten: the override is frozen onto
the received serials or stock lot, and the POS charges it when that stock is sold.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import ProductBatch, ProductSerial
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _product(
    client: AsyncClient,
    headers: dict[str, str],
    *,
    name: str,
    price: str,
    track_serials: bool = False,
    variant: bool = False,
) -> tuple[str, str | None]:
    created = await client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": name, "sku": f"SELL-{uuid.uuid4().hex[:8]}", "price": price, "track_serials": track_serials},
    )
    assert created.status_code == 201, created.text
    product_id = created.json()["id"]
    if not variant:
        return product_id, None
    variants = await client.put(
        f"/api/v1/products/{product_id}/variants",
        headers=headers,
        json={"variants": [{"sku": f"SELL-V-{uuid.uuid4().hex[:8]}", "name": "256GB", "price": price}]},
    )
    assert variants.status_code == 200, variants.text
    return product_id, variants.json()["variants"][0]["id"]


async def _create_order(client: AsyncClient, headers: dict[str, str], product_id: str, *, variant_id: str | None = None, quantity: int, unit_cost: str, selling_price: str) -> dict:
    item = {"product_id": product_id, "quantity": quantity, "unit_cost": unit_cost, "selling_price": selling_price}
    if variant_id:
        item["variant_id"] = variant_id
    created = await client.post("/api/v1/purchases", headers=headers, json={"items": [item]})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_serial_override_is_frozen_per_unit_and_does_not_change_variant_price() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Price Store", "Main", plan="starter", email_prefix="serial-price")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id, variant_id = await _product(client, headers, name="Phone 256", price="1500.00", track_serials=True, variant=True)

            first = await _create_order(client, headers, product_id, variant_id=variant_id, quantity=2, unit_cost="900.00", selling_price="1999.50")
            tag = uuid.uuid4().hex[:6]
            received = await client.post(
                f"/api/v1/purchases/{first['id']}/receive",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": product_id,
                            "variant_id": variant_id,
                            "quantity": 2,
                            "serials": [{"serial_number": f"SP-{tag}-1"}, {"serial_number": f"SP-{tag}-2"}],
                        }
                    ]
                },
            )
            assert received.status_code == 200, received.text

            async with SessionLocal() as db:
                serials = (
                    await db.execute(
                        select(ProductSerial).where(ProductSerial.serial_number.in_([f"SP-{tag}-1", f"SP-{tag}-2"]))
                    )
                ).scalars().all()
                assert [serial.selling_price for serial in serials] == [Decimal("1999.50"), Decimal("1999.50")]

            # The variant's permanent catalog price is untouched.
            products = (await client.get("/api/v1/products", headers=headers)).json()
            phone = next(row for row in products if row["id"] == product_id)
            assert phone["variants"][0]["price"] == "1500.00"
            assert phone["variants"][0]["selling_price"] is None

            search = await client.get("/api/v1/pos/search", headers=headers, params={"q": f"SP-{tag}-1"})
            assert search.status_code == 200, search.text
            hit = next(row for row in search.json()["serials"] if row["serial_number"] == f"SP-{tag}-1")
            assert hit["price"] == "1999.50"

            sold = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": product_id,
                            "variant_id": variant_id,
                            "quantity": 1,
                            "serial_numbers": [f"SP-{tag}-1"],
                        }
                    ],
                    "payment_method": "cash",
                },
            )
            assert sold.status_code == 201, sold.text
            order = sold.json()
            assert order["items"][0]["unit_price"] == "1999.50"
            assert order["subtotal"] == "1999.50"
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_serial_units_with_different_overrides_split_into_priced_lines() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Split Store", "Main", plan="starter", email_prefix="serial-split")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id, variant_id = await _product(client, headers, name="Phone 512", price="1500.00", track_serials=True, variant=True)
            tag = uuid.uuid4().hex[:6]
            serial_a, serial_b = f"SS-{tag}-A", f"SS-{tag}-B"
            for price, serial_number in (("1800.00", serial_a), ("2100.00", serial_b)):
                po = await _create_order(client, headers, product_id, variant_id=variant_id, quantity=1, unit_cost="900.00", selling_price=price)
                received = await client.post(
                    f"/api/v1/purchases/{po['id']}/receive",
                    headers=headers,
                    json={"items": [{"product_id": product_id, "variant_id": variant_id, "quantity": 1, "serials": [{"serial_number": serial_number}]}]},
                )
                assert received.status_code == 200, received.text

            sold = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": product_id,
                            "variant_id": variant_id,
                            "quantity": 2,
                            "serial_numbers": [serial_a, serial_b],
                        }
                    ],
                    "payment_method": "cash",
                },
            )
            assert sold.status_code == 201, sold.text
            order = sold.json()
            assert sorted(item["unit_price"] for item in order["items"]) == ["1800.00", "2100.00"]
            assert order["subtotal"] == "3900.00"
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_non_serial_override_creates_received_lot_and_prices_the_sale() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Lot Price Store", "Main", plan="starter", email_prefix="lot-price")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id, _ = await _product(client, headers, name="USB Cable", price="5.00")
            po = await _create_order(client, headers, product_id, quantity=3, unit_cost="2.00", selling_price="7.50")
            assert po["items"][0]["selling_price"] == "7.50"

            received = await client.post(f"/api/v1/purchases/{po['id']}/receive", headers=headers, json={})
            assert received.status_code == 200, received.text

            async with SessionLocal() as db:
                batch = (
                    await db.execute(select(ProductBatch).where(ProductBatch.product_id == uuid.UUID(product_id)))
                ).scalars().one()
                assert batch.selling_price == Decimal("7.50")
                assert batch.cost_price == Decimal("2.00")
                assert batch.quantity_on_hand == Decimal("3.000")

            # Catalog price stays unchanged; the POS offers the lot price.
            products = (await client.get("/api/v1/products", headers=headers)).json()
            cable = next(row for row in products if row["id"] == product_id)
            assert cable["price"] == "5.00"
            assert cable["selling_price"] == "7.50"
            search = await client.get("/api/v1/pos/search", headers=headers, params={"q": "USB Cable"})
            assert search.json()["products"][0]["price"] == "7.50"

            sold = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 2}], "payment_method": "cash"},
            )
            assert sold.status_code == 201, sold.text
            assert sold.json()["items"][0]["unit_price"] == "7.50"
            assert sold.json()["subtotal"] == "15.00"
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_received_line_rejects_selling_price_change_but_open_line_allows_it() -> None:
    email = None
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Price Edit Store", "Main", plan="starter", email_prefix="price-edit")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id, _ = await _product(client, headers, name="Charger", price="20.00")
            po = await _create_order(client, headers, product_id, quantity=2, unit_cost="8.00", selling_price="24.00")

            updated = await client.patch(
                f"/api/v1/purchases/{po['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 2, "unit_cost": "8.00", "selling_price": "26.00"}]},
            )
            assert updated.status_code == 200, updated.text
            assert updated.json()["items"][0]["selling_price"] == "26.00"

            received = await client.post(
                f"/api/v1/purchases/{po['id']}/receive",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1}]},
            )
            assert received.status_code == 200, received.text
            blocked = await client.patch(
                f"/api/v1/purchases/{po['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 2, "unit_cost": "8.00", "selling_price": "28.00"}]},
            )
            assert blocked.status_code == 409, blocked.text
            assert "Selling price" in blocked.json()["detail"]
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
