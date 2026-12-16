"""Collecting a repair by KHQR links the invoice now; the job is collected when paid."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _link_khqr(client, headers) -> None:
    linked = await client.patch("/api/v1/company", headers=headers, json={"aba_payway_link": "https://link.payway.com.kh/ABAPAYpe518710Y"})
    assert linked.status_code == 200, linked.text
    assert linked.json()["aba_payway_status"] == "active"


async def _stock(client, store_headers, product_id: str) -> Decimal:
    rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
    return Decimal(str(next(row for row in rows if row["product_id"] == product_id)["on_hand"]))


async def _ready_job(client, store_headers, part: dict, *, with_labour: dict | None = None) -> dict:
    job = await client.post("/api/v1/repair-orders", headers=store_headers, json={"device_description": "MacBook Pro", "issue": "No power"})
    assert job.status_code == 201, job.text
    job_id = job.json()["id"]
    added = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "part", "description": part["name"], "product_id": part["id"], "quantity": 1, "unit_price": "100.00"})
    assert added.status_code == 201, added.text
    if with_labour is not None:
        labour = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
        assert labour.status_code == 201, labour.text
    for action in ("quote", "approve", "start", "ready"):
        response = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
        assert response.status_code == 200, response.text
    return (await client.get(f"/api/v1/repair-orders/{job_id}", headers=store_headers)).json()


@pytest.mark.asyncio
async def test_qr_collection_marks_the_repair_collected_when_payment_settles() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair QR", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            await _link_khqr(client, headers)
            part = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"Screen {uuid.uuid4().hex[:6]}", "sku": f"SC-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "10.00", "opening_stock": 2},
                )
            ).json()
            service = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
                )
            ).json()
            job = await _ready_job(client, store_headers, part, with_labour=service)
            assert await _stock(client, store_headers, part["id"]) == Decimal("1")  # held at start

            collected = await client.post(
                f"/api/v1/repair-orders/{job['id']}/collect",
                headers=store_headers,
                json={"labour_product_id": service["id"], "payment_method": "khqr"},
            )
            assert collected.status_code == 200, collected.text
            body = collected.json()
            # The job stays ready with its invoice linked until the QR settles.
            assert body["status"] == "ready"
            assert body["order_id"]
            assert "qr" in (body["events"][-1]["note"] or "").lower()
            invoice = (await client.get(f"/api/v1/orders/{body['order_id']}", headers=store_headers)).json()
            assert invoice["status"] == "payment_pending"
            external_id = invoice["payments"][0]["external_id"]
            assert external_id
            # The hold was released for the invoice; stock is available until paid.
            assert await _stock(client, store_headers, part["id"]) == Decimal("2")

            blocked = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={"payment_method": "cash"})
            assert blocked.status_code == 409, blocked.text
            assert "awaiting payment" in blocked.json()["detail"].lower()
            blocked_cancel = await client.post(f"/api/v1/repair-orders/{job['id']}/cancel", headers=store_headers)
            assert blocked_cancel.status_code == 409, blocked_cancel.text

            done = await client.post(f"/api/v1/mock/chamabapay/{external_id}/complete")
            assert done.status_code == 204

            settled = (await client.get(f"/api/v1/repair-orders/{job['id']}", headers=store_headers)).json()
            assert settled["status"] == "collected"
            assert settled["collected_at"]
            assert settled["events"][-1]["to_status"] == "collected"
            assert "invoice" in (settled["events"][-1]["note"] or "").lower()
            assert await _stock(client, store_headers, part["id"]) == Decimal("1")
            pnl = (await client.get("/api/v1/reports/profit-loss", headers=store_headers)).json()
            assert Decimal(pnl["net_revenue"]) == Decimal("176.00")
            assert Decimal(pnl["cost_of_goods"]) == Decimal("10.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_pending_qr_invoice_can_be_cancelled_and_collected_another_way() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair QR Retry", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            await _link_khqr(client, headers)
            part = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"Battery {uuid.uuid4().hex[:6]}", "sku": f"BT-{uuid.uuid4().hex[:8]}", "price": "50.00", "cost_price": "10.00", "opening_stock": 1},
                )
            ).json()
            job = await _ready_job(client, store_headers, part)
            first = await client.post(
                f"/api/v1/repair-orders/{job['id']}/collect",
                headers=store_headers,
                json={"payment_method": "khqr"},
            )
            assert first.status_code == 200, first.text
            first_invoice = first.json()["order_id"]
            assert first_invoice

            cancelled = await client.post(f"/api/v1/orders/{first_invoice}/cancel", headers=store_headers, json={})
            assert cancelled.status_code == 200, cancelled.text
            assert cancelled.json()["status"] == "cancelled"

            retried = await client.post(
                f"/api/v1/repair-orders/{job['id']}/collect",
                headers=store_headers,
                json={"payment_method": "cash"},
            )
            assert retried.status_code == 200, retried.text
            final = retried.json()
            assert final["status"] == "collected"
            assert final["order_id"] and final["order_id"] != first_invoice
            assert await _stock(client, store_headers, part["id"]) == Decimal("0")
    finally:
        await cleanup_company(company_id, [email] if email else [])
