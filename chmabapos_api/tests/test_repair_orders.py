"""Repair orders: the paid-repair workflow (docs/repair-order-plan.md).

Intake -> quoted -> approved -> in_progress -> ready -> collected, with quote
lines editable only before the customer approves and an append-only event log.
"""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _part_product(client, store_headers) -> dict:
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Repair part {uuid.uuid4().hex[:6]}", "sku": f"RP-{uuid.uuid4().hex[:8]}", "price": "120.00", "cost_price": "70.00", "opening_stock": 3},
    )
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_repair_order_lifecycle() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Desk", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            part = await _part_product(client, store_headers)

            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Dara Repair", "phone": "012345678"})
            assert customer.status_code == 201, customer.text
            customer_id = customer.json()["id"]

            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"customer_id": customer_id, "device_description": 'MacBook Pro 14"', "issue": "No power", "accessories": ["charger", "box"]},
            )
            assert created.status_code == 201, created.text
            order = created.json()
            assert order["job_number"].startswith("RO-")
            assert order["status"] == "intake"
            assert order["customer_name"] == "Dara Repair"
            assert order["accessories"] == ["charger", "box"]
            assert [event["to_status"] for event in order["events"]] == ["intake"]
            order_id = order["id"]

            labour = await client.post(f"/api/v1/repair-orders/{order_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Diagnosis", "quantity": 1, "unit_price": "25.00"})
            assert labour.status_code == 201, labour.text
            assert Decimal(str(labour.json()["lines"][0]["line_total"])) == Decimal("25.00")

            no_product = await client.post(f"/api/v1/repair-orders/{order_id}/lines", headers=store_headers, json={"kind": "part", "description": "Battery", "quantity": 1, "unit_price": "120.00"})
            assert no_product.status_code == 400, no_product.text

            part_line = await client.post(
                f"/api/v1/repair-orders/{order_id}/lines",
                headers=store_headers,
                json={"kind": "part", "description": "Battery", "quantity": 1, "unit_price": "120.00", "product_id": part["id"]},
            )
            assert part_line.status_code == 201, part_line.text
            assert len(part_line.json()["lines"]) == 2

            quoted = await client.post(f"/api/v1/repair-orders/{order_id}/quote", headers=store_headers)
            assert quoted.status_code == 200, quoted.text
            assert quoted.json()["status"] == "quoted"
            assert Decimal(str(quoted.json()["quote_total"])) == Decimal("145.00")

            # A line can still be revised while quoted; the total follows.
            removed = await client.delete(f"/api/v1/repair-orders/{order_id}/lines/{labour.json()['lines'][0]['id']}", headers=store_headers)
            assert removed.status_code == 200, removed.text
            assert Decimal(str(removed.json()["quote_total"])) == Decimal("120.00")
            requoted = await client.post(f"/api/v1/repair-orders/{order_id}/quote", headers=store_headers)
            assert requoted.status_code == 200, requoted.text
            assert Decimal(str(requoted.json()["quote_total"])) == Decimal("120.00")

            patched = await client.patch(f"/api/v1/repair-orders/{order_id}", headers=store_headers, json={"diagnosis": "Battery dead, replaced"})
            assert patched.status_code == 200, patched.text
            assert patched.json()["diagnosis"] == "Battery dead, replaced"

            # Cannot skip a step.
            early_start = await client.post(f"/api/v1/repair-orders/{order_id}/start", headers=store_headers)
            assert early_start.status_code == 400, early_start.text

            approved = await client.post(f"/api/v1/repair-orders/{order_id}/approve", headers=store_headers)
            assert approved.status_code == 200, approved.text
            assert approved.json()["status"] == "approved"
            assert approved.json()["approved_at"]

            # Lines are locked once the customer approved the quote.
            locked = await client.post(f"/api/v1/repair-orders/{order_id}/lines", headers=store_headers, json={"kind": "fee", "description": "Rush", "quantity": 1, "unit_price": "10.00"})
            assert locked.status_code == 400, locked.text
            locked_remove = await client.delete(f"/api/v1/repair-orders/{order_id}/lines/{part_line.json()['lines'][1]['id']}", headers=store_headers)
            assert locked_remove.status_code == 400, locked_remove.text

            started = await client.post(f"/api/v1/repair-orders/{order_id}/start", headers=store_headers)
            assert started.status_code == 200 and started.json()["status"] == "in_progress", started.text

            ready = await client.post(f"/api/v1/repair-orders/{order_id}/ready", headers=store_headers)
            assert ready.status_code == 200 and ready.json()["status"] == "ready", ready.text
            assert ready.json()["completed_at"]

            collected = await client.post(f"/api/v1/repair-orders/{order_id}/collect", headers=store_headers)
            assert collected.status_code == 200 and collected.json()["status"] == "collected", collected.text
            assert collected.json()["collected_at"]
            assert [event["to_status"] for event in collected.json()["events"]] == ["intake", "quoted", "quoted", "approved", "in_progress", "ready", "collected"]

            # Terminal: no re-collect, no cancel, no edits.
            again = await client.post(f"/api/v1/repair-orders/{order_id}/collect", headers=store_headers)
            assert again.status_code == 400
            no_cancel = await client.post(f"/api/v1/repair-orders/{order_id}/cancel", headers=store_headers)
            assert no_cancel.status_code == 400
            no_edit = await client.patch(f"/api/v1/repair-orders/{order_id}", headers=store_headers, json={"diagnosis": "changed"})
            assert no_edit.status_code == 400

            listing = (await client.get("/api/v1/repair-orders", headers=store_headers)).json()
            assert len(listing) == 1 and listing[0]["id"] == order_id
            filtered = (await client.get("/api/v1/repair-orders", headers=store_headers, params={"status": "collected"})).json()
            assert len(filtered) == 1
            other = (await client.get("/api/v1/repair-orders", headers=store_headers, params={"status": "intake"})).json()
            assert other == []
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_repair_order_guards_decline_and_cancel() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Guards", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]

            # A job with no lines cannot be quoted.
            empty = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Laptop", "issue": "Screen"})
            assert empty.status_code == 201, empty.text
            empty_id = empty.json()["id"]
            no_lines = await client.post(f"/api/v1/repair-orders/{empty_id}/quote", headers=store_headers)
            assert no_lines.status_code == 400, no_lines.text
            approved_early = await client.post(f"/api/v1/repair-orders/{empty_id}/approve", headers=store_headers)
            assert approved_early.status_code == 400, approved_early.text

            # Cancel from intake works and is terminal.
            cancelled = await client.post(f"/api/v1/repair-orders/{empty_id}/cancel", headers=store_headers, json={"note": "Customer left"})
            assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled", cancelled.text
            edit_cancelled = await client.patch(f"/api/v1/repair-orders/{empty_id}", headers=store_headers, json={"issue": "changed"})
            assert edit_cancelled.status_code == 400

            # Declining a quote closes the job; it cannot then start.
            declined_order = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Phone", "issue": "Charging port"})
            declined_id = declined_order.json()["id"]
            await client.post(f"/api/v1/repair-orders/{declined_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Port replacement", "quantity": 1, "unit_price": "40.00"})
            await client.post(f"/api/v1/repair-orders/{declined_id}/quote", headers=store_headers)
            declined = await client.post(f"/api/v1/repair-orders/{declined_id}/decline", headers=store_headers)
            assert declined.status_code == 200 and declined.json()["status"] == "declined", declined.text
            no_start = await client.post(f"/api/v1/repair-orders/{declined_id}/start", headers=store_headers)
            assert no_start.status_code == 400
            no_cancel = await client.post(f"/api/v1/repair-orders/{declined_id}/cancel", headers=store_headers)
            assert no_cancel.status_code == 400

            # Unknown references are refused.
            bad_serial = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Phone", "issue": "Battery", "serial_id": str(uuid.uuid4())})
            assert bad_serial.status_code == 404
            fresh = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Phone", "issue": "Battery"})
            fresh_id = fresh.json()["id"]
            bad_part = await client.post(f"/api/v1/repair-orders/{fresh_id}/lines", headers=store_headers, json={"kind": "part", "description": "Battery", "quantity": 1, "unit_price": "30.00", "product_id": str(uuid.uuid4())})
            assert bad_part.status_code == 404
            bad_customer = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Phone", "issue": "Battery", "customer_id": str(uuid.uuid4())})
            assert bad_customer.status_code == 404
    finally:
        await cleanup_company(company_id, [email] if email else [])
