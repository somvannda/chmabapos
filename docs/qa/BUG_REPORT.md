# Bug Report

Severity: Critical / High / Medium / Low.
Status: Confirmed (reproduced + evidence) or Suspected (not yet reproduced).
No application code has been changed by this program.

## Remediation status (branch `fix/qa-release-blockers`)

| ID | Fix | Verification |
|---|---|---|
| BUG-001 | Add fully refunded orders back to the revenue base before subtracting refunds once; allow a negative net | `test_report_refund_net.py` |
| BUG-013 | A serial line is costed from its own units; a unit without cost falls back to variant/product cost, never a pooled batch layer | `test_serial_sale_cost_fallback.py` |
| BUG-015 | `GET /shifts/open` computes live totals with `apply_shift_totals` | `test_shift_open_totals.py` |
| BUG-022 | `createOrder` rethrows so the POS can queue a retryable cash sale offline | live outage → queue → reconnect → order `CHM-000003` |
| BUG-023 | Queueing sets the offline counter, so the header shows "sale(s) queued offline" | same live run |
| PERF-001 | `/inventory` loads balances, variants and serial counts in batches | 50k: 24.7 s → **1.64 s** |
| PERF-002 | `/products` no longer builds an `IN (every id)` list; joins company-scoped rows | 50k: 500 → **200 (2.1 s, 28 MB)** |
| BUG-002 | Orders summary relabelled **"Collected (incl. tax)"** | UI |
| BUG-014 | Inventory card states **"On hand × product cost"** | UI |
| SEC-002 | Margin, condition, custom and GDT reads require `reports.view`; summary stays readable for the cashier dashboard | `test_report_rbac.py` |
| SEC-003 | Order creation requires `sales.create` (owner/manager/cashier or a custom role) | `test_sales_role_guard.py` |
| SEC-004 | Refunds/cancels, shifts, held tickets, customers and deliveries require the matching sales roles | `test_sales_role_guard.py` |
| SEC-005 | Catalog/inventory/order lists require their view permissions; workspace loader tolerates 403 | `test_custom_role_reads.py` |
| PM-001 | Supplier cost quotes (`GET /products/{id}/supplier-prices`) require `purchasing.view`; cashiers no longer see purchase cost | `test_permission_gaps.py` |
| PM-002 | Reservations create/update/delete require `dining.operate` (owner/manager/cashier) | `test_permission_gaps.py` |
| PM-003 | The deprecated `POST /customers/{id}/redeem` requires `loyalty.redeem` | `test_permission_matrix.py` |
| PM-004 | Emailing a receipt and rescheduling a pickup require `sales.create`; an inventory manager cannot touch a sale | `test_permission_gaps.py` |
| BUG-024 | Two parallel refunds of the same line both succeeded (double refund); `_refund_order` now locks the order row and the second is refused | `test_stock_concurrency.py` |
| BUG-025 | Two parallel balance collections both completed the sale (double collect, plus a deadlock); `collect_order` now locks the order row | `test_stock_concurrency.py` |
| BUG-004 | Refund steppers have `aria-label` increase/decrease | UI |
| BUG-005 | Tender seed is rounded to cents before it reaches the input | UI |
| BUG-008 | Dashboard greeting uses the signed-in person's first name | UI |
| BUG-009 | Kitchen board shows "No course" instead of "OTHER" | UI |
| BUG-010 | Restaurant setup seeds **Main floor / T1 (4 seats)** | `test_restaurant_setup_floor.py` |
| BUG-012 | Warranty uses calendar months (Jan 31 + 1 = Feb 28) | `test_timeutil.py` |
| BUG-016 | Mixed tenders store their breakdown; reports split cash/KHQR/credit | `test_report_split_tender.py` |
| BUG-017 | `OrderRead` exposes `loyalty_awarded` and `redeemed_points` | `test_order_loyalty_response.py` |
| BUG-018 | Same phone **and** email returns 409 | `test_customer_duplicate.py` |
| BUG-020 | Split refunds record a per-tender breakdown; shift cash-refund totals use the cash part | `test_refund_breakdown.py` |
| GDE-001…009 / BUG-021 | Guide copy corrected and pushed to existing databases by `20261208_refresh_guide_copy` | `test_guide_copy_qa_fixes.py` |

