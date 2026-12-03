#!/usr/bin/env python3
"""Recompute a paid serial line's frozen cost from the units that were sold.

The historical late-KHQR bug released a reserved serial and cleared its order
link before a late payment completed the sale. ``complete_order`` then had no
serial to read, so it fell back to weighted-average cost. The margin report
keeps that frozen basis, which is why a sale can show a cost that is neither the
unit's receipt cost nor the current catalog cost.

``repair_late_khqr_serial.py`` reattaches the unit to the paid order, but it
deliberately leaves the sale's frozen cost alone. This script corrects the one
thing that repair cannot infer on its own: the cost basis, now that the serial
link is authoritative.

It refuses to guess:

* the order must be ``paid``;
* the line must not be a combo;
* every unit on the line must be linked to a serial;
* every linked serial must have a recorded ``cost_price``;
* the serial count must equal the line quantity;
* the recomputed cost must differ from the frozen cost by at least one cent.

Dry-run is the default:

    python chmabapos_api/scripts/repair_serial_sale_cost.py --order-number AIS-000058
    python chmabapos_api/scripts/repair_serial_sale_cost.py --order-number AIS-000058 --apply

Omit ``--order-number`` to scan every paid serial line in the database.

The sale's matching ``stock_movements`` row is updated only when its current
``unit_cost`` equals the old frozen cost, so an unrelated movement is never
rewritten. Configuration is read from ``SYNC_DATABASE_URL`` or
``DATABASE_URL``.
"""
from __future__ import annotations

import argparse
import os
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import psycopg
from psycopg.rows import dict_row


def conninfo() -> str:
    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    if not url:
        raise SystemExit("Set SYNC_DATABASE_URL or DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


CANDIDATE_SQL = """
    SELECT oi.id AS order_item_id,
           o.id AS order_id,
           o.order_number,
           o.paid_at,
           oi.product_id,
           oi.variant_id,
           oi.product_name,
           oi.variant_name,
           oi.quantity,
           oi.cost_price AS frozen_unit_cost,
           count(s.id) AS serial_count,
           count(s.cost_price) AS costed_count,
           sum(s.cost_price) AS serial_cost_sum,
           string_agg(s.serial_number, ', ' ORDER BY s.serial_number) AS serials
    FROM order_items oi
    JOIN orders o ON o.id = oi.order_id
    JOIN product_serials s ON s.order_item_id = oi.id
    WHERE o.status = 'paid'
      AND oi.combo_components IS NULL
      {order_filter}
    GROUP BY oi.id, o.id, o.order_number, o.paid_at, oi.product_id, oi.variant_id,
             oi.product_name, oi.variant_name, oi.quantity, oi.cost_price
    ORDER BY o.paid_at, o.order_number
"""


def affected(cursor: psycopg.Cursor, order_number: str | None) -> list[dict[str, Any]]:
    sql = CANDIDATE_SQL.format(order_filter="AND o.order_number = %s" if order_number else "")
    rows = cursor.execute(sql, (order_number,) if order_number else ()).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        quantity = Decimal(row["quantity"] or 0)
        if quantity <= 0:
            continue
        if row["serial_count"] != row["costed_count"]:
            continue
        if Decimal(row["serial_count"]) != quantity:
            continue
        serial_unit_cost = (Decimal(row["serial_cost_sum"]) / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        frozen = Decimal(row["frozen_unit_cost"]) if row["frozen_unit_cost"] is not None else None
        if frozen is not None and abs(frozen - serial_unit_cost) < Decimal("0.01"):
            continue
        result.append({**row, "serial_unit_cost": serial_unit_cost, "frozen_unit_cost": frozen})
    return result


def repair(*, order_number: str | None = None, apply: bool = False) -> int:
    with psycopg.connect(conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            rows = affected(cur, order_number)
            if not rows:
                print("No paid serial line needs a cost correction.")
                return 0

            print(f"{len(rows)} line(s) need a cost correction:")
            for row in rows:
                frozen = row["frozen_unit_cost"]
                print(
                    f"  {row['order_number']} · {row['product_name']}"
                    f"{' · ' + row['variant_name'] if row['variant_name'] else ''}"
                    f" · qty {row['quantity']} · frozen {frozen if frozen is not None else 'none'}"
                    f" -> serial cost {row['serial_unit_cost']}"
                    f" · {row['serials']}"
                )

            if not apply:
                print("DRY RUN: nothing changed. Re-run with --apply to write the correction.")
                return 0

            with conn.transaction():
                for row in rows:
                    updated = cur.execute(
                        "UPDATE order_items SET cost_price = %s WHERE id = %s RETURNING cost_price",
                        (row["serial_unit_cost"], row["order_item_id"]),
                    ).fetchone()
                    movement_filter = (
                        "UPDATE stock_movements SET unit_cost = %s "
                        "WHERE reference_id = %s AND product_id = %s "
                        "AND variant_id IS NOT DISTINCT FROM %s "
                        "AND movement_type = 'sale' AND quantity < 0 "
                        "AND (unit_cost IS NULL OR unit_cost = %s) "
                        "RETURNING id"
                    )
                    movements = cur.execute(
                        movement_filter,
                        (
                            row["serial_unit_cost"],
                            row["order_number"],
                            row["product_id"],
                            row["variant_id"],
                            row["frozen_unit_cost"],
                        ),
                    ).fetchall()
                    print(
                        f"REPAIRED {row['order_number']}: {row['product_name']} cost "
                        f"{row['frozen_unit_cost'] if row['frozen_unit_cost'] is not None else 'none'} -> {updated['cost_price']} "
                        f"({len(movements)} stock movement(s) updated)"
                    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--order-number", help="paid order number, e.g. AIS-000058 (omit to scan all orders)")
    parser.add_argument("--apply", action="store_true", help="write the correction (default is a dry run)")
    args = parser.parse_args()
    return repair(order_number=args.order_number, apply=args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
