"""Backfill a costless historical serial unit from the catalog, then repair the sale."""
from __future__ import annotations

import os
import subprocess
import sys
import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup

BACKEND_ROOT = Path(__file__).resolve().parents[1]
BACKFILL = BACKEND_ROOT / "scripts" / "backfill_serial_unit_costs.py"
REPAIR = BACKEND_ROOT / "scripts" / "repair_serial_sale_cost.py"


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


@dataclass
class State:
    serial_cost: Decimal | None
    line_cost: Decimal | None
    movement_cost: Decimal | None


async def _state(order_id: str, serial_number: str) -> State:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                text(
                    """
                    SELECT s.cost_price, oi.cost_price, sm.unit_cost
                    FROM orders o
                    JOIN order_items oi ON oi.order_id = o.id
                    JOIN product_serials s ON s.serial_number = :serial
                    LEFT JOIN stock_movements sm
                      ON sm.reference_id = o.order_number
                     AND sm.product_id = oi.product_id
                     AND sm.movement_type = 'sale'
                    WHERE o.id = :id
                    LIMIT 1
                    """
                ),
                {"id": order_id, "serial": serial_number},
            )
        ).one()
    return State(serial_cost=row[0], line_cost=row[1], movement_cost=row[2])


async def _erase_costs(order_id: str, serial_number: str) -> None:
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE order_items SET cost_price = NULL WHERE order_id = :id"),
            {"id": order_id},
        )
        await db.execute(
            text("UPDATE product_serials SET cost_price = NULL WHERE serial_number = :serial"),
            {"serial": serial_number},
        )
        await db.execute(
            text(
                """
                UPDATE stock_movements sm
                SET unit_cost = NULL
                FROM orders o
                WHERE sm.reference_id = o.order_number
                  AND o.id = :id
                  AND sm.movement_type = 'sale'
                """
            ),
            {"id": order_id},
        )
        await db.commit()


@pytest.mark.asyncio
async def test_backfill_then_repair_restores_a_costless_serial_sale() -> None:
    email: str | None = None
    company_id: str | None = None
    serial = f"BACKFILL-{uuid.uuid4().hex[:8]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Backfill Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={
                    "name": "Backfill Laptop",
                    "sku": f"BF-{uuid.uuid4().hex[:8]}",
                    "price": "1500.00",
                    "cost_price": "1200.00",
                    "opening_stock": 0,
                    "track_serials": True,
                },
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            received = await client.post(
                f"/api/v1/inventory/{product_id}/restock",
                headers=ctx["store_headers"],
                json={"quantity": 1, "unit_cost": "1200.00", "serials": [{"serial_number": serial, "unit_cost": "1200.00"}]},
            )
            assert received.status_code == 200, received.text
            sale = await client.post(
                "/api/v1/orders",
                headers=ctx["store_headers"],
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            order = sale.json()
            assert order["status"] == "paid"
            assert (await _state(order["id"], serial)).line_cost == Decimal("1200.00")

            # The historical gap: neither the unit nor the sale line has a cost,
            # so repair_serial_sale_cost.py has nothing to read.
            await _erase_costs(order["id"], serial)
            state = await _state(order["id"], serial)
            assert state.serial_cost is None and state.line_cost is None and state.movement_cost is None
            refused = _run(REPAIR, "--order-number", order["order_number"])
            assert "No paid serial line needs a cost correction" in refused.stdout

            dry = _run(BACKFILL, "--order-number", order["order_number"])
            assert dry.returncode == 0, dry.stderr or dry.stdout
            assert "DRY RUN" in dry.stdout
            assert "1200.00" in dry.stdout and "product cost" in dry.stdout
            assert (await _state(order["id"], serial)).serial_cost is None

            applied = _run(BACKFILL, "--order-number", order["order_number"], "--apply")
            assert applied.returncode == 0, applied.stderr or applied.stdout
            assert "BACKFILLED" in applied.stdout
            state = await _state(order["id"], serial)
            assert state.serial_cost == Decimal("1200.00")
            assert state.line_cost is None  # the repair script freezes the sale cost

            repaired = _run(REPAIR, "--order-number", order["order_number"], "--apply")
            assert repaired.returncode == 0, repaired.stderr or repaired.stdout
            state = await _state(order["id"], serial)
            assert state.line_cost == Decimal("1200.00")
            assert state.movement_cost == Decimal("1200.00")

            again = _run(BACKFILL, "--order-number", order["order_number"], "--apply")
            assert "No paid serial unit needs a cost backfill" in again.stdout
    finally:
        await cleanup_company(company_id, [email] if email else [])
