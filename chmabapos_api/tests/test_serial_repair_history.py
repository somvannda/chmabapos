"""One serial detail carries its linked repair orders, warranty claims and service tickets."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers, *, name: str = "History Serial") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": name, "sku": f"HS-{uuid.uuid4().hex[:8]}", "price": "900.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _sold_serial(client, store_headers, product: dict) -> dict:
    number = f"SN-{uuid.uuid4().hex[:10]}"
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": number, "cost_price": "600.00"}]})
    assert added.status_code == 201, added.text
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    rows = (await client.get(f"/api/v1/products/{product['id']}/serials", headers=store_headers)).json()
    return next(row for row in rows if row["serial_number"] == number)


@pytest.mark.asyncio
async def test_serial_detail_lists_its_repair_orders_claims_and_tickets() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial History", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            unit = await _sold_serial(client, store_headers, product)

            # A filed claim and two repair jobs on the same unit.
            claim_response = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": unit["id"], "issue": "Battery swelling"})
            assert claim_response.status_code == 201, claim_response.text
            claim = claim_response.json()

            first = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "Phone X", "issue": "Battery swelling", "serial_number": unit["serial_number"]},
            )
            assert first.status_code == 201, first.text
            linked = await client.post(f"/api/v1/repair-orders/{first.json()['id']}/warranty", headers=store_headers, json={"claim_id": claim["id"]})
            assert linked.status_code == 200, linked.text
            second = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "Phone X", "issue": "Charging port", "serial_number": unit["serial_number"]},
            )
            assert second.status_code == 201, second.text
            ticket = await client.post(f"/api/v1/serials/{unit['id']}/tickets", headers=store_headers, json={"summary": "Diagnostic check", "cost": "15.00"})
            assert ticket.status_code == 201, ticket.text

            detail = await client.get(f"/api/v1/serials/{unit['id']}", headers=store_headers)
            assert detail.status_code == 200, detail.text
            body = detail.json()
            assert body["id"] == unit["id"]
            assert body["serial_number"] == unit["serial_number"]
            assert body["product_id"] == product["id"]
            assert body["status"] == "sold"
            assert body["cost_price"] is not None
            jobs = {row["job_number"]: row for row in body["repair_orders"]}
            assert set(jobs) == {first.json()["job_number"], second.json()["job_number"]}
            assert jobs[first.json()["job_number"]]["status"] == "warranty"
            assert jobs[first.json()["job_number"]]["warranty_claim_id"] == claim["id"]
            assert jobs[second.json()["job_number"]]["status"] == "intake"
            assert jobs[second.json()["job_number"]]["shop_owned"] is False
            assert len(body["warranty_claims"]) == 1
            assert body["warranty_claims"][0]["id"] == claim["id"]
            assert body["warranty_claims"][0]["claim_number"] == claim["claim_number"]
            assert body["warranty_claims"][0]["status"] == "open"
            # Each serialised repair job keeps its own ticket, alongside the manual one.
            tickets_by_id = {row["id"]: row for row in body["service_tickets"]}
            assert len(tickets_by_id) == 3
            assert any(row["summary"] == "Diagnostic check" for row in tickets_by_id.values())
            assert tickets_by_id[first.json()["service_ticket_id"]]["status"] == "cancelled"
            assert tickets_by_id[second.json()["service_ticket_id"]]["status"] == "open"

            # Another unit's detail stays separate.
            other_product = await _serial_product(client, headers, store_headers, name="Other History Serial")
            other_unit = await _sold_serial(client, store_headers, other_product)
            other = await client.get(f"/api/v1/serials/{other_unit['id']}", headers=store_headers)
            assert other.status_code == 200, other.text
            assert other.json()["repair_orders"] == []
            assert other.json()["warranty_claims"] == []
            assert other.json()["service_tickets"] == []

            missing = await client.get(f"/api/v1/serials/{uuid.uuid4()}", headers=store_headers)
            assert missing.status_code == 404, missing.text
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])
