#!/usr/bin/env python3
"""Give historical sold units a recorded cost so the sale cost can be repaired.

A serial-tracked sale made before the unit's cost was recorded leaves both the
unit and the sale line without a cost (the BUG-013 path). ``repair_serial_sale_cost.py``
correctly refuses to guess in that case because there is no unit cost to read.

This step fills only that gap, from the catalog: the variant's cost, else the
product's. It touches only units linked to a paid, non-combo sale line, and only
when the unit has no cost of its own.

Dry-run is the default:

    python chmabapos_api/scripts/backfill_serial_unit_costs.py --order-number AIS-000005
    python chmabapos_api/scripts/backfill_serial_unit_costs.py --order-number AIS-000005 --apply

Then freeze the corrected sale cost:

    python chmabapos_api/scripts/repair_serial_sale_cost.py --order-number AIS-000005 --apply
    python chmabapos_api/scripts/audit_serial_sale_costs.py --fail-on-mismatch

A unit is skipped when neither the variant nor the product has a cost: guessing
there would be worse than leaving the historical row visible to the audit.
Configuration is read from ``SYNC_DATABASE_URL`` or ``DATABASE_URL``.
"""
from __future__ import annotations

import argparse
import os
from decimal import Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row


def conninfo() -> str:
    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    if not url:
        raise SystemExit("Set SYNC_DATABASE_URL or DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


CANDIDATE_SQL = """
    SELECT o.order_number,
           oi.product_name,
           oi.variant_name,
           s.id AS serial_id,
           s.serial_number,
           v.cost_price AS variant_cost,
           p.cost_price AS product_cost
    FROM order_items oi
    JOIN orders o ON o.id = oi.order_id
    JOIN product_serials s ON s.order_item_id = oi.id
    JOIN products p ON p.id = oi.product_id
    LEFT JOIN product_variants v ON v.id = oi.variant_id
    WHERE o.status = 'paid'
      AND oi.combo_components IS NULL
      AND s.cost_price IS NULL
      {order_filter}
    ORDER BY o.paid_at, o.order_number, s.serial_number
"""


def candidates(cursor: psycopg.Cursor, order_number: str | None) -> list[dict[str, Any]]:
    sql = CANDIDATE_SQL.format(order_filter="AND o.order_number = %s" if order_number else "")
    rows = cursor.execute(sql, (order_number,) if order_number else ()).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        if row["variant_cost"] is not None:
            proposed, source = Decimal(row["variant_cost"]), "variant"
        elif row["product_cost"] is not None:
            proposed, source = Decimal(row["product_cost"]), "product"
        else:
            continue
        result.append({**row, "proposed_cost": proposed, "source": source})
    return result


def backfill(*, order_number: str | None = None, apply: bool = False) -> int:
    skipped = 0
    with psycopg.connect(conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            rows = candidates(cur, order_number)
            if not rows:
                print("No paid serial unit needs a cost backfill.")
                return 0

            if order_number:
                missing = cur.execute(
                    """
                    SELECT count(*) FROM order_items oi
                    JOIN orders o ON o.id = oi.order_id
                    JOIN product_serials s ON s.order_item_id = oi.id
                    WHERE o.status = 'paid' AND oi.combo_components IS NULL
                      AND s.cost_price IS NULL AND o.order_number = %s
                    """,
                    (order_number,),
                ).fetchone()["count"]
                skipped = missing - len(rows)
            else:
                skipped = cur.execute(
                    """
                    SELECT count(*) FROM order_items oi
                    JOIN orders o ON o.id = oi.order_id
                    JOIN product_serials s ON s.order_item_id = oi.id
                    JOIN products p ON p.id = oi.product_id
                    LEFT JOIN product_variants v ON v.id = oi.variant_id
                    WHERE o.status = 'paid' AND oi.combo_components IS NULL
                      AND s.cost_price IS NULL
                      AND v.cost_price IS NULL AND p.cost_price IS NULL
                    """
                ).fetchone()["count"]

            print(f"{len(rows)} unit(s) can take a catalog cost:")
            for row in rows:
                variant = f" · {row['variant_name']}" if row["variant_name"] else ""
                print(
                    f"  {row['order_number']} · {row['product_name']}{variant}"
                    f" · {row['serial_number']} -> {row['proposed_cost']} ({row['source']} cost)"
                )
            if skipped:
                print(f"  {skipped} unit(s) skipped: no variant or product cost to copy.")

            if not apply:
                print("DRY RUN: nothing changed. Re-run with --apply to fill the unit costs.")
                return 0

            with conn.transaction():
                updated = 0
                for row in rows:
                    result = cur.execute(
                        "UPDATE product_serials SET cost_price = %s WHERE id = %s AND cost_price IS NULL RETURNING id",
                        (row["proposed_cost"], row["serial_id"]),
                    ).fetchone()
                    if result:
                        updated += 1
                        print(
                            f"BACKFILLED {row['order_number']} · {row['serial_number']} -> "
                            f"{row['proposed_cost']} ({row['source']} cost)"
                        )
            print(f"{updated} unit(s) updated. Run repair_serial_sale_cost.py to freeze the sale cost.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--order-number", help="paid order number, e.g. AIS-000005 (omit to scan all orders)")
    parser.add_argument("--apply", action="store_true", help="write the unit costs (default is a dry run)")
    args = parser.parse_args()
    return backfill(order_number=args.order_number, apply=args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
