"""A repair line can quote an exact serialised part unit."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _setup_products(client, headers, store_headers) -> tuple[dict, list[dict], dict]:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    part = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": "Logic board", "sku": f"LB-{uuid.uuid4().hex[:8]}", "price": "300.00", "cost_price": "200.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert part.status_code == 201, part.text
    serials = []
    for cost in ("180.00", "180.00"):
        added = await client.post(
            f"/api/v1/products/{part.json()['id']}/serials",
            headers=store_headers,
            json={"serials": [{"serial_number": f"PART-{uuid.uuid4().hex[:8]}", "cost_price": cost}]},
        )
        assert added.status_code == 201, added.text
        serials.extend(added.json())
    service = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
    )
    assert service.status_code == 201, service.text
    plain = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Plain part {uuid.uuid4().hex[:6]}", "sku": f"PL-{uuid.uuid4().hex[:8]}", "price": "50.00", "cost_price": "10.00", "opening_stock": 2},
    )
    assert plain.status_code == 201, plain.text
    return part.json(), serials, {"service": service.json(), "plain": plain.json()}


async def _job(client, store_headers) -> dict:
    created = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "MacBook Pro", "issue": "No power"})
    assert created.status_code == 201, created.text
    return created.json()


@pytest.mark.asyncio
async def test_serialised_part_is_quoted_validated_and_sold_at_collect() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Parts", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            part, serials, extras = await _setup_products(client, headers, store_headers)
            first_serial, second_serial = serials[0]["serial_number"], serials[1]["serial_number"]
            job = await _job(client, store_headers)
            job_id = job["id"]

            base_line = {"kind": "part", "description": "Logic board", "product_id": part["id"], "unit_price": "300.00"}
            missing = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json=base_line)
            assert missing.status_code == 400, missing.text
            assert "serial" in missing.json()["detail"].lower()
            too_many = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={**base_line, "quantity": 2, "serial_number": first_serial})
            assert too_many.status_code == 400, too_many.text
            unknown = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={**base_line, "serial_number": "NOPE"})
            assert unknown.status_code == 404, unknown.text
            not_serialised = await client.post(
                f"/api/v1/repair-orders/{job_id}/lines",
                headers=store_headers,
                json={"kind": "part", "description": "Plain", "product_id": extras["plain"]["id"], "unit_price": "50.00", "serial_number": "X"},
            )
            assert not_serialised.status_code == 400, not_serialised.text

            quoted_line = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={**base_line, "quantity": 1, "serial_number": first_serial})
            assert quoted_line.status_code == 201, quoted_line.text
            line = next(row for row in quoted_line.json()["lines"] if row["product_id"] == part["id"])
            assert line["serial_number"] == first_serial
            labour = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
            assert labour.status_code == 201, labour.text

            # The same unit cannot sit on two open jobs.
            other = await _job(client, store_headers)
            taken = await client.post(f"/api/v1/repair-orders/{other['id']}/lines", headers=store_headers, json={**base_line, "quantity": 1, "serial_number": first_serial})
            assert taken.status_code == 409, taken.text
            spare = await client.post(f"/api/v1/repair-orders/{other['id']}/lines", headers=store_headers, json={**base_line, "quantity": 1, "serial_number": second_serial})
            assert spare.status_code == 201, spare.text

            for action in ("quote", "approve", "start", "ready"):
                response = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert response.status_code == 200, response.text
            collected = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"labour_product_id": extras["service"]["id"]})
            assert collected.status_code == 200, collected.text
            invoice = (await client.get(f"/api/v1/orders/{collected.json()['order_id']}", headers=store_headers)).json()
            boarded = next(item for item in invoice["items"] if item["product_id"] == part["id"])
            assert boarded["serials"] == [first_serial]
            assert Decimal(str(invoice["subtotal"])) == Decimal("360.00")

            serial_row = next(row for row in (await client.get(f"/api/v1/products/{part['id']}/serials", headers=store_headers)).json() if row["serial_number"] == first_serial)
            assert serial_row["status"] == "sold"
            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == part["id"])["on_hand"])) == Decimal("1")
            # The serialised unit's own cost (180) is the cost of goods, not the catalogue cost (200).
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["cost_of_goods"]) == Decimal("180.00")

            # A sold unit cannot be quoted on a new job.
            third = await _job(client, store_headers)
            sold = await client.post(f"/api/v1/repair-orders/{third['id']}/lines", headers=store_headers, json={**base_line, "quantity": 1, "serial_number": first_serial})
            assert sold.status_code == 409, sold.text
    finally:
        await cleanup_company(company_id, [email] if email else [])
