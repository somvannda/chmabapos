"""Store changes append a cursor row so every open till can refresh live."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import _store_event_stream
from app.db import SessionLocal
from app.main import app
from app.models import StoreEvent
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _last_event(store_id: str) -> StoreEvent | None:
    async with SessionLocal() as db:
        return (
            await db.execute(
                select(StoreEvent)
                .where(StoreEvent.store_id == uuid.UUID(store_id))
                .order_by(StoreEvent.seq.desc())
                .limit(1)
            )
        ).scalar_one_or_none()


@pytest.mark.asyncio
async def test_successful_store_mutation_appends_event_and_reads_do_not() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Events Store", "Main Counter", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            store_id = ctx["store_id"]
            headers = ctx["store_headers"]

            created = await client.post(
                "/api/v1/products",
                headers=headers,
                json={"name": "Live Unit", "sku": f"LIVE-{uuid.uuid4().hex[:8]}", "price": "12.00"},
            )
            assert created.status_code == 201, created.text
            product_id = created.json()["id"]

            event = await _last_event(store_id)
            assert event is not None
            assert event.path == "/api/v1/products"
            assert event.method == "POST"

            # A read must not move the cursor the tills are following.
            before = event.seq
            fetched = await client.get("/api/v1/products", headers=headers)
            assert fetched.status_code == 200, fetched.text
            assert (await _last_event(store_id)).seq == before

            patched = await client.patch(f"/api/v1/products/{product_id}", headers=headers, json={"price": "13.00"})
            assert patched.status_code == 200, patched.text
            updated = await _last_event(store_id)
            assert updated is not None and updated.seq > before
            assert updated.path == f"/api/v1/products/{product_id}"
            assert updated.method == "PATCH"

            # The stream replays changes after the cursor the client last saw.
            stream = _store_event_stream(after_seq=before, store_id=uuid.UUID(store_id))
            try:
                assert (await anext(stream)).startswith(": connected")
                ready = await anext(stream)
                assert ready.startswith("event: ready")
                changed = await anext(stream)
                assert "event: changed" in changed
                assert f'"seq": {updated.seq}' in changed
            finally:
                await stream.aclose()
    finally:
        await cleanup_company(company_id or "", [email] if email else [])
