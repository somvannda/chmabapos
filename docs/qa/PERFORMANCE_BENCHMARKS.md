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

| Endpoint | 1 product | 1,000 products | 2,000 products |
|---|---|---|---|
| `GET /products` | 4.6 ms | **40.5 ms** (p95 106) | **109.9 ms** (p95 151.5) |
| `GET /inventory` | 4.5 ms | **494 ms** (p95 540) | **1,034 ms** (p95 1,158) |
| `GET /pos/search?q=sku` | — | 7.9 ms | 8.0 ms |
| `GET /reports/summary` | 6.8 ms | 29 ms | — |

**PERF-001 (Medium): `/inventory` is O(n) in round-trips.** It doubles with the
product count (0.49 s → 1.03 s), so a 10k-product catalogue would take roughly
5 s and make the Inventory page unusable. Cause: `list_inventory` builds
`[await inventory_for_product(db, ...) for product in products]` — one or more
queries per product (N+1). Recommendation: load balances, variants and serial
counts in bulk and paginate the endpoint; the catalogue and search paths are fine.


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