Withdrawn after retest:

- **BUG-011** — the backend already refuses opening stock on a serial product
  (`400 "Serial-tracked products start at 0..."`) and the form hides the field
  with that instruction. The earlier observation was the form doing the right
  thing; no defect.
- **BUG-019** — a partial `PATCH` preserves values; set expiry 30 then patched
  only `enabled` and it stayed 30. The original 0 was simply the previous default.
- **SEC-001** — the query parameter was never read; the header path returns 404.

No open code or guide defect remains from this audit.

**Permission matrix gate:** `tests/test_permission_matrix.py` now pins the guard
for all 166 routes under a business prefix. Adding a route without a decision in
`EXPECTED` fails CI, and a mutating route without a role/permission guard fails
outright. Building that matrix is what surfaced PM-001-PM-004: four
sales-adjacent routes and one supplier-cost read had no role decision.
`GET /reports/consolidated` already checked owner/manager inline; it now uses the
shared `manager_roles` guard so the matrix can see it.

**Historical serial costs:** the sale-time fix does not rewrite old rows. Run
`audit_serial_sale_costs.py` against a staging copy of production, then repair a
mismatch in two explicit steps:

1. `backfill_serial_unit_costs.py --order-number <no>` copies the variant/product
   cost onto a costless sold unit (dry-run by default).
2. `repair_serial_sale_cost.py --order-number <no> --apply` freezes that cost on
   the sale and its stock movement.

Re-run the audit; it must report zero. The local row `AIS-000005` was repaired
this way: unit and line cost `452.57`, audit `0 mismatch(es)`, margin moved from
an implied 100% (no cost) to 24.6%. Production runs still need owner approval.

New serial units now default their cost from the variant/product catalog when the
operator does not type one, so the mismatch cannot be created going forward.

---

## BUG-001 — "Net after refunds" is floored at $0.00 and double-counts full refunds

- **Severity:** High (financial reporting incorrect)
- **Status:** Confirmed
- **Vertical:** coffee (engine-wide code path)
- **Module:** Reports → summary
- **Environment:** local dev, web `5173`, API `8001`, DB `chmaba_v1`
- **Preconditions:** store with two paid orders: CHM-000001 $7.70, CHM-000002 $1.65.
- **Steps:**
  1. Open Orders → CHM-000001 → More actions → Refund → refund $7.70.
  2. Open Reports → This month.
- **Expected:** paid sales $1.65 minus refunds $7.70 = **-$6.05**
  (or, at minimum, $1.65 if refunds are netted against their own order).
- **Actual:** `Net after refunds = $0.00`, while `Gross sales = $1.50`,
  `Refunds = $7.70`, `Transactions = 1`. The figures are mutually inconsistent.
- **Evidence:** API `chmabapos_api/app/api/v1.py:11327`:
  `net_after_refunds = (net - refund_total).quantize(...) if net > refund_total else Decimal("0.00")`.
  Full refund also flips the order to `refunded`, so it leaves `net` **and** is
  subtracted again via `refund_total` — double counting, then clamped to zero.
- **Impact:** a store cannot see a negative/over-refunded day; refund-heavy days
  report $0 instead of the real loss. Dashboard/projection inherit the value.
- **Recommendation:** compute refunds against the refunded orders' revenue even
  after status change (or keep refunded orders in revenue and subtract refunds
  once). Allow negative net; never floor a financial total.
- **Regression case:** `COF-REP-003` (below).

## BUG-002 — Same label "Gross sales" means tax-inclusive in Orders and pre-tax in Reports

