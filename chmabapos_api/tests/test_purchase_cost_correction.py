"""Correcting a received order's unit cost.

The cost typed on a purchase order is frozen onto the stock it received and is
the basis the margin report puts on a sale. A mistyped figure therefore has to
be correctable after receipt - without rewriting sales that already closed.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import ProductSerial, StockMovement
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _product(client: AsyncClient, headers: dict[str, str], *, serials: bool) -> str:
    payload = {"name": f"Cost Item {uuid.uuid4().hex[:6]}", "sku": f"COST-{uuid.uuid4().hex[:8]}", "price": "10.00"}
    if serials:
        payload.update({"price": "1500.00", "track_serials": serials})
    created = await client.post("/api/v1/products", headers=headers, json=payload)
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def _receive(client: AsyncClient, headers: dict[str, str], product_id: str, *, quantity: int, unit_cost: str, serial: str | None = None) -> dict:
    created = await client.post("/api/v1/purchases", headers=headers, json={"items": [{"product_id": product_id, "quantity": quantity, "unit_cost": unit_cost}]})
    assert created.status_code == 201, created.text
    purchase = created.json()
    body: dict = {"items": [{"product_id": product_id, "quantity": quantity}]}
    if serial:
        body["items"][0]["serials"] = [{"serial_number": serial}]
    received = await client.post(f"/api/v1/purchases/{purchase['id']}/receive", headers=headers, json=body)
    assert received.status_code == 200, received.text
    return purchase


@pytest.mark.asyncio
async def test_correcting_a_serialized_line_restates_every_unit_on_hand() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Correction Store", "Main", plan="starter", email_prefix="cost-serial")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=True)
            serial_number = f"COST-{uuid.uuid4().hex[:8]}"
            purchase = await _receive(client, headers, product_id, quantity=1, unit_cost="1480.14", serial=serial_number)

            corrected = await client.patch(
                f"/api/v1/purchases/{purchase['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "1300.00"},
            )
            assert corrected.status_code == 200, corrected.text
            body = corrected.json()
            assert body["items"][0]["unit_cost"] == "1300.00"
            assert body["units_updated"] == 1
            assert body["units_sold"] == 0

            async with SessionLocal() as db:
                serial = (await db.execute(select(ProductSerial).where(ProductSerial.serial_number == serial_number))).scalar_one()
                assert Decimal(str(serial.cost_price)) == Decimal("1300.00")
                movement = (
                    await db.execute(
                        select(StockMovement).where(
                            StockMovement.product_id == uuid.UUID(product_id),
                            StockMovement.movement_type == "purchase",
                            StockMovement.reference_id == purchase["po_number"],
                        )
                    )
                ).scalar_one()
                assert Decimal(str(movement.unit_cost)) == Decimal("1300.00")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_correcting_a_plain_line_moves_the_cost_basis_a_sale_will_use() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Basis Store", "Main", plan="starter", email_prefix="cost-plain")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=False)
            purchase = await _receive(client, headers, product_id, quantity=5, unit_cost="2.00", serial=None)

            corrected = await client.patch(
                f"/api/v1/purchases/{purchase['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "2.50"},
            )
            assert corrected.status_code == 200, corrected.text
            assert corrected.json()["items"][0]["unit_cost"] == "2.50"

            async with SessionLocal() as db:
                movement = (
                    await db.execute(
                        select(StockMovement).where(
                            StockMovement.product_id == uuid.UUID(product_id),
                            StockMovement.movement_type == "purchase",
                            StockMovement.reference_id == purchase["po_number"],
                        )
                    )
                ).scalar_one()
                # Weighted-average costing reads this layer, so it moved with the line.
                assert Decimal(str(movement.unit_cost)) == Decimal("2.50")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_line_with_nothing_received_has_no_cost_to_correct() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Empty Store", "Main", plan="starter", email_prefix="cost-empty")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=False)
            created = await client.post("/api/v1/purchases", headers=headers, json={"items": [{"product_id": product_id, "quantity": 2, "unit_cost": "5.00"}]})
            assert created.status_code == 201, created.text

            blocked = await client.patch(
                f"/api/v1/purchases/{created.json()['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "4.00"},
            )
            assert blocked.status_code == 409, blocked.text
            assert "received units" in blocked.json()["detail"]
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


async def _margin_row(client: AsyncClient, headers: dict[str, str], product_id: str) -> dict:
    report = await client.get("/api/v1/reports/margin", headers=headers)
    assert report.status_code == 200, report.text
    return next(item for item in report.json()["rows"] if item["product_id"] == product_id)


@pytest.mark.asyncio
async def test_a_sale_after_a_correction_is_margined_at_the_corrected_cost() -> None:
    """The promise of a correction is the *next* sale's margin, not just the row."""
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Margin Serial", "Main", plan="starter", email_prefix="cost-margin-serial")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=True)
            serial_number = f"MARGIN-{uuid.uuid4().hex[:8]}"
            purchase = await _receive(client, headers, product_id, quantity=1, unit_cost="1480.14", serial=serial_number)

            corrected = await client.patch(
                f"/api/v1/purchases/{purchase['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "1300.00"},
            )
            assert corrected.status_code == 200, corrected.text

            sale = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            row = await _margin_row(client, headers, product_id)
            # A serialized unit is costed from itself, so the corrected figure is the margin basis.
            assert Decimal(str(row["cost"])) == Decimal("1300.00"), row
            assert Decimal(str(row["revenue"])) == Decimal("1500.00"), row
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_plain_sale_after_a_correction_uses_the_corrected_weighted_average() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Margin Plain", "Main", plan="starter", email_prefix="cost-margin-plain")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=False)
            purchase = await _receive(client, headers, product_id, quantity=5, unit_cost="2.00", serial=None)

            corrected = await client.patch(
                f"/api/v1/purchases/{purchase['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "2.50"},
            )
            assert corrected.status_code == 200, corrected.text

            sale = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            row = await _margin_row(client, headers, product_id)
            # The only costed inflow is the corrected receipt, so weighted average is 2.50.
            assert Decimal(str(row["cost"])) == Decimal("2.50"), row
            assert Decimal(str(row["revenue"])) == Decimal("10.00"), row
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_sold_unit_keeps_the_cost_its_sale_was_posted_with() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Cost Sold Store", "Main", plan="starter", email_prefix="cost-sold")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers, serials=True)
            serial_number = f"SOLD-{uuid.uuid4().hex[:8]}"
            purchase = await _receive(client, headers, product_id, quantity=1, unit_cost="1480.14", serial=serial_number)

            sale = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            blocked = await client.patch(
                f"/api/v1/purchases/{purchase['id']}/lines/cost",
                headers=headers,
                json={"product_id": product_id, "unit_cost": "1300.00"},
            )
            # The unit is gone; restating it would rewrite a completed sale.
            assert blocked.status_code == 409, blocked.text
            async with SessionLocal() as db:
                serial = (await db.execute(select(ProductSerial).where(ProductSerial.serial_number == serial_number))).scalar_one()
                assert Decimal(str(serial.cost_price)) == Decimal("1480.14")
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
