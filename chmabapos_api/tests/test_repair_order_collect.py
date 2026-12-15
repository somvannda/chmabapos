"""Collecting a repair invoices the approved quote and takes the money."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _products(client, headers, store_headers) -> tuple[dict, dict]:
    service = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "99.00", "track_inventory": False},
    )
    assert service.status_code == 201, service.text
    part = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Repair part {uuid.uuid4().hex[:6]}", "sku": f"RP-{uuid.uuid4().hex[:8]}", "price": "120.00", "cost_price": "70.00", "opening_stock": 3},
    )
    assert part.status_code == 201, part.text
    return service.json(), part.json()


async def _ready_job(client, store_headers, part: dict) -> dict:
    job = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "MacBook Pro", "issue": "No power"})
    assert job.status_code == 201, job.text
    job_id = job.json()["id"]
    labour = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "80.00"})
    assert labour.status_code == 201, labour.text
    part_line = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "part", "description": "Battery", "quantity": 1, "unit_price": "120.00", "product_id": part["id"]})
    assert part_line.status_code == 201, part_line.text
    for action in ("quote", "approve", "start", "ready"):
        response = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
        assert response.status_code == 200, response.text
    return (await client.get(f"/api/v1/repair-orders/{job_id}", headers=store_headers)).json()


@pytest.mark.asyncio
async def test_collect_invoices_the_approved_quote_and_takes_payment() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Collect", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            service, part = await _products(client, headers, store_headers)
            job = await _ready_job(client, store_headers, part)
            assert Decimal(str(job["quote_total"])) == Decimal("200.00")

            # A stocked product cannot bill labour.
            wrong_product = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={"labour_product_id": part["id"]})
            assert wrong_product.status_code == 400, wrong_product.text
            # The first collection must name the labour product.
            missing = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={})
            assert missing.status_code == 400, missing.text

            collected = await client.post(
                f"/api/v1/repair-orders/{job['id']}/collect",
                headers=store_headers,
                json={"labour_product_id": service["id"], "payment_method": "cash"},
            )
            assert collected.status_code == 200, collected.text
            body = collected.json()
            assert body["status"] == "collected"
            assert body["order_id"]
            assert body["collected_at"]
            assert body["events"][-1]["to_status"] == "collected"
            assert "invoice" in (body["events"][-1]["note"] or "").lower()

            # The invoice charges the approved quote, not the catalogue price.
            invoice = (await client.get(f"/api/v1/orders/{body['order_id']}", headers=store_headers)).json()
            assert invoice["status"] == "paid"
            prices = sorted(Decimal(str(item["unit_price"])) for item in invoice["items"])
            assert prices == [Decimal("80.00"), Decimal("120.00")]
            assert Decimal(str(invoice["subtotal"])) == Decimal("200.00")
            assert Decimal(str(invoice["total"])) == Decimal("220.00")  # 10% service tax

            # The part left the shelf and its cost is the sale's cost of goods.
            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == part["id"])["on_hand"])) == Decimal("2")
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["cost_of_goods"]) == Decimal("70.00")
            assert Decimal(pnl["net_revenue"]) == Decimal("220.00")

            # The labour product is remembered for the next repair.
            stores = (await client.get("/api/v1/stores", headers=headers)).json()
            store = next(row for row in stores if row["id"] == ctx["store_id"])
            assert (store.get("preferences") or {}).get("repair_service_product_id") == service["id"]

            again = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={})
            assert again.status_code == 400
    finally:
        await cleanup_company(company_id, [email] if email else [])