- **Severity:** Medium (misleading reporting)
- **Status:** Confirmed
- **Steps:** Orders page shows `Gross sales $1.65` (order total incl. 10% tax);
  Reports shows `Gross sales $1.50` (pre-tax, labelled "Paid orders, pre-tax").
- **Impact:** users comparing screens see different "gross sales" for the same data.
- **Recommendation:** one definition everywhere; label Orders figure
  "Collected (incl. tax)" or show both revenue and tax.

## BUG-003 — Post-sale UI unresponsive: blocking browser print dialog (root cause found)

- **Severity:** Low (environment/configuration, not an application defect)
- **Status:** Resolved — root cause confirmed, not a product bug
- **Steps:** complete a sale while `auto_print_receipt` is on (the default) and
  `print_method` is `browser`.
- **Actual:** 120 ms after the sale, `printViaSheet` calls `printDocument`, which
  degrades to `window.print()`. In a normal desktop browser that opens a native,
  renderer-blocking print dialog, so snapshots/evaluate/reload time out until a
  human dismisses it. Reproduced on coffee (first sale) and restaurant (ticket
  settle). Orders were always created correctly server-side.
- **Confirmation:** set `auto_print_receipt=false` for the restaurant store, then
  completed another sale — the page stayed responsive and no dialog appeared.
- **Impact:** none on a POS station launched with `--kiosk-printing` (the
  documented deployment), where `window.print()` is silent. On an ordinary
  browser it is one extra dialog per sale, which is expected behaviour for
  auto-print.
- **Recommendation:** keep the default for POS kiosks, but surface the print
  method in onboarding and consider suppressing auto-print when the app detects a
  normal (non-kiosk) session. Document that QA automation must disable auto-print
  or run with kiosk printing.

## BUG-004 — Refund quantity steppers have no accessible names

- **Severity:** Low (accessibility)
- **Status:** Confirmed in DOM snapshot: two modal buttons expose empty names and
  only `disabled` state. Screen-reader users cannot tell + from −.
- **Recommendation:** `aria-label="Increase quantity"` / `"Decrease quantity"`.

## BUG-005 — Payment amount field seeded with binary-float noise

- **Severity:** Low (cosmetic)
- **Status:** Confirmed
- **Actual:** Complete-payment amount input value `7.699999809265137` (displayed as
  7.7 elsewhere). Money should be quantized before it reaches the input.

## BUG-006 — Plan chooser exposes test plans in the local catalogue

- **Severity:** Low (data hygiene; verify environment)
- **Status:** Confirmed locally
- **Actual:** onboarding step 3 lists "Same plan $10.00" and "Notice plan $12.00"
  alongside Free/Starter/Pro. Likely seeded local data; must be checked against
  the production plan table before release.

## BUG-007 — Guest landing page logs a 401 on `/auth/refresh`

- **Severity:** Low (console noise)
- **Status:** Confirmed
- **Actual:** unauthenticated visit fires `GET /api/v1/auth/refresh` → 401 and an
  error-level console entry. Harmless but noisy and may confuse monitoring.

## BUG-009 — Kitchen board labels an unassigned course as "OTHER"

- **Severity:** Low (UX)
- **Status:** Confirmed
- **Actual:** a held dine-in ticket with no course set shows a badge reading
  `OTHER` on the Kitchen board (identical to the course value `other` uppercased).
  The drawer itself says "No course".
- **Recommendation:** render "No course" or omit the badge when unassigned.

## BUG-010 — Restaurant onboarding never surfaces the tables step

- **Severity:** Medium for restaurant readiness (onboarding gap)
- **Status:** Confirmed
- **Actual:** choosing Restaurant and ticking "Serve dine-in tables" does not seed
  an area or table, and after activation the guided setup still offers only
  "Ring up your first sale". Floor shows an empty state whose only pointer is
  "Add areas and tables in Settings → Tables". A new owner must discover the
  tables configuration unaided before the restaurant's primary surface works.
