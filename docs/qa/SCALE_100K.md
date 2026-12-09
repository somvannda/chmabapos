# 100k product scale run

Wednesday 2026-12-08, local stack (API `127.0.0.1:8001`, Postgres `chmaba_v1`).

## Fixture

The QA scale tenant (`qa.free.1207a@example.com`) already held 50,006 products.
Another 50,000 were created through `POST /products` (SKUs `QA-BULK-50000` to
`QA-BULK-99999`, opening stock 5) with 12 concurrent writers:

```
50000 products in 527 s (49,997 ok, 3 client socket errors, retried)
```

The tenant now holds **100,003 products** with matching inventory balances.

## What the run found

At 100k, a 1,000-row page took about **1 s** — and a **50-row** page took 856 ms,
so the cost was not the page size or the offset. Both list endpoints loaded every
inventory balance, variant, variant balance and serial count for the store on
each request. That is the defect this branch fixes: the follow-up reads are now
filtered to the page ids.

## Measurements (1,000-row pages unless noted)

| Request | Before | After |
|---|---|---|
| `/products` first page | 1,052 ms | **91 ms** |
| `/products?offset=99000` | 1,203 ms | **251 ms** |
| `/products?limit=50` | 856 ms | **63 ms** |
| `/inventory` first page | 994 ms | **131 ms** |
| `/inventory?offset=99000` | 1,039 ms | **264 ms** |
| `/pos/search?q=QA-BULK-99999` | 73 ms | **92 ms** |

Payload sizes are unchanged (products ≈ 550 KB per 1,000 rows, inventory ≈ 329 KB).

## Client verification at 100k

- POS initial load requests `limit=1000` and completes in 238–760 ms.
- Searching the deepest SKU, `QA-BULK-99999`, finds it and adds it to the cart
  ($2.00 + $0.20 tax).
- Products page shows **1,000** with **Load more**, and moves to **2,000**.
- A serial unit outside the page resolves and binds (`QA-SCAN-REMOTE-1`), and a
  held order with three unloaded lines restores all three (verified at 50k on the
  same code path).

## Keyset pagination decision

Deep offsets cost ~160 ms more than the first page at 100k, which is acceptable
for a "Load more" click. Keyset pagination is therefore **not** implemented.
Revisit if a page exceeds ~1 s after this fix, or the catalogue passes roughly
200k rows.

## Orders at 100k (added 2026-12-09)

Fixture: **100,000 paid orders** (133,246 lines, 100,000 payments and tenders)
spread over 12 months in the same QA scale tenant. Rows are synthetic and
labelled `QA-ORD-`: no stock movement or shift, so they measure read paths only.

| Request | Before | After |
|---|---|---|
| `/orders?limit=100` | 56 ms | 56 ms |
| `/orders?limit=100&offset=99000` | 87 ms | 87 ms |
| `/reports/summary`, month (2,614 orders) | 384 ms / 0.93 MB | **369 ms / 0.18 MB** |
| `/reports/summary`, 365 days (100,126 orders) | **11,589 ms / 35.6 MB** | **1,486 ms / 0.19 MB** |
| `/reports/margin`, month | 264 ms / 1.36 MB | 264 ms / 1.36 MB |

Cause, from profiling the endpoint: **8.0 s of the 11.6 s was ORM hydration** of
every order with its items, payments and refunds; aggregation, serialising and
Pydantic were under 1 s. The response also carried every transaction row (35 MB)
although the table pages 10 at a time.

Fix: totals, daily sales, products, combos and payment methods are now grouped in
SQL; the transaction table is a preview of the latest 5,000 rows with
`transactions_detail_truncated` and the true `transactions` count. The UI says
"latest 5,000 shown" and the CSV notes the truncation. Margin is unchanged.

The export is a separate streamed endpoint, `GET /reports/transactions.csv`, so
a CSV still contains every row while the 5,000-row cap bounds only the JSON
preview. At 100k it streams 100,302 rows (6.6 MB) in 5.0 s, and 100,000 rows
across two stores (7.5 MB) in 5.1 s.

### Consolidated report (100k across two stores)

Fixture: a Pro workspace (`QA Multi Store`) with two stores and **50,000 paid
orders in each**.

| Request | Before | After |
|---|---|---|
| all time | **11,417 ms / 39.5 MB** | **3,014 ms / 0.21 MB** |
| month (2,207 orders) | 318 ms / 0.87 MB | 203 ms / 0.20 MB |

Same cause and the same fix: flat rows instead of hydrated orders, and a 5,000-row
transaction preview with the true count. Per-store totals match raw SQL exactly
(50,000 orders each; net `514,034.40` and `512,487.80`). Currency conversion still
runs per order, so a multi-currency workspace pays that cost on top.

## Notes

- The 3 failed creations were client-side ephemeral-port exhaustion
  (`WinError 10048`), not API errors; they were retried successfully.
- Test data only: the QA tenant is disposable.

## Fixture tooling

The load fixtures are reproducible and explicitly labelled:

- `scripts/seed_scale_orders.py --email <owner> --per-store N [--all-stores] --apply`
  writes synthetic paid orders prefixed `QA-PERF-` (dry-run by default).
- `scripts/cleanup_scale_orders.py [--prefix QA-PERF] --apply` removes those
  orders and their items, tenders, payments and refunds. The default prefixes also
  cover the earlier `QA-ORD-` and `QA-MULTI-` fixtures.
- Both scripts only touch the prefixed rows; real orders are never matched.

These rows skip the sale pipeline (no stock movement, shift or serial), so they
measure list and report reads only ? never use them to judge inventory or
accounting correctness. Run them against a disposable database, not production.
The shared dev database was cleaned after the measurements; re-seeding 50,000
orders takes about 20 seconds.
