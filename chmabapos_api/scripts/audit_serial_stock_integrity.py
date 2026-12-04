#!/usr/bin/env python3
"""Read-only check that serial-tracked balances match the units on the shelf.

A serial-tracked product's balance should equal the number of its serials in
``in_stock`` at that store. A duplicate sale movement or a stale reconciliation
can leave the two out of step; the margin report then looks wrong and a later
sale may raise a false stock-shortfall alert.

This script only reads. It exits 1 with ``--strict`` when anything is off, so it
can be dropped into an ops check without changing the database.

    python chmabapos_api/scripts/audit_serial_stock_integrity.py --email owner@example.com
    python chmabapos_api/scripts/audit_serial_stock_integrity.py --email owner@example.com --strict
    python chmabapos_api/scripts/audit_serial_stock_integrity.py --json

Configuration is read from ``SYNC_DATABASE_URL`` or ``DATABASE_URL``.
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Any

import psycopg
from psycopg.rows import dict_row


def conninfo() -> str:
    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or ""
    if not url:
        raise SystemExit("Set SYNC_DATABASE_URL or DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


MISMATCH_SQL = """
    WITH variant_mismatches AS (
        SELECT st.company_id, st.id AS store_id, st.name AS store_name,
               p.id AS product_id, p.name AS product_name,
               v.id AS variant_id, v.name AS variant_name,
               b.on_hand,
               count(s.id) FILTER (WHERE s.status = 'in_stock') AS in_stock_serials
        FROM variant_inventory_balances b
        JOIN product_variants v ON v.id = b.variant_id
        JOIN products p ON p.id = v.product_id
        JOIN stores st ON st.id = b.store_id
        LEFT JOIN product_serials s
          ON s.product_id = p.id AND s.variant_id = v.id AND s.store_id = b.store_id
        WHERE (%(company_id)s::uuid IS NULL OR st.company_id = %(company_id)s::uuid)
          AND (%(store_id)s::uuid IS NULL OR b.store_id = %(store_id)s::uuid)
        GROUP BY st.company_id, st.id, st.name, p.id, p.name, v.id, v.name, b.on_hand
        HAVING b.on_hand <> count(s.id) FILTER (WHERE s.status = 'in_stock')
    ), product_mismatches AS (
        SELECT st.company_id, st.id AS store_id, st.name AS store_name,
               p.id AS product_id, p.name AS product_name,
               NULL::uuid AS variant_id, NULL::text AS variant_name,
               b.on_hand,
               count(s.id) FILTER (WHERE s.status = 'in_stock') AS in_stock_serials
        FROM inventory_balances b
        JOIN products p ON p.id = b.product_id
        JOIN stores st ON st.id = b.store_id
        LEFT JOIN product_serials s
          ON s.product_id = p.id AND s.variant_id IS NULL AND s.store_id = b.store_id
        WHERE p.track_serials
          AND NOT EXISTS (SELECT 1 FROM product_variants v WHERE v.product_id = p.id)
          AND (%(company_id)s::uuid IS NULL OR st.company_id = %(company_id)s::uuid)
          AND (%(store_id)s::uuid IS NULL OR b.store_id = %(store_id)s::uuid)
        GROUP BY st.company_id, st.id, st.name, p.id, p.name, b.on_hand
        HAVING b.on_hand <> count(s.id) FILTER (WHERE s.status = 'in_stock')
    )
    SELECT *, on_hand - in_stock_serials AS difference, 'variant' AS level
    FROM variant_mismatches
    UNION ALL
    SELECT *, on_hand - in_stock_serials AS difference, 'product' AS level
    FROM product_mismatches
    ORDER BY store_name, product_name, variant_name NULLS FIRST
"""


def resolve_company(cur: psycopg.Cursor, *, company_id: str | None, email: str | None) -> str | None:
    if company_id:
        return company_id
    if not email:
        return None
    row = cur.execute(
        """
        SELECT m.company_id
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        WHERE lower(u.email) = lower(%s)
        LIMIT 1
        """,
        (email,),
    ).fetchone()
    if not row:
        raise SystemExit(f"No company found for {email}")
    return str(row["company_id"])


def audit(*, company_id: str | None, email: str | None, store_id: str | None) -> list[dict[str, Any]]:
    with psycopg.connect(conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            resolved_company = resolve_company(cur, company_id=company_id, email=email)
            rows = cur.execute(
                MISMATCH_SQL,
                {"company_id": resolved_company, "store_id": store_id},
            ).fetchall()
    return [dict(row) for row in rows]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--company-id", help="limit the audit to one company UUID")
    parser.add_argument("--email", help="limit the audit to the company owned by this email")
    parser.add_argument("--store-id", help="limit the audit to one store UUID")
    parser.add_argument("--json", action="store_true", help="print the mismatches as JSON")
    parser.add_argument("--strict", action="store_true", help="exit 1 when a mismatch is found")
    args = parser.parse_args()

    rows = audit(company_id=args.company_id, email=args.email, store_id=args.store_id)
    if args.json:
        print(json.dumps({"mismatches": rows, "count": len(rows)}, default=str, ensure_ascii=False, indent=2))
    elif not rows:
        print("No serial/balance mismatches.")
    else:
        print(f"{len(rows)} serial/balance mismatch(es):")
        for row in rows:
            label = row["product_name"] + (f" · {row['variant_name']}" if row.get("variant_name") else "")
            print(
                f"  {row['store_name']}: {label} — on_hand {row['on_hand']}, "
                f"in-stock serials {row['in_stock_serials']}, difference {row['difference']}"
            )
    return 1 if args.strict and rows else 0


if __name__ == "__main__":
    raise SystemExit(main())
