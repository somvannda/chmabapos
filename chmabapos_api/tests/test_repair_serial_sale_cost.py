"""The one-off repair for a serial sale whose frozen cost used weighted average."""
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
SCRIPT = BACKEND_ROOT / "scripts" / "repair_serial_sale_cost.py"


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


@dataclass
class LineState:
    cost_price: Decimal | None
    movement_cost: Decimal | None


async def _line_state(order_id: str) -> LineState:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                text(
                    """
                    SELECT oi.cost_price, sm.unit_cost AS movement_cost
                    FROM order_items oi
                    JOIN orders o ON o.id = oi.order_id
                    LEFT JOIN stock_movements sm
                      ON sm.reference_id = o.order_number
                     AND sm.product_id = oi.product_id
                     AND sm.variant_id IS NOT DISTINCT FROM oi.variant_id
                     AND sm.movement_type = 'sale'
                    WHERE o.id = :id
                    ORDER BY sm.created_at DESC
                    LIMIT 1
                    """
                ),
                {"id": order_id},
            )
        ).one()
    return LineState(cost_price=row[0], movement_cost=row[1])


async def _force_historical_cost(order_id: str, wrong_cost: str) -> None:
    async with SessionLocal() as db:
        await db.execute(
            text("UPDATE order_items SET cost_price = :cost WHERE order_id = :id"),
            {"cost": Decimal(wrong_cost), "id": order_id},
        )
        await db.execute(
            text(
                """
                UPDATE stock_movements sm
                SET unit_cost = :cost
                FROM orders o
                WHERE sm.reference_id = o.order_number
                  AND o.id = :id
                  AND sm.movement_type = 'sale'
                """
            ),
            {"cost": Decimal(wrong_cost), "id": order_id},
        )
        await db.commit()


@pytest.mark.asyncio
async def test_repair_script_restores_the_serial_cost_on_a_paid_sale() -> None:
    email: str | None = None
    company_id: str | None = None
    serial = f"SERIALCOST-{uuid.uuid4().hex[:8]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Cost Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={"name": "Serial Cost Laptop", "sku": f"SC-{uuid.uuid4().hex[:8]}", "price": "1500.00", "opening_stock": 0, "track_serials": True},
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
            body = sale.json()
            assert body["status"] == "paid"
            assert (await _line_state(body["id"])).cost_price == Decimal("1200.00")

            # Reproduce the late-KHQR outcome: the serial is reattached, but the
            # line keeps the weighted average the completion path fell back to.
            await _force_historical_cost(body["id"], "1240.40")
            assert (await _line_state(body["id"])).cost_price == Decimal("1240.40")

            dry = _run("--order-number", body["order_number"])
            assert dry.returncode == 0, dry.stderr or dry.stdout
            assert "DRY RUN" in dry.stdout
            assert "1240.40" in dry.stdout and "1200.00" in dry.stdout
            assert (await _line_state(body["id"])).cost_price == Decimal("1240.40")

            applied = _run("--order-number", body["order_number"], "--apply")
            assert applied.returncode == 0, applied.stderr or applied.stdout
            assert "REPAIRED" in applied.stdout
            state = await _line_state(body["id"])
            assert state.cost_price == Decimal("1200.00")
            assert state.movement_cost == Decimal("1200.00")

            again = _run("--order-number", body["order_number"], "--apply")
            assert again.returncode == 0, again.stderr or again.stdout
            assert "No paid serial line needs a cost correction" in again.stdout
    finally:
        await cleanup_company(company_id, [email] if email else [])
