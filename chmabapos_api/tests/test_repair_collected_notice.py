"""Collecting a repair emails the customer a collected notice with the invoice."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import EmailSend, RepairOrder
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _service_product(client, store_headers) -> dict:
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _ready_job(client, store_headers, customer_id: str) -> dict:
    created = await client.post(
        "/api/v1/repair-orders",
        headers=store_headers,
        json={"customer_id": customer_id, "device_description": "Phone X", "issue": "No power"},
    )
    assert created.status_code == 201, created.text
    job_id = created.json()["id"]
    line = await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
    assert line.status_code == 201, line.text
    for action in ("quote", "approve", "start", "ready"):
        moved = await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)
        assert moved.status_code == 200, moved.text
    return (await client.get(f"/api/v1/repair-orders/{job_id}", headers=store_headers)).json()


async def _collected_sends(recipient: str) -> list[EmailSend]:
    async with SessionLocal() as session:
        return list((await session.scalars(select(EmailSend).where(EmailSend.recipient_email == recipient, EmailSend.source == "repair_collected"))).all())


async def _public_token(job_id: str) -> str:
    async with SessionLocal() as session:
        return await session.scalar(select(RepairOrder.public_token).where(RepairOrder.id == uuid.UUID(job_id)))


@pytest.mark.asyncio
async def test_cash_collection_emails_the_collected_notice() -> None:
    company_id: str | None = None
    email: str | None = None
    customer_email = f"repair-collected-{uuid.uuid4().hex[:8]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Collected Mail", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Sokha", "email": customer_email})
            assert customer.status_code == 201, customer.text
            service = await _service_product(client, store_headers)
            job = await _ready_job(client, store_headers, customer.json()["id"])

            collected = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={"labour_product_id": service["id"], "payment_method": "cash"})
            assert collected.status_code == 200, collected.text
            invoice_number = (await client.get(f"/api/v1/orders/{collected.json()['order_id']}", headers=store_headers)).json()["order_number"]

            sends = await _collected_sends(customer_email)
            assert len(sends) == 1
            send = sends[0]
            assert send.status == "queued"
            assert job["job_number"] in send.subject
            assert job["job_number"] in send.body_html
            assert invoice_number in send.body_html
            token = await _public_token(job["id"])
            assert token and f"/repair/{token}" in send.body_html
            status_page = await client.get(f"/api/v1/public/repairs/{token}")
            assert status_page.status_code == 200, status_page.text
            assert status_page.json()["status"] == "collected"
    finally:
        await cleanup_company(company_id, [email, customer_email] if email and company_id else [customer_email])


@pytest.mark.asyncio
async def test_khqr_collection_notice_waits_for_settlement() -> None:
    company_id: str | None = None
    email: str | None = None
    customer_email = f"repair-collected-qr-{uuid.uuid4().hex[:8]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Collected QR", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            linked = await client.patch("/api/v1/company", headers=headers, json={"aba_payway_link": "https://link.payway.com.kh/ABAPAYpe518710Y"})
            assert linked.status_code == 200, linked.text
            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Sokha QR", "email": customer_email})
            assert customer.status_code == 201, customer.text
            service = await _service_product(client, store_headers)
            job = await _ready_job(client, store_headers, customer.json()["id"])

            pending = await client.post(f"/api/v1/repair-orders/{job['id']}/collect", headers=store_headers, json={"labour_product_id": service["id"], "payment_method": "khqr"})
            assert pending.status_code == 200, pending.text
            assert pending.json()["status"] == "ready"
            assert await _collected_sends(customer_email) == []

            invoice = (await client.get(f"/api/v1/orders/{pending.json()['order_id']}", headers=store_headers)).json()
            external_id = invoice["payments"][0]["external_id"]
            done = await client.post(f"/api/v1/mock/chamabapay/{external_id}/complete")
            assert done.status_code == 204, done.text

            sends = await _collected_sends(customer_email)
            assert len(sends) == 1
            assert job["job_number"] in sends[0].subject
            assert job["job_number"] in sends[0].body_html
            assert invoice["order_number"] in sends[0].body_html
    finally:
        await cleanup_company(company_id, [email, customer_email] if email and company_id else [customer_email])
