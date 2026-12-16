"""Starting a repair holds its quoted parts until collection or cancellation."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _job(client, store_headers) -> dict:
    created = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "MacBook Pro", "issue": "No power"})
    assert created.status_code == 201, created.text
    return created.json()


async def _quoted_part_job(client, store_headers, part: dict, price: str = "100.00", *, serial_number: str | None = None) -> dict:
    job = await _job(client, store_headers)
    body = {"kind": "part", "description": part["name"], "product_id": part["id"], "quantity": 1, "unit_price": price}
    if serial_number:
        body["serial_number"] = serial_number
    added = await client.post(f"/api/v1/repair-orders/{job['id']}/lines", headers=store_headers, json=body)
    assert added.status_code == 201, added.text
    assert (await client.post(f"/api/v1/repair-orders/{job['id']}/quote", headers=store_headers)).status_code == 200
    approved = await client.post(f"/api/v1/repair-orders/{job['id']}/approve", headers=store_headers)
    assert approved.status_code == 200, approved.text
    return approved.json()


async def _stock(client, store_headers, product_id: str) -> Decimal:
    rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
    return Decimal(str(next(row for row in rows if row["product_id"] == product_id)["on_hand"]))


@pytest.mark.asyncio
async def test_starting_a_repair_holds_its_parts_and_cancel_releases_them() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Part Hold", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            part = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"Screen {uuid.uuid4().hex[:6]}", "sku": f"SC-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "10.00", "opening_stock": 1},
                )
            ).json()

            first = await _quoted_part_job(client, store_headers, part)
            # Quoting and approving do not touch stock; starting the work does.
            assert await _stock(client, store_headers, part["id"]) == Decimal("1")
            started = await client.post(f"/api/v1/repair-orders/{first['id']}/start", headers=store_headers)
            assert started.status_code == 200, started.text
            assert await _stock(client, store_headers, part["id"]) == Decimal("0")

            # A second job cannot start on the part held by the first.
            second = await _quoted_part_job(client, store_headers, part)
            blocked = await client.post(f"/api/v1/repair-orders/{second['id']}/start", headers=store_headers)
            assert blocked.status_code == 409, blocked.text
            assert "stock" in blocked.json()["detail"].lower()
            still_approved = (await client.get(f"/api/v1/repair-orders/{second['id']}", headers=store_headers)).json()
            assert still_approved["status"] == "approved"

            # Cancelling the first releases the hold; the second can start.
            cancelled = await client.post(f"/api/v1/repair-orders/{first['id']}/cancel", headers=store_headers)
            assert cancelled.status_code == 200, cancelled.text
            assert await _stock(client, store_headers, part["id"]) == Decimal("1")
            assert (await client.post(f"/api/v1/repair-orders/{second['id']}/start", headers=store_headers)).status_code == 200
            assert await _stock(client, store_headers, part["id"]) == Decimal("0")

            assert (await client.post(f"/api/v1/repair-orders/{second['id']}/ready", headers=store_headers)).status_code == 200
            collected = await client.post(f"/api/v1/repair-orders/{second['id']}/collect", headers=store_headers, json={"payment_method": "cash"})
            assert collected.status_code == 200, collected.text
            assert collected.json()["order_id"]
            assert await _stock(client, store_headers, part["id"]) == Decimal("0")

            # The hold is not a write-off; the sale carries the cost of goods.
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["write_offs"]) == Decimal("0.00")
            assert Decimal(pnl["cost_of_goods"]) == Decimal("10.00")
            assert Decimal(pnl["net_revenue"]) == Decimal("110.00")

            movements = (await client.get("/api/v1/inventory/movements", headers=store_headers, params={"product_id": part["id"]})).json()
            types = [row["movement_type"] for row in movements]
            assert "repair_reservation" in types
            assert "repair_reservation_release" in types
            assert "sale" in types
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_serialised_part_unit_is_reserved_on_start_and_released_on_cancel() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Hold", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            part = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Logic board", "sku": f"LB-{uuid.uuid4().hex[:8]}", "price": "80.00", "cost_price": "50.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
                )
            ).json()
            serials = []
            for _ in range(2):
                added = await client.post(
                    f"/api/v1/products/{part['id']}/serials",
                    headers=store_headers,
                    json={"serials": [{"serial_number": f"P-{uuid.uuid4().hex[:8]}", "cost_price": "50.00"}]},
                )
                assert added.status_code == 201, added.text
                serials.append(added.json()[0]["serial_number"])
            first_serial, second_serial = serials

            async def serial_status(number: str) -> str:
                rows = (await client.get(f"/api/v1/products/{part['id']}/serials", headers=store_headers)).json()
                return next(row for row in rows if row["serial_number"] == number)["status"]

            job = await _quoted_part_job(client, store_headers, part, "80.00", serial_number=first_serial)
            assert (await client.post(f"/api/v1/repair-orders/{job['id']}/start", headers=store_headers)).status_code == 200
            assert await serial_status(first_serial) == "reserved"
            assert (await client.post(f"/api/v1/repair-orders/{job['id']}/ready", headers=store_headers)).status_code == 200
            collected = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={"payment_method": "cash"})
            assert collected.status_code == 200, collected.text
            assert await serial_status(first_serial) == "sold"
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["cost_of_goods"]) == Decimal("50.00")

            # Cancelling a started job puts its reserved serial back on the shelf.
            other = await _quoted_part_job(client, store_headers, part, "80.00", serial_number=second_serial)
            assert (await client.post(f"/api/v1/repair-orders/{other['id']}/start", headers=store_headers)).status_code == 200
            assert await serial_status(second_serial) == "reserved"
            assert (await client.post(f"/api/v1/repair-orders/{other['id']}/cancel", headers=store_headers)).status_code == 200
            assert await serial_status(second_serial) == "in_stock"
    finally:
        await cleanup_company(company_id, [email] if email else [])
