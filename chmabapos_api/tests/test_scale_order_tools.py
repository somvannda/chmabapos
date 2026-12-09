"""The synthetic order fixtures can be seeded and removed without touching real sales."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup

BACKEND_ROOT = Path(__file__).resolve().parents[1]
SEED = BACKEND_ROOT / "scripts" / "seed_scale_orders.py"
CLEANUP = BACKEND_ROOT / "scripts" / "cleanup_scale_orders.py"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "SYNC_DATABASE_URL": os.environ.get("SYNC_DATABASE_URL") or settings.sync_database_url,
    }
    return subprocess.run(
        [sys.executable, str(script), *args],
        cwd=BACKEND_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.mark.asyncio
async def test_seed_and_cleanup_leave_real_orders_alone() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Perf Fixture Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={"name": "Fixture Item", "sku": f"FX-{uuid.uuid4().hex[:8]}", "price": "4.00", "opening_stock": 20},
            )
            assert product.status_code == 201, product.text
            real = await client.post(
                "/api/v1/orders",
                headers=ctx["store_headers"],
                json={"items": [{"product_id": product.json()["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert real.status_code == 201, real.text

            dry = _run(SEED, "--email", email, "--per-store", "3")
            assert dry.returncode == 0, dry.stderr or dry.stdout
            assert "DRY RUN" in dry.stdout

            seeded = _run(SEED, "--email", email, "--per-store", "3", "--apply")
            assert seeded.returncode == 0, seeded.stderr or seeded.stdout
            rows = (await client.get("/api/v1/orders", headers=ctx["store_headers"], params={"limit": 100})).json()
            synthetic = [row for row in rows if row["order_number"].startswith("QA-PERF-")]
            assert len(synthetic) == 3, rows

            cleanup_dry = _run(CLEANUP, "--prefix", "QA-PERF")
            assert cleanup_dry.returncode == 0, cleanup_dry.stderr or cleanup_dry.stdout
            assert "DRY RUN" in cleanup_dry.stdout
            assert len((await client.get("/api/v1/orders", headers=ctx["store_headers"], params={"limit": 100})).json()) == 4

            cleaned = _run(CLEANUP, "--prefix", "QA-PERF", "--apply")
            assert cleaned.returncode == 0, cleaned.stderr or cleaned.stdout
            assert "orders=3" in cleaned.stdout
            rows = (await client.get("/api/v1/orders", headers=ctx["store_headers"], params={"limit": 100})).json()
            assert [row["id"] for row in rows] == [real.json()["id"]], rows

            again = _run(CLEANUP, "--prefix", "QA-PERF", "--apply")
            assert "Nothing to clean" in again.stdout
    finally:
        await cleanup_company(company_id, [email] if email else [])
