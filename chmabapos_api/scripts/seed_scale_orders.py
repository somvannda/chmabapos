#!/usr/bin/env python3
"""Seed synthetic paid orders for read-path performance checks.

These rows deliberately skip the sale pipeline: no stock movement, no shift and
no serial. They exist to measure list and report queries at volume, and must
never be used to judge inventory or accounting correctness. Every order number
carries the ``QA-PERF`` prefix so ``cleanup_scale_orders.py`` can remove them.

Dry-run by default:

    python chmabapos_api/scripts/seed_scale_orders.py --email qa.free.1207a@example.com --per-store 50000
    python chmabapos_api/scripts/seed_scale_orders.py --email qa.free.1207a@example.com --per-store 50000 --apply

By default it seeds the owner's first store. With ``--all-stores`` it seeds every
store in the company (used for the consolidated report fixture). Run it against a
disposable database, never production.
"""
from __future__ import annotations

import argparse
import random
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import psycopg

DSN_FALLBACK = "postgresql://postgres:postgres@127.0.0.1:5432/chmaba_v1"


def conninfo() -> str:
    import os

    url = os.environ.get("SYNC_DATABASE_URL") or os.environ.get("DATABASE_URL") or DSN_FALLBACK
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(Decimal("0.01"))


def seed(*, email: str, per_store: int, all_stores: bool, prefix: str, apply: bool, days: int) -> int:
    random.seed(20261209)
    with psycopg.connect(conninfo()) as conn:
        with conn.cursor() as cur:
            rows = cur.execute(
                """
                SELECT s.id, s.currency_code, c.id, m.user_id
                FROM users u
                JOIN memberships m ON m.user_id = u.id AND m.role = 'owner'
                JOIN companies c ON c.id = m.company_id
                JOIN stores s ON s.company_id = c.id
                WHERE u.email = %s
                ORDER BY s.created_at
                """,
                (email,),
            ).fetchall()
            if not rows:
                raise SystemExit(f"No owner workspace found for {email}")
            stores = [(row[0], row[1]) for row in rows] if all_stores else [(rows[0][0], rows[0][1])]
            company_id, user_id = rows[0][2], rows[0][3]
            products = cur.execute(
                "SELECT id, name, sku, price, cost_price FROM products WHERE company_id = %s AND is_active ORDER BY sku LIMIT 5000",
                (company_id,),
            ).fetchall()
            if not products:
                raise SystemExit("The workspace has no active products to sell")

            print(f"company={company_id} stores={len(stores)} products={len(products)} orders={len(stores) * per_store}")
            if not apply:
                print("DRY RUN: nothing written. Re-run with --apply to seed.")
                return 0

            now = datetime.now(timezone.utc)
            counter = 0
            for store_id, currency in stores:
                orders, items, tenders, payments = [], [], [], []
                for _ in range(per_store):
                    counter += 1
                    created = now - timedelta(minutes=random.randint(0, days * 24 * 60))
                    order_id = uuid.uuid4()
                    chosen = random.sample(products, min(len(products), random.choice((1, 1, 2))))
                    subtotal = Decimal("0.00")
                    for product_id, name, sku, price, cost in chosen:
                        quantity = Decimal(random.choice((1, 1, 2, 3)))
                        unit_price = money(price)
                        line_total = money(unit_price * quantity)
                        subtotal += line_total
                        items.append(
                            (
                                uuid.uuid4(),
                                order_id,
                                product_id,
                                name,
                                sku,
                                unit_price,
                                quantity,
                                line_total,
                                money(cost) if cost is not None else money(unit_price * Decimal("0.6")),
                            )
                        )
                    tax = money(subtotal * Decimal("0.10"))
                    total = subtotal + tax
                    orders.append(
                        (
                            order_id,
                            store_id,
                            user_id,
                            f"{prefix}-{counter:06d}",
                            "paid",
                            currency,
                            Decimal("1.0"),
                            money(subtotal),
                            Decimal("0.00"),
                            tax,
                            total,
                            created,
                            created,
                        )
                    )
                    tenders.append((uuid.uuid4(), order_id, "payment", "cash", currency, total, total, Decimal("1.0"), created))
                    payments.append((uuid.uuid4(), order_id, "cash", "paid", total, currency, created))

                start = time.time()
                cur.executemany(
                    """INSERT INTO orders (id, store_id, created_by, order_number, status, currency_code,
                       company_base_rate, subtotal, discount, tax, total, created_at, paid_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    orders,
                )
                cur.executemany(
                    """INSERT INTO order_items (id, order_id, product_id, product_name, sku, unit_price,
                       quantity, line_total, cost_price) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    items,
                )
                cur.executemany(
                    """INSERT INTO order_tenders (id, order_id, kind, method, currency_code, amount,
                       base_amount, exchange_rate, created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    tenders,
                )
                cur.executemany(
                    """INSERT INTO payments (id, order_id, provider, status, amount, currency_code, created_at)
                       VALUES (%s,%s,%s,%s,%s,%s,%s)""",
                    payments,
                )
                conn.commit()
                print(f"store={store_id} orders={len(orders)} in {time.time() - start:.0f}s", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True, help="owner email of the disposable workspace")
    parser.add_argument("--per-store", type=int, default=50_000, help="orders per store (default 50,000)")
    parser.add_argument("--all-stores", action="store_true", help="seed every store, not just the first")
    parser.add_argument("--prefix", default="QA-PERF", help="order-number prefix (default QA-PERF)")
    parser.add_argument("--days", type=int, default=365, help="spread the orders over this many past days")
    parser.add_argument("--apply", action="store_true", help="write the rows (default is a dry run)")
    args = parser.parse_args()
    return seed(
        email=args.email,
        per_store=args.per_store,
        all_stores=args.all_stores,
        prefix=args.prefix,
        apply=args.apply,
        days=args.days,
    )


if __name__ == "__main__":
    raise SystemExit(main())
