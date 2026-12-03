"""The one-off repair script for a serial released by an expired KHQR."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = BACKEND_ROOT / "scripts" / "repair_late_khqr_serial.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        # The CI API job exports SYNC_DATABASE_URL; local runs fall back to the
        # same URL the test session itself uses.
        "SYNC_DATABASE_URL": os.environ.get("SYNC_DATABASE_URL") or settings.sync_database_url,
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


async def _serial_state(serial_number: str) -> tuple[str, str | None, object]:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                text("SELECT status, order_item_id, sold_at FROM product_serials WHERE serial_number = :number"),
                {"number": serial_number},
            )
        ).one()
    return row[0], str(row[1]) if row[1] else None, row[2]


@pytest.mark.asyncio
async def test_repair_script_links_a_released_serial_to_its_paid_order() -> None:
    email = None
    company_id = None
    serial = f"REPAIR-{uuid.uuid4().hex[:8]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Repair Script Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={"name": "Repair Laptop", "sku": f"RP-{uuid.uuid4().hex[:8]}", "price": "1500.00", "opening_stock": 0, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            added = await client.post(f"/api/v1/products/{product_id}/serials", headers=ctx["store_headers"], json={"serials": [{"serial_number": serial}]})
            assert added.status_code == 201, added.text
            order = await client.post(
                "/api/v1/orders",
                headers=ctx["store_headers"],
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text
            body = order.json()
            assert body["status"] == "paid"

            # Simulate the historical bug: the expired order released the unit
            # and the late completion never reattached it.
            async with SessionLocal() as db:
                await db.execute(
                    text("UPDATE product_serials SET status = 'in_stock', order_item_id = NULL, sold_at = NULL WHERE serial_number = :number"),
                    {"number": serial},
                )
                await db.commit()
            assert (await _serial_state(serial))[0] == "in_stock"

            dry = _run("--order-number", body["order_number"], "--serial", serial)
            assert dry.returncode == 0, dry.stderr or dry.stdout
            assert "DRY RUN" in dry.stdout
            assert (await _serial_state(serial))[0] == "in_stock"

            applied = _run("--order-number", body["order_number"], "--serial", serial, "--apply")
            assert applied.returncode == 0, applied.stderr or applied.stdout
            assert "REPAIRED" in applied.stdout
            status, order_item_id, sold_at = await _serial_state(serial)
            assert status == "sold"
            assert order_item_id == body["items"][0]["id"]
            assert sold_at is not None

            again = _run("--order-number", body["order_number"], "--serial", serial, "--apply")
            assert again.returncode == 0, again.stderr or again.stdout
            assert "Already repaired" in again.stdout
    finally:
        await cleanup_company(company_id, [email] if email else [])
