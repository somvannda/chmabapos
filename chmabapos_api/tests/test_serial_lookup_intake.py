"""The serial lookup feeds the serial-drawer repair intake: serial, customer and unit type."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_serial_lookup_carries_customer_and_opens_a_prefilled_repair() -> None:
    company_id: str | None = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Intake", "Main", plan="starter")
            company_id = ctx["company_id"]
            emails = [ctx["email"]]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Sokha Customer"})
            assert customer.status_code == 201, customer.text
            customer_id = customer.json()["id"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": f"Intake Serial {uuid.uuid4().hex[:6]}", "sku": f"IS-{uuid.uuid4().hex[:8]}", "price": "900.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product = product.json()
            serial_number = f"SN-{uuid.uuid4().hex[:10]}"
            added = await client.post(
                f"/api/v1/products/{product['id']}/serials",
                headers=store_headers,
                json={"serials": [{"serial_number": serial_number, "cost_price": "600.00", "customer_warranty_months": 12}]},
            )
            assert added.status_code == 201, added.text
            sold = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"customer_id": customer_id, "items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"},
            )
            assert sold.status_code == 201, sold.text

            lookup = await client.get("/api/v1/serials", headers=store_headers, params={"query": serial_number})
            assert lookup.status_code == 200, lookup.text
            row = next(entry for entry in lookup.json() if entry["serial_number"] == serial_number)
            assert row["customer_id"] == customer_id
            assert row["customer_name"] == "Sokha Customer"
            assert row["order_number"]
            assert row["status"] == "sold"
            assert row["customer_warranty_until"]

            # The drawer intake posts the looked-up serial and its customer.
            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": row["product_name"], "issue": "Screen flicker", "serial_id": row["id"], "customer_id": row["customer_id"]},
            )
            assert created.status_code == 201, created.text
            job = created.json()
            assert job["serial_id"] == row["id"]
            assert job["serial_number"] == serial_number
            assert job["customer_name"] == "Sokha Customer"
            assert job["shop_owned"] is False
            assert job["service_ticket_id"]

            # An unsold in-stock unit from the same lookup opens a shop-owned job.
            stock_number = f"SN-{uuid.uuid4().hex[:10]}"
            stocked = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": stock_number, "cost_price": "600.00"}]})
            assert stocked.status_code == 201, stocked.text
            stock_row = next(entry for entry in (await client.get("/api/v1/serials", headers=store_headers, params={"query": stock_number})).json() if entry["serial_number"] == stock_number)
            assert stock_row["status"] == "in_stock"
            assert stock_row["customer_id"] is None
            refurb = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": stock_row["product_name"], "issue": "Refurbish", "serial_id": stock_row["id"]},
            )
            assert refurb.status_code == 201, refurb.text
            assert refurb.json()["shop_owned"] is True
    finally:
        await cleanup_company(company_id, emails if company_id else [])
