# Follow-up hardening

Wednesday 2026-12-08. This closes the priority list agreed after the QA programme
(`QA_FINAL_REPORT.md`). Each item below is a merged pull request with its own
regression test; nothing here is a plan.

## 1. Money — a serial unit always has a cost (#1147)

- Adding a serial without typing a cost now stores the **variant or product cost**
  instead of `NULL`, so a later sale can no longer borrow an unrelated batch or
  trade-in layer (the BUG-013 path).
- `scripts/audit_serial_sale_costs.py` is a read-only audit of paid serial lines
  whose frozen cost differs from the units' own cost. `--fail-on-mismatch` makes
  it a staging gate.
- A costless historical unit is repaired in two explicit steps:
  `scripts/backfill_serial_unit_costs.py` copies the variant/product cost onto the
  unit (dry-run by default), then `scripts/repair_serial_sale_cost.py --apply`
  freezes it on the sale and its stock movement; re-run the audit to confirm zero.
- Proved on the local row `AIS-000005`: unit and line cost `452.57`, audit
  `0 mismatch(es)`, and the sale's margin moved from an implied 100% to 24.6%.
  Production repair still needs owner approval per order.

## 2. Access — a route/permission matrix in CI (#1148)

`tests/test_permission_matrix.py` pins the guard for **166 routes** under a
business prefix. A new route fails CI until its row is added, and any mutating
route without a role/permission guard fails outright.

Building it found four real gaps, all fixed:

| Route | Was | Now |
|---|---|---|
| `GET /products/{id}/supplier-prices` | any member, cashier included | `purchasing.view` |
| `POST/PATCH/DELETE /dining/reservations` | any member | `dining.operate` |
| `POST /customers/{id}/redeem` (deprecated) | any member | `loyalty.redeem` |
| `POST /orders/{id}/email-receipt`, `PATCH /orders/{id}/pickup` | any member, inventory manager included | `sales.create` |

`GET /reports/consolidated` already checked owner/manager inline; it now uses the
shared guard so the matrix sees it. `tests/test_permission_gaps.py` proves the
allow/deny behaviour for each role.

## 3. Scale — the 100k run changed the answer (#1150)

The QA tenant was grown to **100,003 products**. A 1,000-row page took ~1.0 s, and
a 50-row page took 856 ms — so neither page size nor offset was the cost. Both
`/products` and `/inventory` were reading **every** inventory balance, variant,
variant balance and serial count for the store on each request.

Scoping those reads to the page ids (≤5,000, well under the bind limit) fixed it:

| Request | Before | After |
|---|---|---|
| `/products` 1,000 rows | 1,052 ms | **91 ms** |
| `/products?offset=99000` | 1,203 ms | **251 ms** |
| `/inventory` 1,000 rows | 994 ms | **131 ms** |
| `/inventory?offset=99000` | 1,039 ms | **264 ms** |
| `/pos/search?q=QA-BULK-99999` | 73 ms | **92 ms** |

An empty page now skips the follow-up reads, and an unbounded legacy call still
falls back to the company-wide join. `tests/test_pagination.py` asserts simple,
variant and serial stock survive paging.

**Keyset pagination is not implemented**: a deep page costs ~160 ms more than the
first, which is acceptable for a "Load more" click. Revisit if a page exceeds ~1 s
after this fix or the catalogue passes ~200k rows. Full numbers in
`SCALE_100K.md`.

## 4. POS at scale — the awkward paths (#1149)

- Scanning a serial whose product is outside the loaded page resolves the product
  first (`QA-SCAN-REMOTE-1`, $3.00, serial bound 1/1).
- Resuming a held order with three unloaded lines fetches them in parallel and
  restores all three.
- Enter in the search box no longer depends on the debounce: with no local match
  it queries `/pos/search` directly, so a fast scan is not lost.
- Browser-verified at 100k: initial load `limit=1000` in 238–760 ms, the deepest
  SKU found and added to the cart, Products 1,000 → 2,000.

## 5. Reliability — the offline queue (#1151, #1152)

- **Last-unit conflict:** two registers sell the same unit offline. The first
  replay succeeds; the second gets a 409 and is filed in "needs review" with its
  error — never silently oversold. Covered by a unit test.
- **Stale sale warning:** once a queued sale has waited 15 minutes the POS header
  says "oldest over 15 min", so a stuck replay is visible instead of a permanent
  count. The check is an exported helper with unit coverage.
- **Concurrent cashiers:** five rounds of fifteen parallel sales against five
  units sold exactly five each time, refused the rest with 409 and left stock at
  zero; two parallel sales of one serial allowed exactly one. Covered by
  `tests/test_stock_concurrency.py`.
- **Concurrent money (fixed):** the same test found two real races. Two parallel
  refunds of one line both succeeded, and two parallel balance collections both
  completed the sale. `_refund_order` and `collect_order` now lock the order row,
  so the second request is refused and the totals stay correct; `mark_order_paid`
  already locked. 14 refund/approval and reservation tests pass with the lock.

## 6. Onboarding — the restaurant floor is part of setup (#1153)

Restaurants whose plan includes table management now get a **Set up your tables**
step in the guided journey, marked done once the store has a table. "Show me"
opens Settings → Tables directly. Verified against the QA restaurant tenant (3/5,
step done) and the shop tenant (no step).

## 7. Test quality (#1154)

The guide-screenshot E2E sweep now polls `naturalWidth` instead of reading it
immediately. The screens are `loading="lazy"`, so the decode can lag visibility;
this flaked once on a loaded CI runner on a test-only branch.

## 8. Guide screenshots refreshed

The two Orders captures predated the BUG-002 rename of the summary card. They
were regenerated with the existing pipeline (`seed_guides_demo.py` /
`seed_restaurant_guides_demo.py` plus `capture-guide-screens.mjs` /
`capture-restaurant-screens.mjs`) against the guide demo workspaces, so
`orders.jpg` and `restaurant-orders.jpg` now show **"Collected (incl. tax)"** with
the same demo orders. `inventory.jpg` was checked and is current ("Stock at cost";
the BUG-014 wording is the Team page's inventory-value card, not this screen).
The E2E sweep still only proves the images load, so a label change remains a
manual recapture step.

## Results on merged `main`

| Gate | Result |
|---|---|
| Backend suite, clean database | **1050 passed** in 13:58 |
| Web unit tests | **383 passed** |
| Web build | success |
| CI | 10/10 on every PR in this series |
| PRs | #1147–#1154 |

## Not done, and why

- **Historical serial-cost rewrite** — needs owner approval on real data; the
  audit and repair scripts are ready.
- **Stock-consistent order volume**: order volume was measured with synthetic rows (`SCALE_100K.md`); a load test through the real sale pipeline with concurrent cashiers is still a separate programme.
- **Session/invitation hardening** — separate scope, not part of this list.
- **Hardware/live services** — unchanged: `HARDWARE_ACCEPTANCE_PLAN.md`.
