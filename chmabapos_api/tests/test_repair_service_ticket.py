"""A repair job for a serialised unit keeps one linked SerialServiceTicket in step."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers, *, name: str = "Ticket Serial") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": name, "sku": f"TS-{uuid.uuid4().hex[:8]}", "price": "700.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _sold_serial(client, store_headers, product: dict) -> dict:
    number = f"SN-{uuid.uuid4().hex[:10]}"
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": number, "cost_price": "500.00"}]})
    assert added.status_code == 201, added.text
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    rows = (await client.get(f"/api/v1/products/{product['id']}/serials", headers=store_headers)).json()
    return next(row for row in rows if row["serial_number"] == number)


async def _service_product(client, store_headers) -> dict:
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _tickets(client, store_headers, serial_id: str) -> list[dict]:
    response = await client.get(f"/api/v1/serials/{serial_id}/tickets", headers=store_headers)
    assert response.status_code == 200, response.text
    return response.json()


async def _job(client, store_headers, serial_number: str, *, issue: str = "No power") -> dict:
    created = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Laptop", "issue": issue, "serial_number": serial_number})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_serialised_repair_tracks_its_service_ticket_through_the_lifecycle() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Ticket Lifecycle", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            unit = await _sold_serial(client, store_headers, product)
            service = await _service_product(client, store_headers)

            job = await _job(client, store_headers, unit["serial_number"])
            job_id = job["id"]
            ticket_id = job["service_ticket_id"]
            assert ticket_id
            tickets = await _tickets(client, store_headers, unit["id"])
            assert len(tickets) == 1
            ticket = tickets[0]
            assert ticket["id"] == ticket_id
            assert ticket["status"] == "open"
            assert job["job_number"] in ticket["summary"]
            assert "No power" in ticket["summary"]

            diagnosed = await client.patch(f"/api/v1/repair-orders/{job_id}", headers=store_headers, json={"diagnosis": "Board repair"})
            assert diagnosed.status_code == 200, diagnosed.text
            assert (await _tickets(client, store_headers, unit["id"]))[0]["description"] == "Board repair"

            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
            for action in ("quote", "approve"):
                moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert moved.status_code == 200, moved.text
            started = await client.post(f"/api/v1/repair-orders/{job_id}/start", headers=store_headers)
            assert started.status_code == 200, started.text
            assert (await _tickets(client, store_headers, unit["id"]))[0]["status"] == "in_progress"

            ready = await client.post(f"/api/v1/repair-orders/{job_id}/ready", headers=store_headers)
            assert ready.status_code == 200, ready.text
            assert (await _tickets(client, store_headers, unit["id"]))[0]["status"] == "in_progress"

            collected = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"labour_product_id": service["id"], "payment_method": "cash"})
            assert collected.status_code == 200, collected.text
            assert collected.json()["status"] == "collected"
            tickets = await _tickets(client, store_headers, unit["id"])
            assert len(tickets) == 1
            assert tickets[0]["status"] == "resolved"
            assert tickets[0]["resolved_at"]
            assert tickets[0]["id"] == collected.json()["service_ticket_id"]

            # A second job gets its own ticket; cancelling it cancels that ticket.
            second = await _job(client, store_headers, unit["serial_number"], issue="Charging port")
            assert second["service_ticket_id"] and second["service_ticket_id"] != ticket_id
            cancelled = await client.post(f"/api/v1/repair-orders/{second['id']}/cancel", headers=store_headers)
            assert cancelled.status_code == 200, cancelled.text
            tickets = {row["id"]: row for row in await _tickets(client, store_headers, unit["id"])}
            assert len(tickets) == 2
            assert tickets[second["service_ticket_id"]]["status"] == "cancelled"
            assert tickets[ticket_id]["status"] == "resolved"

            # A walk-in job without a serial keeps no ticket.
            walk_in = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Laptop", "issue": "Screen"})
            assert walk_in.status_code == 201, walk_in.text
            assert walk_in.json()["service_ticket_id"] is None
            assert len(await _tickets(client, store_headers, unit["id"])) == 2
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])


@pytest.mark.asyncio
async def test_khqr_settlement_resolves_the_linked_service_ticket() -> None:
    company_id: str | None = None
    emails: list[str] = []
    customer_email = f"repair-ticket-{uuid.uuid4().hex[:8]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Ticket QR", "Main", plan="starter", email_prefix="ticket-qr")
            email, company_id = ctx["email"], ctx["company_id"]
            emails = [email]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            linked = await client.patch("/api/v1/company", headers=headers, json={"aba_payway_link": "https://link.payway.com.kh/ABAPAYpe518710Y"})
            assert linked.status_code == 200, linked.text
            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Sokha", "email": customer_email})
            assert customer.status_code == 201, customer.text
            emails.append(customer_email)
            product = await _serial_product(client, headers, store_headers)
            unit = await _sold_serial(client, store_headers, product)
            service = await _service_product(client, store_headers)

            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"customer_id": customer.json()["id"], "device_description": "Laptop", "issue": "No power", "serial_number": unit["serial_number"]},
            )
            assert created.status_code == 201, created.text
            job_id = created.json()["id"]
            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
            for action in ("quote", "approve", "start", "ready"):
                moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert moved.status_code == 200, moved.text
            pending = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"labour_product_id": service["id"], "payment_method": "khqr"})
            assert pending.status_code == 200, pending.text
            assert pending.json()["status"] == "ready"
            assert (await _tickets(client, store_headers, unit["id"]))[0]["status"] == "in_progress"

            invoice = (await client.get(f"/api/v1/orders/{pending.json()['order_id']}", headers=store_headers)).json()
            external_id = invoice["payments"][0]["external_id"]
            done = await client.post(f"/api/v1/mock/chamabapay/{external_id}/complete")
            assert done.status_code == 204, done.text

            settled = (await client.get(f"/api/v1/repair-orders/{job_id}", headers=store_headers)).json()
            assert settled["status"] == "collected"
            ticket = (await _tickets(client, store_headers, unit["id"]))[0]
            assert ticket["id"] == settled["service_ticket_id"]
            assert ticket["status"] == "resolved"
            assert ticket["resolved_at"]
    finally:
        await cleanup_company(company_id, emails)


@pytest.mark.asyncio
async def test_warranty_closure_cancels_the_repair_ticket() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Ticket Warranty", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            unit = await _sold_serial(client, store_headers, product)
            claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": unit["id"], "issue": "Battery swelling"})
            assert claim.status_code == 201, claim.text

            job = await _job(client, store_headers, unit["serial_number"], issue="Battery swelling")
            assert job["service_ticket_id"]
            linked = await client.post(f"/api/v1/repair-orders/{job['id']}/warranty", headers=store_headers, json={"claim_id": claim.json()["id"]})
            assert linked.status_code == 200, linked.text
            assert linked.json()["status"] == "warranty"
            ticket = (await _tickets(client, store_headers, unit["id"]))[0]
            assert ticket["id"] == job["service_ticket_id"]
            assert ticket["status"] == "cancelled"
            assert ticket["resolved_at"] is None
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])
