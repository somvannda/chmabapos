#!/usr/bin/env python3
"""Audit frozen costs on paid serial sales (read-only).

The sale-time fix stops new lines from borrowing an unrelated layer, but it does
not rewrite history. Run this against a staging copy of production first:

    SYNC_DATABASE_URL=... python chmabapos_api/scripts/audit_serial_sale_costs.py

It lists paid, non-combo serial lines whose frozen cost differs from the units'
own cost. When a unit has no recorded cost, the variant/product catalog cost is
used as the expected value. Nothing is changed.

``--fail-on-mismatch`` exits 1 when any line differs, for a CI/staging gate.
"""
from __future__ import annotations

import argparse
import os
from decimal import Decimal

import psycopg
from psycopg.rows import dict_row


def conninfo() -> str:
    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    if not url:
        raise SystemExit("Set SYNC_DATABASE_URL or DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


SQL = """
    SELECT o.order_number,
           oi.product_name,
           oi.quantity,
           oi.cost_price AS frozen,
           p.cost_price AS product_cost,
           v.cost_price AS variant_cost,
           count(s.id) AS serial_count,
           count(s.cost_price) AS costed_count,
           coalesce(sum(s.cost_price), 0) AS serial_cost_sum
    FROM order_items oi
    JOIN orders o ON o.id = oi.order_id
    JOIN products p ON p.id = oi.product_id
    LEFT JOIN product_variants v ON v.id = oi.variant_id
    LEFT JOIN product_serials s ON s.order_item_id = oi.id
    WHERE o.status = 'paid'
      AND p.track_serials
      AND oi.combo_components IS NULL
    GROUP BY o.order_number, oi.id, oi.product_name, oi.quantity, oi.cost_price,
             p.cost_price, v.cost_price
    ORDER BY o.order_number, oi.product_name
"""


def expected_unit_cost(row: dict) -> Decimal | None:
    quantity = Decimal(str(row["quantity"] or 0))
    if quantity <= 0:
        return None
    if row["serial_count"] and row["costed_count"] == row["serial_count"]:
        return (Decimal(str(row["serial_cost_sum"])) / quantity).quantize(Decimal("0.01"))
    fallback = row["variant_cost"] if row["variant_cost"] is not None else row["product_cost"]
    return Decimal(str(fallback)).quantize(Decimal("0.01")) if fallback is not None else None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fail-on-mismatch", action="store_true")
    args = parser.parse_args()
    mismatches = 0
    with psycopg.connect(conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(SQL)
            for row in cur.fetchall():
                expected = expected_unit_cost(row)
                frozen = Decimal(str(row["frozen"])) if row["frozen"] is not None else None
                if expected is None or (frozen is not None and abs(frozen - expected) < Decimal("0.005")):
                    continue
                mismatches += 1
                print(
                    f"{row['order_number']} | {row['product_name']} | qty {row['quantity']} | "
                    f"frozen {frozen} | expected {expected} | serials {row['serial_count']} "
                    f"({row['costed_count']} costed)"
                )
    print(f"serial sale cost audit: {mismatches} mismatch(es)")
    return 1 if args.fail_on_mismatch and mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
