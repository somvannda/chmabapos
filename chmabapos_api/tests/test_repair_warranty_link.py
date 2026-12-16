"""An open repair that turns out to be warranty work links a claim and closes without an invoice."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers, *, name: str = "Warranty Repair Serial") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": name, "sku": f"WR-{uuid.uuid4().hex[:8]}", "price": "800.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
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


async def _claim(client, store_headers, serial_id: str) -> dict:
    created = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial_id, "issue": "Battery swelling"})
    assert created.status_code == 201, created.text
    return created.json()


async def _pnl(client, headers) -> dict:
    response = await client.get("/api/v1/reports/profit-loss", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_repair_closes_as_warranty_work_without_an_invoice() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Warranty Link", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            sold = await _sold_serial(client, store_headers, product)
            claim = await _claim(client, store_headers, sold["id"])

            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "Phone X", "issue": "Battery swelling", "serial_number": sold["serial_number"]},
            )
            assert created.status_code == 201, created.text
            job = created.json()
            assert job["shop_owned"] is False
            assert job["serial_id"] == sold["id"]
            job_id = job["id"]
            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Battery check", "quantity": 1, "unit_price": "30.00"})
            quoted = await client.post(f"/api/v1/repair-orders/{job_id}/quote", headers=store_headers)
            assert quoted.status_code == 200, quoted.text

            linked = await client.post(f"/api/v1/repair-orders/{job_id}/warranty", headers=store_headers, json={"claim_id": claim["id"]})
            assert linked.status_code == 200, linked.text
            body = linked.json()
            assert body["status"] == "warranty"
            assert body["warranty_claim_id"] == claim["id"]
            assert body["order_id"] is None
            assert body["completed_at"]
            assert body["events"][-1]["from_status"] == "quoted"
            assert body["events"][-1]["to_status"] == "warranty"
            assert claim["claim_number"] in body["events"][-1]["note"]

            # Closed without an invoice; it cannot be collected or cancelled now.
            refused = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"payment_method": "cash"})
            assert refused.status_code == 400, refused.text
            no_cancel = await client.post(f"/api/v1/repair-orders/{job_id}/cancel", headers=store_headers)
            assert no_cancel.status_code == 400, no_cancel.text
            listed = (await client.get("/api/v1/repair-orders", headers=store_headers, params={"status": "warranty"})).json()
            assert [row["id"] for row in listed] == [job_id]

            before = await _pnl(client, headers)
            baseline_revenue = Decimal(before["net_revenue"])
            baseline_cogs = Decimal(before["cost_of_goods"])
            assert baseline_revenue > 0
            assert Decimal(before["warranty_claims"]) == Decimal("0.00")

            # The claim itself follows the existing warranty rules: resolving it
            # records the repair expense, still with no repair-job revenue.
            resolved = await client.post(f"/api/v1/warranty-claims/{claim['id']}/resolve", headers=store_headers, json={"resolution": "repair", "cost": "25.00", "note": "Battery replaced"})
            assert resolved.status_code == 200, resolved.text
            assert resolved.json()["status"] == "repaired"
            after = await _pnl(client, headers)
            assert Decimal(after["net_revenue"]) == baseline_revenue
            assert Decimal(after["cost_of_goods"]) == baseline_cogs
            assert Decimal(after["warranty_claims"]) == Decimal("25.00")
            still = (await client.get(f"/api/v1/repair-orders/{job_id}", headers=store_headers)).json()
            assert still["status"] == "warranty"
            assert still["warranty_claim_id"] == claim["id"]
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])


@pytest.mark.asyncio
async def test_warranty_link_releases_held_parts_and_guards_claim_matches() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Warranty Guards", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            sold = await _sold_serial(client, store_headers, product)
            claim = await _claim(client, store_headers, sold["id"])
            other_product = await _serial_product(client, headers, store_headers, name="Other Warranty Serial")
            other_sold = await _sold_serial(client, store_headers, other_product)
            other_claim = await _claim(client, store_headers, other_sold["id"])

            part = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": f"Repair part {uuid.uuid4().hex[:6]}", "sku": f"RP-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "70.00", "opening_stock": 2},
            )
            assert part.status_code == 201, part.text
            part_id = part.json()["id"]

            created = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "Phone X", "issue": "No power", "serial_number": sold["serial_number"]},
            )
            assert created.status_code == 201, created.text
            job_id = created.json()["id"]
            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "part", "description": "Battery", "quantity": 1, "unit_price": "100.00", "product_id": part_id})
            for action in ("quote", "approve", "start"):
                moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
                assert moved.status_code == 200, moved.text
            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == part_id)["on_hand"])) == Decimal("1")

            # A different unit's claim cannot close this job.
            mismatch = await client.post(f"/api/v1/repair-orders/{job_id}/warranty", headers=store_headers, json={"claim_id": other_claim["id"]})
            assert mismatch.status_code == 400, mismatch.text
            assert "different unit" in mismatch.json()["detail"].lower()

            # Closing as warranty releases the held part back to the shelf.
            linked = await client.post(f"/api/v1/repair-orders/{job_id}/warranty", headers=store_headers, json={"claim_id": claim["id"]})
            assert linked.status_code == 200, linked.text
            assert linked.json()["status"] == "warranty"
            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == part_id)["on_hand"])) == Decimal("2")

            # The same claim cannot be attached to a second job.
            second = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"device_description": "Phone X", "issue": "No power", "serial_number": sold["serial_number"]},
            )
            assert second.status_code == 201, second.text
            second_id = second.json()["id"]
            duplicate = await client.post(f"/api/v1/repair-orders/{second_id}/warranty", headers=store_headers, json={"claim_id": claim["id"]})
            assert duplicate.status_code == 409, duplicate.text

            # A job that is not linked to the claimed unit (no serial) is refused.
            walk_in = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Laptop", "issue": "Screen"})
            assert walk_in.status_code == 201, walk_in.text
            no_serial = await client.post(f"/api/v1/repair-orders/{walk_in.json()['id']}/warranty", headers=store_headers, json={"claim_id": claim["id"]})
            assert no_serial.status_code == 400, no_serial.text

            # A denied claim cannot take a repair job.
            denied_claim = await _claim(client, store_headers, sold["id"])
            denied = await client.post(f"/api/v1/warranty-claims/{denied_claim['id']}/decide", headers=store_headers, json={"approve": False})
            assert denied.status_code == 200, denied.text
            third = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "Phone X", "issue": "No power", "serial_number": sold["serial_number"]})
            assert third.status_code == 201, third.text
            denied_link = await client.post(f"/api/v1/repair-orders/{third.json()['id']}/warranty", headers=store_headers, json={"claim_id": denied_claim["id"]})
            assert denied_link.status_code == 400, denied_link.text
            assert "denied" in denied_link.json()["detail"].lower()

            # A closed repair cannot be reopened as warranty.
            cancelled = await client.post(f"/api/v1/repair-orders/{third.json()['id']}/cancel", headers=store_headers)
            assert cancelled.status_code == 200, cancelled.text
            closed_link = await client.post(f"/api/v1/repair-orders/{third.json()['id']}/warranty", headers=store_headers, json={"claim_id": denied_claim["id"]})
            assert closed_link.status_code == 400, closed_link.text
    finally:
        await cleanup_company(company_id, [email] if email and company_id else [])
