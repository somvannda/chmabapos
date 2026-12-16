"""A repair for a shop-owned unit returns it to stock with parts capitalised."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers, *, price: str = "1200.00") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Shop Serial {uuid.uuid4().hex[:6]}", "sku": f"SS-{uuid.uuid4().hex[:8]}", "price": price, "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _add_serial(client, store_headers, product: dict, *, cost: str) -> dict:
    number = f"SN-{uuid.uuid4().hex[:10]}"
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": number, "cost_price": cost}]})
    assert added.status_code == 201, added.text
    return next(row for row in added.json() if row["serial_number"] == number)


async def _serial(client, store_headers, product_id: str, serial_number: str) -> dict:
    rows = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
    return next(row for row in rows if row["serial_number"] == serial_number)


async def _on_hand(client, store_headers, product_id: str) -> Decimal:
    rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
    return Decimal(str(next(row for row in rows if row["product_id"] == product_id)["on_hand"]))


async def _pnl(client, headers) -> dict:
    response = await client.get("/api/v1/reports/profit-loss", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_shop_owned_repair_returns_to_stock_and_capitalises_parts_into_refurb_cost() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Shop Unit", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            target_product = await _serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, target_product, cost="900.00")
            # A warranty swap returns the unit to the shop at zero basis, defective.
            marked = await client.patch(f"/api/v1/serials/{faulty['id']}", headers=store_headers, json={"status": "defective", "cost_price": "0.00"})
            assert marked.status_code == 200, marked.text
            assert await _on_hand(client, store_headers, target_product["id"]) == Decimal("0")

            part = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"Repair part {uuid.uuid4().hex[:6]}", "sku": f"RP-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "70.00", "opening_stock": 5},
                )
            ).json()
            serial_part_product = await _serial_product(client, headers, store_headers, price="300.00")
            serial_part_unit = await _add_serial(client, store_headers, serial_part_product, cost="30.00")

            # Typing an existing shop-owned serial links the job to that unit.
            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "MacBook Pro 14", "issue": "Board failure", "serial_number": faulty["serial_number"]},
            )
            assert created.status_code == 201, created.text
            job = created.json()
            assert job["shop_owned"] is True
            assert job["serial_id"] == faulty["id"]
            job_id = job["id"]

            lines = [
                {"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "80.00"},
                {"kind": "part", "description": "Screws kit", "quantity": 2, "unit_price": "100.00", "product_id": part["id"]},
                {"kind": "part", "description": "Logic board", "quantity": 1, "unit_price": "50.00", "product_id": serial_part_product["id"], "serial_number": serial_part_unit["serial_number"]},
            ]
            for line in lines:
                added = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json=line)
                assert added.status_code == 201, added.text
            for action in ("quote", "approve", "start", "ready"):
                moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert moved.status_code == 200, moved.text
            # Held at start: non-serial stock is down and the serial unit is reserved.
            assert await _on_hand(client, store_headers, part["id"]) == Decimal("3")
            assert (await _serial(client, store_headers, serial_part_product["id"], serial_part_unit["serial_number"]))["status"] == "reserved"

            # A shop-owned unit is never invoiced to a customer.
            refused = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"payment_method": "cash"})
            assert refused.status_code == 400, refused.text

            returned = await client.post(f"/api/v1/repair-orders/{job_id}/return-to-stock", headers=store_headers, json={})
            assert returned.status_code == 200, returned.text
            body = returned.json()
            assert body["status"] == "returned_to_stock"
            assert body["collected_at"]
            assert body["order_id"] is None
            assert body["service_ticket_id"]
            assert body["events"][-1]["to_status"] == "returned_to_stock"
            assert "Returned to stock" in body["events"][-1]["note"]
            assert "170.00" in body["events"][-1]["note"]
            part_lines = {line["description"]: line for line in body["lines"]}
            assert Decimal(str(part_lines["Screws kit"]["unit_cost"])) == Decimal("70.00")
            assert Decimal(str(part_lines["Logic board"]["unit_cost"])) == Decimal("30.00")
            assert part_lines["Board repair"]["unit_cost"] is None
            assert all(line["stock_consumed"] for line in part_lines.values() if line["kind"] == "part")

            # The unit is back on the shelf with the parts' cost as its basis.
            restored = await _serial(client, store_headers, target_product["id"], faulty["serial_number"])
            assert restored["status"] == "in_stock"
            assert Decimal(str(restored["cost_price"])) == Decimal("0.00")
            assert Decimal(str(restored["refurb_cost"])) == Decimal("170.00")
            assert await _on_hand(client, store_headers, target_product["id"]) == Decimal("1")
            # Parts were consumed, not returned.
            assert await _on_hand(client, store_headers, part["id"]) == Decimal("3")
            consumed_part = await _serial(client, store_headers, serial_part_product["id"], serial_part_unit["serial_number"])
            assert consumed_part["status"] == "sold"
            assert await _on_hand(client, store_headers, serial_part_product["id"]) == Decimal("0")

            # The serial's service panel carries the resolved repair ticket.
            tickets = (await client.get(f"/api/v1/serials/{faulty['id']}/tickets", headers=store_headers)).json()
            assert len(tickets) == 1
            assert tickets[0]["id"] == body["service_ticket_id"]
            assert tickets[0]["status"] == "resolved"
            assert Decimal(str(tickets[0]["cost"])) == Decimal("170.00")

            # No revenue or expense yet; the repair is carried on the unit.
            before = await _pnl(client, headers)
            assert Decimal(before["net_revenue"]) == Decimal("0.00")
            assert Decimal(before["cost_of_goods"]) == Decimal("0.00")

            # Reselling the repaired unit recovers the capitalised repair only.
            sold = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": target_product["id"], "quantity": 1, "serial_numbers": [faulty["serial_number"]]}], "payment_method": "cash"},
            )
            assert sold.status_code == 201, sold.text
            after = await _pnl(client, headers)
            assert Decimal(after["cost_of_goods"]) == Decimal("170.00")
            assert Decimal(after["net_revenue"]) == Decimal(str(sold.json()["total"]))
            assert Decimal(after["gross_profit"]) == Decimal(str(sold.json()["total"])) - Decimal("170.00")

            # Terminal: cannot be returned twice or collected afterwards.
            again = await client.post(f"/api/v1/repair-orders/{job_id}/return-to-stock", headers=store_headers)
            assert again.status_code == 400, again.text
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])


@pytest.mark.asyncio
async def test_customer_repair_cannot_be_returned_to_stock_and_sold_serial_is_not_shop_owned() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Customer Unit", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            sold_unit = await _add_serial(client, store_headers, product, cost="900.00")
            sold = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [sold_unit["serial_number"]]}], "payment_method": "cash"},
            )
            assert sold.status_code == 201, sold.text
            service = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
            )
            assert service.status_code == 201, service.text

            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "MacBook Pro 14", "issue": "Keyboard", "serial_number": sold_unit["serial_number"]},
            )
            assert created.status_code == 201, created.text
            job = created.json()
            assert job["shop_owned"] is False
            assert job["serial_id"] == sold_unit["id"]
            job_id = job["id"]
            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Keyboard", "quantity": 1, "unit_price": "60.00"})
            for action in ("quote", "approve", "start", "ready"):
                moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert moved.status_code == 200, moved.text

            refused = await client.post(f"/api/v1/repair-orders/{job_id}/return-to-stock", headers=store_headers)
            assert refused.status_code == 400, refused.text
            assert "shop-owned" in refused.json()["detail"].lower()

            collected = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"labour_product_id": service.json()["id"], "payment_method": "cash"})
            assert collected.status_code == 200, collected.text
            assert collected.json()["status"] == "collected"
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])
