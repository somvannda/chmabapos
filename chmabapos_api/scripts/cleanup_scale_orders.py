#!/usr/bin/env python3
"""Delete synthetic performance orders from a disposable database.

Removes orders whose number starts with one of the performance prefixes
(``QA-PERF`` by default, plus the earlier ``QA-ORD`` and ``QA-MULTI`` fixtures),
together with their items, tenders, payments and refunds. Real orders are never
matched because the prefix is explicit.

Dry-run by default:

    python chmabapos_api/scripts/cleanup_scale_orders.py
    python chmabapos_api/scripts/cleanup_scale_orders.py --apply
    python chmabapos_api/scripts/cleanup_scale_orders.py --prefix QA-PERF --apply
"""
from __future__ import annotations

import argparse
import os

import psycopg

DSN_FALLBACK = "postgresql://postgres:postgres@127.0.0.1:5432/chmaba_v1"
DEFAULT_PREFIXES = ("QA-PERF", "QA-ORD", "QA-MULTI")


def conninfo() -> str:
    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or DSN_FALLBACK
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


def cleanup(*, prefixes: list[str], apply: bool) -> int:
    like_any = " OR ".join("o.order_number LIKE %s" for _ in prefixes)
    patterns = [f"{prefix}%" for prefix in prefixes]
    with psycopg.connect(conninfo()) as conn, conn.cursor() as cur:
        counts = {}
        for table, statement in (
            ("orders", f"SELECT count(*) FROM orders o WHERE {like_any}"),
            ("order_items", f"SELECT count(*) FROM order_items oi JOIN orders o ON o.id = oi.order_id WHERE {like_any}"),
            ("payments", f"SELECT count(*) FROM payments p JOIN orders o ON o.id = p.order_id WHERE {like_any}"),
            ("order_tenders", f"SELECT count(*) FROM order_tenders t JOIN orders o ON o.id = t.order_id WHERE {like_any}"),
            ("refunds", f"SELECT count(*) FROM refunds r JOIN orders o ON o.id = r.order_id WHERE {like_any}"),
        ):
            counts[table] = cur.execute(statement, patterns).fetchone()[0]
        print("Synthetic rows matched: " + ", ".join(f"{table}={count}" for table, count in counts.items()))
        if counts["orders"] == 0:
            print("Nothing to clean.")
            return 0
        if not apply:
            print("DRY RUN: nothing deleted. Re-run with --apply to remove them.")
            return 0

        with conn.transaction():
            deleted = {}
            for table, statement in (
                ("refunds", f"DELETE FROM refunds r USING orders o WHERE r.order_id = o.id AND ({like_any})"),
                ("payments", f"DELETE FROM payments p USING orders o WHERE p.order_id = o.id AND ({like_any})"),
                ("order_tenders", f"DELETE FROM order_tenders t USING orders o WHERE t.order_id = o.id AND ({like_any})"),
                ("order_items", f"DELETE FROM order_items oi USING orders o WHERE oi.order_id = o.id AND ({like_any})"),
                ("orders", f"DELETE FROM orders o WHERE {like_any}"),
            ):
                cur.execute(statement, patterns)
                deleted[table] = cur.rowcount
            print("Deleted: " + ", ".join(f"{table}={count}" for table, count in deleted.items()))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--prefix", action="append", dest="prefixes", help="order-number prefix (repeatable)")
    parser.add_argument("--apply", action="store_true", help="delete the rows (default is a dry run)")
    args = parser.parse_args()
    return cleanup(prefixes=args.prefixes or list(DEFAULT_PREFIXES), apply=args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