- **Recommendation:** add a tables step to the restaurant setup journey (and seed
  a default area/table, or deep-link the empty state straight into
  Settings → Tables).

## BUG-008 — Dashboard greets the company name, not the person

- **Severity:** Low (UX)
- **Status:** Confirmed
- **Actual:** "Good evening, QA Coffee 1207" (company) instead of the signed-in
  user's name ("QA Coffee Owner"). Other surfaces use the user's name.

## BUG-011 — Opening stock is silently discarded for a serial-tracked product

- **Severity:** Medium (data-entry loss / confusing stock)
- **Status:** Confirmed
- **Steps:** Products → Add product; set opening stock **1**, tick
  **Track serials / IMEI**, add no serials. Save. Open POS.
- **Expected:** either reject the save ("add serial units"), or keep 1 on hand and
  warn that units must be registered before selling.
- **Actual:** the form accepted opening stock 1, but inventory ended at **0**
  (`QA Phone Y`, `on_hand=0`) and POS showed **"0 left"** with the tile disabled.
  Nothing told the user the entered number was ignored.
- **Impact:** a merchant believes they have stock on hand that the register will
  never sell. Integrity is preserved (no phantom sale), but the data entry is lost.
- **Recommendation:** when serial tracking is on, make opening stock derive from
  the serial list, or block save/flag it until at least that many units exist.

## BUG-012 — 12-month warranty expires five days early (360-day year)

- **Severity:** Low (warranty accuracy)
- **Status:** Confirmed
- **Evidence:** unit sold 2026-12-07 with 12 customer months →
  `customer_warranty_until = 2027-12-02`; supplier warranty likewise
  2027-12-02 from receipt on 2026-12-07.
- **Cause:** months are converted as 12 × 30 days rather than calendar months.
- **Impact:** every warranty is short by 5–6 days a year; consumer-facing promise
  and claim eligibility can disagree at the boundary.
- **Recommendation:** use calendar month arithmetic (`relativedelta`/`dateutil`)
  or state "360 days" in the UI.

## BUG-013 — Serialized sale can take COGS from an unrelated unit (margin overstated)

- **Severity:** **High** (financial correctness)
- **Status:** Confirmed
- **Preconditions:** QA Phone X with one unit costed 200; a trade-in unit accepted
  at 100 joined stock; both units sellable.
- **Steps:** sell the original unit (cost froze at 200, correct). Accept a $100
  trade-in of the same model. Sell another unit, selecting serial `QA-IMEI-002`
  (its `cost_price` is null).
- **Expected:** the sold unit's cost (200, or 210 after the PO receipt).
- **Actual:** `order_items.cost_price = 100.00` for the second sale — the cost of
  the **trade-in unit**, not the unit sold. Reports then showed revenue 600,
  cost 300, margin 300 / 50.0%. Correct cost is at least 400 → margin 200 / 33.3%.
- **Evidence:** `order_items` rows 200.00 then 100.00; serials `QA-IMEI-001/002`
  have `cost_price = NULL`; `TRADE-IN-001` has 100.00.
- **Root cause (suspected):** costing falls back to store cost layers when the
  sold serial has no frozen cost, so an older/cheaper trade-in layer is consumed
  by an unrelated unit.
- **Impact:** gross profit and margin are overstated on every serialized sale
  whose unit lacks a cost, exactly the electronics workflow.
- **Recommendation:** require/derive a cost for each serial (purchase receipt or
  trade-in assessment), and at sale time consume that unit's cost, not a shared
  layer. Add a regression test mixing new stock and trade-in stock.

## BUG-014 — Inventory value card ignores receipt costs

- **Severity:** Low (definitional reporting)
- **Status:** Confirmed
- **Steps:** receive 3 × Sample Phone Case at 2.50 on top of 10 units at 2.00.
- **Expected (weighted average / actual cost):** 10×2.00 + 3×2.50 = **27.50**
  (average 2.115/unit).
