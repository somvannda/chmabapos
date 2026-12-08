# Performance & Non-Functional Baseline

Environment: local dev, API uvicorn on `:8001`, Vite web on `:5173`, Postgres
`chmaba_v1`, single machine, dataset **small** (6 QA tenants, a handful of
orders). These numbers are a smoke baseline, not a scalability benchmark.

## API latency (10 sequential requests, warmed)

| Endpoint | p50 | p95 | max |
|---|---|---|---|
| `GET /products` | 4.6 ms | 4.9 ms | 5.0 ms |
| `GET /orders` | 7.1 ms | 7.4 ms | 7.4 ms |
| `GET /reports/summary` | 6.8 ms | 7.6 ms | 7.8 ms |
| `GET /inventory` | 4.5 ms | 4.7 ms | 4.9 ms |

Caveat: the largest catalogue here is 5 products and 2–3 orders per tenant. This
says nothing about 1,000 / 10,000 / 50,000 products, 100,000 orders or concurrent
cashiers. Those scenarios remain **NOT RUN**.

## Data-volume probe — 1,000 and 2,000 products

Created in bulk through `POST /products` on a Starter tenant (1,000 in ~5.5 s),
then sampled list endpoints (8–10 sequential reads).

| Endpoint | 1 product | 1,000 | 2,000 | 10,000 | 50,000 |
|---|---|---|---|---|---|
| `GET /products` | 4.6 ms | 40.5 ms | 109.9 ms | 547–646 ms | **500 error (1.17 s)** |
| `GET /inventory` | 4.5 ms | 494 ms | 1,034 ms | 4.9–5.1 s | **24.7 s** |
| `GET /pos/search?q=sku` | — | 7.9 ms | 8.0 ms | 18–21 ms | 87.6 ms |
| `GET /reports/summary` | 6.8 ms | 29 ms | — | 28–30 ms | 90.8 ms |

**PERF-001 (Medium): `/inventory` is O(n) in round-trips.** It doubles with the
product count and reaches **24.7 s at 50k**. Cause: `list_inventory` builds
`[await inventory_for_product(db, ...) for product in products]` — one or more
queries per product (N+1).

**PERF-002 (High): `GET /products` returns 500 at 50k.** The response fails after
1.17 s with `asyncpg.InterfaceError: the number of query arguments cannot exceed
32767`. The catalogue path builds one `IN (...)` list of every product id
(50,007 bind parameters), which Postgres rejects. A merchant with ~33k products
loses the Products page entirely. Fix: query balances/variants by join or in
batches, and paginate the catalogue.

Search and reports remain usable at 50k (88–91 ms).

## After the fix branch (50k products)

| Endpoint | Before | After |
|---|---|---|
| `GET /products` | 500 error | **200, 2.1 s, 28 MB** |
| `GET /inventory` | 24.7 s | **1.64 s, 16.8 MB** |

The hard failure and the N+1 loop are gone. The endpoints now accept opt-in
`limit`/`offset` pagination (≤5000 per page); client adoption is the remaining
follow-up. Search and reports are unaffected.

Live paginated probes on the 50k tenant:

| Request | Time | Payload |
|---|---|---|
| `/products?limit=200&offset=0` | 511 ms | 112 KB |
| `/products?limit=200&offset=49800` | 538 ms | 113 KB |
| `/inventory?limit=200&offset=0` | 535 ms | 67 KB |
| `/inventory?limit=200&offset=49800` | 545 ms | 67 KB |

### Client adoption (implemented)

- Workspace initial load requests **1,000** products and inventory rows.
- Products and Inventory pages show **Load more** and page on demand.
- POS search resolves a product outside the loaded page by fetching it by SKU/name
  before adding it to the cart; held-order resume does the same.
- Verified at 50k: initial request `limit=1000`, searching `QA-BULK-49999` added a
  $2.00 item to the cart, and the Products page moved 1,000 → 2,000 with the
  button still available.
- Serial scan for a unit outside the loaded page now resolves the product first
  (`QA-SCAN-REMOTE-1`, $3.00, serial bound 1/1), and a held order with three
  unloaded lines restores all three.
- Enter in the POS search box no longer depends on the debounce: if nothing local
  matches it asks `/pos/search` directly, so a fast scan works.

### Deep-offset check (50k, 1,000-row pages)

| Request | Time | Payload |
|---|---|---|
| `/products?limit=1000` (first page) | 594 ms | 550 KB |
| `/products?limit=1000&offset=49000` | 616 ms | 551 KB |
| `/inventory?limit=200&offset=49800` | 608 ms | 66 KB |
| `/pos/search?q=QA-BULK-49999` | 60 ms | 0.2 KB |

Deep offsets cost the same as the first page at this scale, so keyset pagination
is **not** required yet. Revisit it if a page takes over ~1 s or a catalogue passes
roughly 200k rows.



## Lighthouse — POS page (`web`, desktop preset)

| Category | Score |
|---|---|
| Accessibility | **0.95** |
| Best practices | **1.00** |
| SEO | 0.80 |

Failures reported:
- `color-contrast` — some text fails WCAG AA contrast (consistent with the
  muted greys used for helper text; also seen as missing accessible names on the
  refund steppers, BUG-004).
- `robots.txt` — invalid/missing on the dev origin; irrelevant for an
  authenticated POS but should be correct on the public storefront.

Reports saved to the browser export cache (`lighthouse.json`, `lighthouse.html`).

## Reliability observations during the programme

- A blocking native print dialog after a sale made the tab unresponsive until
  dismissed (BUG-003, closed as environment/configuration).
- No failed requests, 5xx responses or dropped sessions were observed across
  onboarding, sales, refunds, tickets, trade-ins and PO receiving.
- Restarting the API deliberately (to clear the in-memory register limiter) did
  not invalidate existing JWTs; the app reconnected normally.

## Not executed

- Page-load / trace timings for dashboard and POS under throttling.
- Large-data and concurrency load tests.
- Memory-leak checks (repeat sale loop with heap snapshots).
- Mobile/responsive viewport checks.
- Storefront and admin performance.
- Accessibility keyboard/screen-reader walkthrough beyond Lighthouse.
