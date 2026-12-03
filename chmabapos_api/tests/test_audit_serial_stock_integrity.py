"""The read-only serial/balance integrity audit."""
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
SCRIPT = BACKEND_ROOT / "scripts" / "audit_serial_stock_integrity.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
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


async def _set_balance(store_id: str, product_id: str, value: int) -> None:
    async with SessionLocal() as db:
        await db.execute(
            text(
                """
                UPDATE inventory_balances
                SET on_hand = :value
                WHERE store_id = :store_id AND product_id = :product_id
                """
            ),
            {"value": value, "store_id": store_id, "product_id": product_id},
        )
        await db.commit()


@pytest.mark.asyncio
async def test_audit_reports_a_serial_balance_mismatch_and_passes_when_clean() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Integrity Audit Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={"name": "Integrity Laptop", "sku": f"IA-{uuid.uuid4().hex[:8]}", "price": "1000.00", "opening_stock": 0, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            serials = [f"IA-{uuid.uuid4().hex[:8]}" for _ in range(2)]
            added = await client.post(
                f"/api/v1/products/{product_id}/serials",
                headers=ctx["store_headers"],
                json={"serials": [{"serial_number": number} for number in serials]},
            )
            assert added.status_code == 201, added.text

            clean = _run("--company-id", company_id, "--strict")
            assert clean.returncode == 0, clean.stdout or clean.stderr
            assert "No serial/balance mismatches" in clean.stdout

            # Simulate a stale balance without moving a serial.
            await _set_balance(ctx["store_id"], product_id, 3)
            dirty = _run("--company-id", company_id, "--strict")
            assert dirty.returncode == 1, dirty.stdout or dirty.stderr
            assert "Integrity Laptop" in dirty.stdout
            assert "difference 1.000" in dirty.stdout

            await _set_balance(ctx["store_id"], product_id, 2)
            fixed = _run("--company-id", company_id, "--strict")
            assert fixed.returncode == 0, fixed.stdout or fixed.stderr
    finally:
        await cleanup_company(company_id, [email] if email else [])