- **Actual:** the dashboard's "Inventory value — On hand × cost" uses the product
  cost 2.00, so it shows **26.00**. `inventory` still reports `cost_price: 2.00`
  while the stock movements correctly record 2.50.
- **Why it matters:** margin and COGS use receipt layers, but the headline stock
  value does not; the two surfaces disagree by the receipt uplift.
- **Recommendation:** value stock from the same cost layers used for COGS, or
  rename the card to "At product cost" and link a true valuation report.

## BUG-015 — Open-shift summary reports zero sales until the shift is closed

- **Severity:** Medium (live financial summary wrong)
- **Status:** Confirmed
- **Steps:** open a shift with float 100, take a cash sale of 3.85, then call
  `GET /shifts/open` before closing.
- **Expected:** `sales_total 3.85`, `expected_cash 103.85`, `orders_count 1`.
- **Actual:** `sales_total 0.00`, `cash_received 0.00`, `expected_cash 0.00`,
  `orders_count 0`. The correct figures appear only after `POST /shifts/{id}/close`
  (3.85 / 103.85 / difference 0.00).
- **Cause:** `GET /shifts/open` returns the stored row as-is; totals are only
  computed by `apply_shift_totals` during close.
- **Impact:** any live shift view, cashier display or manager dashboard reading
  the open shift sees zero sales and a zero expected drawer for the whole
  session. Closing still reconciles correctly.
- **Recommendation:** compute totals for the open shift on read (same function
  used at close), or update them on each order/refund. Add a regression test
  that reads `/shifts/open` after a sale.

## BUG-016 — Split tenders are collapsed to "mixed" with no breakdown

- **Severity:** Low (reporting granularity)
- **Status:** Confirmed
- **Steps:** pay a 1.65 order with two cash tenders (1.00 + 0.65).
- **Expected:** two payment rows (or one row with the tender breakdown).
- **Actual:** a single `payments` row `provider=mixed, amount=1.65`, no metadata.
  A trade-in+cash sale behaves the same (`mixed 330` although 100 was credit and
  230 cash).
- **Impact:** reports can show that an order was "Mixed" but cannot say how much
  was cash, KHQR or store credit; cash-drawer and payment-method analysis lose
  the split.
- **Recommendation:** persist each tender (or a JSON breakdown in `metadata`) and
  aggregate from it.

## BUG-017 — Order API response omits loyalty award/redemption

- **Severity:** Low (API completeness)
- **Status:** Confirmed
- **Evidence:** `orders.loyalty_awarded` and `orders.redeemed_points` are stored
  correctly (1, 3, 0 and 0, 0, 3 across three orders), but `POST /orders` and
  `GET /orders/{id}` return `null` for both fields.
- **Impact:** clients cannot confirm points from the order payload; the UI has to
  re-read the customer. Any integration (receipts, analytics) loses the link.
- **Recommendation:** expose both fields in `OrderRead`.

## BUG-018 — Duplicate customers are accepted silently

- **Severity:** Low (data quality)
- **Status:** Confirmed
- **Steps:** create a customer with phone `+855100000011` and email
  `qa.dup@example.com`; repeat with the same phone and email.
- **Expected:** 409, or a "possible duplicate" prompt / merge.
- **Actual:** both return 201 and two separate customer records exist.
- **Impact:** purchase history, loyalty points and statements split across
  duplicates; cashiers cannot tell which record to use.
- **Recommendation:** detect an exact phone/email match and return a duplicate
  warning with an explicit "create anyway", or provide a merge action.

## BUG-019 — Partial public-order settings PATCH resets unspecified fields

- **Severity:** Low (API semantics)
- **Status:** Confirmed
- **Steps:** `PATCH /stores/{id}/public-order` with only
  `{"enabled": true, "require_online_payment": true}`.
