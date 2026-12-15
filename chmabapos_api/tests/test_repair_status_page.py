"""A ready repair emails the customer a link that works without a login."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import EmailSend, RepairOrder
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _public_token(job_id: str) -> str:
    async with SessionLocal() as session:
        return await session.scalar(select(RepairOrder.public_token).where(RepairOrder.id == uuid.UUID(job_id)))


@pytest.mark.asyncio
async def test_ready_repair_emails_a_working_status_link() -> None:
    company_id: str | None = None
    email: str | None = None
    customer_email = f"repair-customer-{uuid.uuid4().hex[:8]}@example.com"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Status", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            store_headers = ctx["store_headers"]
            customer = await client.post("/api/v1/customers", headers=store_headers, json={"name": "Sokha", "email": customer_email})
            assert customer.status_code == 201, customer.text
            service = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Repair labour", "sku": f"SVC-{uuid.uuid4().hex[:8]}", "price": "60.00", "track_inventory": False},
            )
            assert service.status_code == 201, service.text

            job = await client.post(
                "/api/v1/repair-orders",
                headers=store_headers,
                json={"customer_id": customer.json()["id"], "device_description": "MacBook Pro", "issue": "No power", "promised_at": "2026-12-20T10:00:00Z"},
            )
            assert job.status_code == 201, job.text
            job_id = job.json()["id"]
            assert job.json()["status"] == "intake"
            await client.post(f"/api/v1/repair-orders/{job_id}/lines", headers=store_headers, json={"kind": "labour", "description": "Board repair", "quantity": 1, "unit_price": "60.00"})
            for action in ("quote", "approve", "start"):
                assert (await client.post(f"/api/v1/repair-orders/{job_id}/{action}", headers=store_headers)).status_code == 200
            ready = await client.post(f"/api/v1/repair-orders/{job_id}/ready", headers=store_headers)
            assert ready.status_code == 200, ready.text

            token = await _public_token(job_id)
            assert token

            # The customer got one transactional email containing the link.
            async with SessionLocal() as session:
                sends = (await session.scalars(select(EmailSend).where(EmailSend.recipient_email == customer_email, EmailSend.source == "repair_ready"))).all()
            assert len(sends) == 1
            assert token in sends[0].body_html

            public = await client.get(f"/api/v1/public/repairs/{token}")
            assert public.status_code == 200, public.text
            body = public.json()
            assert body["status"] == "ready"
            assert body["device_description"] == "MacBook Pro"
            assert body["job_number"] == ready.json()["job_number"]
            assert body["quote_total"] is not None and Decimal(str(body["quote_total"])) == Decimal("60.00")
            assert body["store_name"]
            assert "customer" not in body and "customer_id" not in body

            assert (await client.get("/api/v1/public/repairs/not-a-real-token")).status_code == 404

            # Collecting moves the public page to collected.
            collected = await client.post(f"/api/v1/repair-orders/{job_id}/collect", headers=store_headers, json={"labour_product_id": service.json()["id"]})
            assert collected.status_code == 200, collected.text
            after = (await client.get(f"/api/v1/public/repairs/{token}")).json()
            assert after["status"] == "collected"
            assert after["collected_at"]
    finally:
        await cleanup_company(company_id, [email, customer_email] if email else [customer_email])
