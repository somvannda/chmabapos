#!/usr/bin/env python3
"""Attach a released serial to the paid order that settled late.

A KHQR payment can settle after the provider expired the QR. Before the
late-payment fix, the expired order had already released its serial and cleared
``order_item_id``; completing the sale then drew stock but left the unit
sellable and the paid order with no serial.

This script repairs that one historical state. It refuses to guess:

* the order must be ``paid``;
* the serial must be ``in_stock`` and either unlinked or already linked to the
  order's own line;
* the serial's product must match that line, and its store must match the order.

It is dry-run by default. With ``--apply`` it links the serial, marks it sold,
sets ``sold_at`` from the order and starts the customer warranty clock.

    # See what would change (always run this first)
    python chmabapos_api/scripts/repair_late_khqr_serial.py \
        --order-number AIS-000058 --serial QT249V365Q

    # Apply it
    python chmabapos_api/scripts/repair_late_khqr_serial.py \
        --order-number AIS-000058 --serial QT249V365Q --apply

Configuration is read from ``SYNC_DATABASE_URL`` or ``DATABASE_URL``.

The script only moves the serial. If the balance disagrees with the serial list
afterwards, run the existing ``reconcile_serial_stock.py`` for that company,
which records an auditable stock movement.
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


def _one(cur: psycopg.Cursor, sql: str, params: tuple[Any, ...], label: str) -> dict[str, Any]:
    rows = cur.execute(sql, params).fetchall()
    if not rows:
        raise SystemExit(f"{label} not found")
    if len(rows) > 1:
        raise SystemExit(f"{label} is ambiguous ({len(rows)} matches); add --store-id or --order-item-id")
    return rows[0]


def _on_hand(cur: psycopg.Cursor, order: dict, item: dict) -> Decimal | None:
    if item.get("variant_id"):
        row = cur.execute(
            "SELECT on_hand FROM variant_inventory_balances WHERE store_id = %s AND variant_id = %s",
            (order["store_id"], item["variant_id"]),
        ).fetchone()
    else:
        row = cur.execute(
            "SELECT on_hand FROM inventory_balances WHERE store_id = %s AND product_id = %s",
            (order["store_id"], item["product_id"]),
        ).fetchone()
    return row["on_hand"] if row else None


def _in_stock_units(cur: psycopg.Cursor, order: dict, item: dict) -> int:
    row = cur.execute(
        """
        SELECT count(*) AS units
        FROM product_serials
        WHERE company_id = %s AND product_id = %s AND store_id = %s
          AND status = 'in_stock'
          AND variant_id IS NOT DISTINCT FROM %s
        """,
        (order["company_id"], item["product_id"], order["store_id"], item.get("variant_id")),
    ).fetchone()
    return int(row["units"] or 0)


def repair(
    *,
    order_number: str,
    serial_number: str,
    store_id: str | None = None,
    order_item_id: str | None = None,
    apply: bool = False,
) -> int:
    with psycopg.connect(conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            order_sql = """
                SELECT o.id, o.order_number, o.status, o.paid_at, o.total, o.currency_code,
                       o.store_id, st.company_id, st.name AS store_name
                FROM orders o
                JOIN stores st ON st.id = o.store_id
                JOIN product_serials s ON s.company_id = st.company_id
                WHERE o.order_number = %s AND s.serial_number = %s
                  AND (s.store_id IS NULL OR s.store_id = o.store_id)
            """
            params: list[Any] = [order_number, serial_number]
            if store_id:
                order_sql += " AND o.store_id = %s"
                params.append(store_id)
            order_sql += " ORDER BY o.created_at DESC"
            order = _one(cur, order_sql, tuple(params), "Order")

            serial = _one(
                cur,
                """
                SELECT s.id, s.serial_number, s.status, s.order_item_id, s.sold_at,
                       s.customer_warranty_months, s.customer_warranty_until,
                       s.product_id, s.variant_id, s.store_id, s.company_id,
                       oi.order_id AS linked_order_id, linked.order_number AS linked_order_number
                FROM product_serials s
                LEFT JOIN order_items oi ON oi.id = s.order_item_id
                LEFT JOIN orders linked ON linked.id = oi.order_id
                WHERE s.serial_number = %s AND s.company_id = %s
                """,
                (serial_number, order["company_id"]),
                "Serial",
            )

            item_sql = """
                SELECT oi.id, oi.product_id, oi.variant_id, oi.product_name, oi.quantity
                FROM order_items oi
                WHERE oi.order_id = %s AND oi.product_id = %s
            """
            item_params: list[Any] = [order["id"], serial["product_id"]]
            if order_item_id:
                item_sql += " AND oi.id = %s"
                item_params.append(order_item_id)
            item_sql += " ORDER BY oi.id"
            item = _one(cur, item_sql, tuple(item_params), "Order line for this serial")

            print(f"Order    {order['order_number']} · {order['store_name']} · status={order['status']} · paid_at={order['paid_at']}")
            print(f"Line     {item['product_name']} · order_item_id={item['id']}")
            print(f"Serial   {serial['serial_number']} · status={serial['status']} · order_item_id={serial['order_item_id']}")
            if serial.get("linked_order_number"):
                print(f"Linked   {serial['linked_order_number']}")
            on_hand = _on_hand(cur, order, item)
            in_stock = _in_stock_units(cur, order, item)
            print(f"Stock    on_hand={on_hand} · in-stock serials={in_stock}")

            if order["status"] != "paid":
                raise SystemExit(f"Order is {order['status']}; this repair only applies to a paid sale")
            if serial["product_id"] != item["product_id"]:
                raise SystemExit("Serial belongs to a different product than this order line")
            if serial.get("store_id") and serial["store_id"] != order["store_id"]:
                raise SystemExit("Serial belongs to a different store than this order")
            already = serial["status"] == "sold" and serial["order_item_id"] == item["id"]
            if already:
                print("Already repaired: this serial is already sold against the order line.")
                return 0
            if serial["status"] != "in_stock":
                raise SystemExit(f"Serial is {serial['status']}; refusing to rewrite a unit that is not in stock")
            if serial["order_item_id"] not in (None, item["id"]):
                linked = serial.get("linked_order_number") or serial["order_item_id"]
                raise SystemExit(f"Serial is linked to another order ({linked}); do not repair it here")

            expected_after = max(0, in_stock - 1)
            if on_hand is not None and Decimal(on_hand) != Decimal(expected_after):
                print(
                    f"Stock note: after this repair the serial count is {expected_after}, "
                    f"but on_hand is {on_hand}. Run reconcile_serial_stock.py for this company afterwards."
                )

            if not apply:
                print(f"DRY RUN: would mark {serial['serial_number']} sold on {order['order_number']}. Re-run with --apply.")
                return 0

            with conn.transaction():
                row = cur.execute(
                    """
                    UPDATE product_serials s
                    SET status = 'sold',
                        order_item_id = %s,
                        sold_at = COALESCE(%s, now()),
                        customer_warranty_until = CASE
                            WHEN s.customer_warranty_months IS NOT NULL
                                THEN COALESCE(%s, now()) + make_interval(months => s.customer_warranty_months)
                            ELSE s.customer_warranty_until
                        END,
                        updated_at = now()
                    WHERE s.id = %s
                      AND s.status = 'in_stock'
                      AND (s.order_item_id IS NULL OR s.order_item_id = %s)
                    RETURNING s.serial_number, s.status, s.order_item_id, s.sold_at, s.customer_warranty_until
                    """,
                    (item["id"], order["paid_at"], order["paid_at"], serial["id"], item["id"]),
                ).fetchone()
                if row is None:
                    raise SystemExit("No row updated; the serial changed while repairing. Re-run the diagnosis.")
            print(
                f"REPAIRED: {row['serial_number']} is now sold on {order['order_number']} "
                f"(sold_at={row['sold_at']}, warranty_until={row['customer_warranty_until']})."
            )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--order-number", required=True, help="paid order number, e.g. AIS-000058")
    parser.add_argument("--serial", required=True, help="serial number to attach to the order")
    parser.add_argument("--store-id", help="optional store UUID when the order number is not unique")
    parser.add_argument("--order-item-id", help="optional order line UUID when the order has several lines for this product")
    parser.add_argument("--apply", action="store_true", help="write the repair (default is a dry run)")
    args = parser.parse_args()
    return repair(
        order_number=args.order_number,
        serial_number=args.serial,
        store_id=args.store_id,
        order_item_id=args.order_item_id,
        apply=args.apply,
    )


if __name__ == "__main__":
    raise SystemExit(main())