- **Expected:** `unpaid_order_expiry_minutes` and `chat_enabled` keep their values.
- **Actual:** the response shows `unpaid_order_expiry_minutes: 0` and
  `chat_enabled: true` — fields not sent were replaced with defaults.
- **Impact:** an integration doing a partial update can silently change how long
  unpaid orders live (0 = immediate expiry) instead of leaving it alone.
- **Recommendation:** merge the patch into existing settings, or require the
  full object.

## BUG-020 — Refund of a mixed/trade-in sale collapses to one method

- **Severity:** Medium (financial reporting / settlement)
- **Status:** Confirmed
- **Steps:** refund an order paid with trade-in 100 + cash 230, using
  `method: "original"`.
- **Expected:** the refund split mirrors the sale (100 credit reversal, 230 cash),
  and the trade-in is reversed or marked refunded.
- **Actual:** the whole **330.00** refund is stored with `method = "trade_in"`;
  the trade-in stays `accepted` and still linked to the refunded order.
  Cash-refund totals and the cash drawer therefore understate the real payout.
- **Guard verified:** the credit cannot be spent twice (a new sale reusing it
  returns 400 "Trade-in is not available for this sale").
- **Recommendation:** resolve `original` per tender, or force cash/card when a
  split sale is refunded; reverse or flag the linked trade-in.

## BUG-021 — Discount approval policy is not enforced

- **Severity:** Medium (policy gap)
- **Status:** Confirmed
- **Steps:** set the policy `discount: approval, threshold 0, approvers ["owner"]`,
  then have a **cashier** take a sale with a 0.50 discount.
- **Expected:** 202 pending approval (as the policy and the setup guide imply).
- **Actual:** order paid immediately (201), discount applied, no approval request.
  The underlying design is review-only for discounts (documented in
  `docs/approval-enforcement.md`), but the policy UI/API and the coffee margin
  guide both describe it as a blocker.
- **Impact:** a merchant who turns on discount approval still lets cashiers
  discount freely; refunds and stock write-offs are gated, discounts are not.
- **Note (retest):** the Settings → Approval policy card itself says
  "Enforcement for refunds and discounts is coming next; for now this stores your
  policy." So the control is honest; the mismatch is the coffee margin **guide**,
  which tells the owner to turn it on as if it blocks. Fix the guide copy (GDE-006)
  rather than the policy engine, or build the synchronous manager override.
- **Recommendation:** either implement synchronous manager approval for discounts
  or label the mode "review only" in the policy UI and the guides.

## BUG-022 — A cash sale is not queued when the API is unreachable

- **Severity:** Medium (reliability)
- **Status:** Confirmed
- **Steps:** open the POS while the API is up, then stop the API (and in a second
  run, stop the Vite server so `fetch` fails at the network layer). Add an item
  and press Complete sale.
- **Expected:** the existing offline queue stores the cash sale and the cashier can
  keep serving, with the sale syncing later.
- **Actual:** the payment modal shows the raw error **"Request failed (502)"** /
  **"Failed to fetch"**, the cart stays in the modal, no offline entry is written
  (`localStorage` has no queued order), and the sale cannot complete.
- **Impact:** a backend outage or flaky connection stops cash sales at the counter,
  despite the app shipping offline-queue code and a "Connected to Chmaba API"
  indicator that stays green.
- **Recommendation:** treat transport failures and 5xx from order creation as
  offline-queueable for cash tenders, and drive the connectivity badge from the
  result instead of a static string.

## BUG-023 — Connectivity indicator stays "Connected" during an outage

- **Severity:** Low (UX)
- **Status:** Confirmed (seen during BUG-022)
- **Actual:** with the API stopped, the register header still read "Connected to
  Chmaba API" while the sale failed with 502. The indicator does not reflect the
  failed request.
- **Recommendation:** set the badge from the last request outcome and show a clear
  "Working offline" state.
