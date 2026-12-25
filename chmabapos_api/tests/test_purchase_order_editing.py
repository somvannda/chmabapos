"""Editing an open purchase order, and the supplier guards around it.

Supplier, note and lines are editable until the order is fully received. A
partially received order keeps its received units: quantity cannot drop below
what arrived, a received line cannot be removed, and its unit cost is restated
through the received-line correction so stock movements stay consistent.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import PurchaseOrder
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _supplier(client: AsyncClient, headers: dict[str, str], name: str) -> str:
    response = await client.post("/api/v1/suppliers", headers=headers, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _product(client: AsyncClient, headers: dict[str, str], name: str = "Editable Item") -> str:
    response = await client.post(
        "/api/v1/products",
        headers=headers,
        json={"name": name, "sku": f"EDIT-{uuid.uuid4().hex[:8]}", "price": "10.00"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create_order(client: AsyncClient, headers: dict[str, str], *, supplier_id: str | None = None, product_id: str, quantity: int = 2, unit_cost: str = "5.00") -> dict:
    body: dict = {
        "items": [{"product_id": product_id, "quantity": quantity, "unit_cost": unit_cost}],
    }
    if supplier_id:
        body["supplier_id"] = supplier_id
    created = await client.post("/api/v1/purchases", headers=headers, json=body)
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_editing_an_open_order_replaces_supplier_note_and_lines() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Edit Order Store", "Main", plan="starter", email_prefix="edit-open")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            supplier_a = await _supplier(client, headers, "Supplier A")
            supplier_b = await _supplier(client, headers, "Supplier B")
            product_id = await _product(client, headers)
            order = await _create_order(client, headers, supplier_id=supplier_a, product_id=product_id, quantity=2, unit_cost="5.00")

            updated = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={
                    "supplier_id": supplier_b,
                    "note": "arrives Friday",
                    "items": [{"product_id": product_id, "quantity": 4, "unit_cost": "4.50"}],
                },
            )
            assert updated.status_code == 200, updated.text
            body = updated.json()
            assert body["supplier"] == "Supplier B"
            assert body["note"] == "arrives Friday"
            assert body["status"] == "ordered"
            assert body["items"][0]["quantity"] == 4
            assert body["items"][0]["unit_cost"] == "4.50"

            listed = await client.get("/api/v1/purchases", headers=headers)
            assert listed.status_code == 200, listed.text
            row = next(item for item in listed.json() if item["id"] == order["id"])
            assert row["supplier"] == "Supplier B"
            assert row["items"][0]["quantity"] == 4
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_partially_received_order_keeps_its_received_units_and_cost() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Edit Partial Store", "Main", plan="starter", email_prefix="edit-partial")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers)
            order = await _create_order(client, headers, product_id=product_id, quantity=5, unit_cost="2.00")
            received = await client.post(
                f"/api/v1/purchases/{order['id']}/receive",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 2}]},
            )
            assert received.status_code == 200, received.text

            # Raising the ordered quantity keeps the 2 received units.
            raised = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 4, "unit_cost": "2.00"}]},
            )
            assert raised.status_code == 200, raised.text
            assert raised.json()["status"] == "partially_received"
            assert raised.json()["items"][0]["received_quantity"] == 2
            assert raised.json()["items"][0]["quantity"] == 4

            # Dropping below what already arrived is refused.
            too_few = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "unit_cost": "2.00"}]},
            )
            assert too_few.status_code == 409, too_few.text

            # Removing a received line is refused.
            removed = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": await _product(client, headers, "Other item"), "quantity": 1}]},
            )
            assert removed.status_code == 409, removed.text

            # Restating the cost of received units goes through the cost correction.
            recosted = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 4, "unit_cost": "3.00"}]},
            )
            assert recosted.status_code == 409, recosted.text
            assert "received-line cost correction" in recosted.json()["detail"]

            # Closing the remaining quantity to what arrived marks the order received.
            closed = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 2, "unit_cost": "2.00"}]},
            )
            assert closed.status_code == 200, closed.text
            assert closed.json()["status"] == "received"
            assert closed.json()["received_at"] is not None
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_received_order_cannot_be_edited() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Edit Received Store", "Main", plan="starter", email_prefix="edit-received")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            product_id = await _product(client, headers)
            order = await _create_order(client, headers, product_id=product_id, quantity=1, unit_cost="2.00")
            received = await client.post(
                f"/api/v1/purchases/{order['id']}/receive",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1}]},
            )
            assert received.status_code == 200, received.text

            blocked = await client.patch(
                f"/api/v1/purchases/{order['id']}",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 3, "unit_cost": "2.00"}]},
            )
            assert blocked.status_code == 409, blocked.text
            async with SessionLocal() as db:
                row = (await db.execute(select(PurchaseOrder).where(PurchaseOrder.id == uuid.UUID(order["id"])))).scalar_one()
                assert row.items[0]["quantity"] == 1
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inactive_supplier_cannot_be_used_on_new_purchase_order() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Inactive Supplier Store", "Main", plan="starter", email_prefix="supplier-inactive")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            supplier_id = await _supplier(client, headers, "Inactive Supplier")
            product_id = await _product(client, headers)

            deactivated = await client.patch(
                f"/api/v1/suppliers/{supplier_id}",
                headers=headers,
                json={"is_active": False},
            )
            assert deactivated.status_code == 200, deactivated.text

            response = await client.post(
                "/api/v1/purchases",
                headers=headers,
                json={
                    "supplier_id": supplier_id,
                    "items": [{"product_id": product_id, "quantity": 1, "unit_cost": "10.00"}],
                },
            )
            assert response.status_code == 409, response.text
            assert "inactive" in response.json()["detail"].lower()
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_supplier_with_purchase_history_cannot_be_deleted() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Supplier History Store", "Main", plan="starter", email_prefix="supplier-history")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            supplier_id = await _supplier(client, headers, "Supplier With History")
            product_id = await _product(client, headers)
            purchase = await _create_order(client, headers, supplier_id=supplier_id, product_id=product_id, quantity=1, unit_cost="10.00")

            deleted = await client.delete(f"/api/v1/suppliers/{supplier_id}", headers=headers)
            assert deleted.status_code == 409, deleted.text
            history = await client.get("/api/v1/purchases", headers=headers)
            assert history.status_code == 200
            assert any(row["id"] == purchase["id"] and row["supplier"] == "Supplier With History" for row in history.json())
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
