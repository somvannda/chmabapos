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

## Notes

- The 3 failed creations were client-side ephemeral-port exhaustion
  (`WinError 10048`), not API errors; they were retried successfully.
- Test data only: the QA tenant is disposable.
