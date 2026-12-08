# Test Cases & Execution Results

Legend: PASS = executed, expected observed. FAIL = executed, wrong result.
SUSPECT = one observation, needs reproduction. NOT RUN / BLOCKED = never counts as pass.

## Coffee (`COF`)

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| COF-AUTH-001 | Sign up with new email | 201 + verification screen | verification screen, email in MailHog | PASS |
| COF-AUTH-002 | Wrong OTP is rejected | error, no session | error shown, no session | PASS |
| COF-AUTH-003 | Correct OTP verifies and enters setup | setup/company | setup/company | PASS |
| COF-AUTH-004 | Expired/used OTP rejected | 400 | NOT RUN | NOT RUN |
| COF-AUTH-005 | Password recovery | email + reset | NOT RUN | NOT RUN |
| COF-ONB-001 | Company step required fields | Continue disabled until filled | disabled | PASS |
| COF-ONB-002 | Vertical selection persists | Café label + coffee categories | coffee defaults | PASS |
| COF-ONB-003 | Questions step defaults | one store / just me | defaults | PASS |
| COF-ONB-004 | Plan step → Starter checkout | activation screen | activation screen | PASS |
| COF-ONB-005 | Mock payment activates workspace | dashboard | dashboard | PASS |
| COF-ONB-006 | Seeded categories and samples | Coffee/Tea/Bakery/Cold drinks + 3 items | present | PASS |
| COF-ONB-007 | Guide "Create your workspace" matches UI | matches | not audited | NOT RUN |
| COF-POS-001 | Add 2× Latte + 1× Cappuccino | subtotal 7.00, tax 0.70, total 7.70 | exact | PASS |
| COF-POS-002 | Cash tender completes sale | paid order, stock −2/−1 | exact | PASS |
| COF-POS-003 | Post-sale UI stays responsive | responsive | first sale froze, second fine | SUSPECT → BUG-003 |
| COF-POS-004 | Discount % | total reduced correctly | NOT RUN | NOT RUN |
| COF-POS-005 | Split/mixed tender | two payments sum to total | NOT RUN | NOT RUN |
| COF-POS-006 | Hold / resume order | cart restored | NOT RUN | NOT RUN |
| COF-POS-007 | Barcode/SKU scan lookup | item added | NOT RUN | NOT RUN |
| COF-POS-008 | Variants & modifiers (coffee pack) | price delta applied | NOT RUN | NOT RUN |
| COF-POS-009 | Split cash+cash tender | paid 1.65 | paid, stored as "mixed" | PASS (granularity → BUG-016) |
| COF-POS-013 | Discount approval policy | cashier discount held | applied immediately, no approval | FAIL → BUG-021 |
| COF-POS-014 | Offline cash sale when API unreachable | queued, cashier continues | raw 502 / "Failed to fetch", not queued | FAIL → BUG-022 |
| COF-POS-015 | Connectivity badge during outage | offline state | still "Connected to Chmaba API" | FAIL → BUG-023 |
| COF-POS-016 | KHR tender at 4100 | 6765 KHR pays 1.65 | paid, payment normalised to USD 1.65 | PASS |
| COF-POS-017 | Tax-inclusive pricing | total unchanged, tax extracted | subtotal 1.50, tax 0.14, total 1.50 | PASS |
| ADM-001 | Admin API with super_admin | 200 on overview/companies/plans/users | 200 | PASS |
| ADM-002 | Admin API with normal token | 403 | 403 "Platform admin access required" | PASS |
| ADM-003 | Admin UI pages | load without error | overview, companies, users, subscriptions, plans, activity, payments | PASS |
| COF-POS-010 | KHQR without payment link | clear refusal | 400 "KHQR checkout is unavailable…" | PASS (guard) |
| COF-POS-011 | Underpayment | rejected | 400 "short by 0.65 USD" | PASS |
| COF-POS-012 | Zero quantity | rejected | 422 greater_than 0 | PASS |
| COF-ORD-001 | Orders list shows paid orders and filters | 2 orders, totals | correct | PASS |
| COF-ORD-002 | Full refund restores stock | status refunded, stock restored | exact | PASS |
| COF-ORD-003 | Refund modal a11y | named controls | unnamed +/− | FAIL → BUG-004 |
| COF-ORD-004 | Void paid order | approval/void path | NOT RUN | NOT RUN |
| COF-INV-001 | Opening stock valuation | 46.00 | 46.00 | PASS |
| COF-INV-002 | Sale decrements on-hand | 18/19/20 | exact | PASS |
| COF-INV-003 | Adjust / restock / transfer | movements recorded | adjust via approval, transfer −10/+10 correct | PASS |
| COF-INV-004 | Concurrent oversell guard | 5 units, 10 parallel orders | 5 paid, 5 × 409, on hand 0 | PASS |
| COF-PROD-001 | Product validation | reject bad input | negative price/empty name/missing SKU 422; duplicate SKU 409 | PASS |
| COF-PROD-002 | Duplicate customer | dedupe or warn | duplicate phone+email allowed silently | FAIL (low) → BUG-018 |
| COF-ORD-005 | Over-refund | rejected with remaining qty | 409 "Only 1.000 … can be refunded" | PASS |
| COF-ORD-006 | Inactive product order | rejected | 400 "One or more products are not available" | PASS |
| COF-ORD-007 | Duplicate submission (client_order_id) | one order | replay returned CHM-000014, one DB row | PASS |
| COF-ONL-001 | Public storefront order | held ticket source online | label "Online order", source online, open | PASS |
| COF-ONL-002 | Online payment without provider | clear refusal | 409 "Online payment is unavailable right now" | PASS (guard) |
| COF-ONL-003 | Partial settings PATCH | keep unspecified fields | expiry reset to 0, chat true | FAIL (low) → BUG-019 |
| COF-REP-001 | Gross sales pre-tax | 8.50 | 8.50 | PASS |
| COF-REP-002 | Margin by product/category | 8.50/3.30/5.20, 61.2% | exact | PASS |
| COF-REP-003 | Net after refunds after full refund | -6.05 | 0.00 | **FAIL → BUG-001** |
| COF-REP-004 | CSV export matches screen | identical figures | NOT RUN | NOT RUN |
| COF-REP-005 | Consolidated report (Pro) | per-store sums equal totals | 301 tx, gross 301.00, net 331.10; second store 0 | PASS |
| PERF-002 | Catalogue at 50k products | loads or paginates | 500, 32,767 SQL parameter limit | FIXED; pagination added |
| PERF-003 | Pagination | limit/offset pages | 5 items → 2/2/1; inventory 3/3/2 | PASS |
| PERF-004 | Client pagination at 50k | bounded first page + load more + POS search | initial limit=1000; 1,000→2,000; SKU 49999 added | PASS |
| COF-SET-001 | Tax rate change applies to next sale | new rate | NOT RUN | NOT RUN |
| COF-TEAM-001 | Invite staff + role restriction | restricted views | NOT RUN | NOT RUN |
| COF-BIL-001 | Plan limits enforced | 300 tx free cap | 300 OK, 301st 403 "Free plan transaction limit reached" | PASS |
| COF-BIL-002 | Free plan feature set | refunds/roles/purchasing off | effective_plan capabilities correct | PASS |
| COF-BIL-003 | Upgrade free → Starter | mock payment activates | checkout 201 → complete 204 → starter active, limit 5000 | PASS |
| COF-BIL-004 | Order after upgrade | #301 succeeds | CHM-000301 paid | PASS |
| COF-BIL-005 | Schedule downgrade | scheduled, current unchanged | scheduled free, current starter, paid_through +1 month | PASS |
| COF-BIL-006 | Usage endpoint | 300/300 then reset on upgrade | 300/300, remaining 0 before upgrade | PASS |
| COF-BIL-007 | Store limit on Starter | 2 allowed, 3rd blocked | 2nd 201, 3rd 403 "Starter plan allows 2 store(s)" | PASS |
| COF-BIL-008 | Cancel pending checkout | plan unchanged | pro checkout cancelled, starter still active | PASS |

## Restaurant (`RES`)

Tenant `QA Restaurant 1207` / store `QA Restaurant Main` / Starter.

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| RES-ONB-001 | Signup + email verification | verify → setup | verify → setup | PASS |
| RES-ONB-002 | Vertical selection | restaurant packs | Floor + Kitchen appear, no trade-ins | PASS |
| RES-ONB-003 | Dine-in option honoured | tables pack on | Floor/Kitchen visible | PASS |
| RES-ONB-004 | Plan activation | workspace | workspace | PASS |
| RES-ONB-005 | Onboarding includes tables step | guided tables setup | only "first sale"; empty floor | **FAIL → BUG-010** |
| RES-TBL-001 | Empty Floor pointer | explains where to add tables | correct text | PASS |
| RES-TBL-002 | Create area | persisted | Ground floor | PASS |
| RES-TBL-003 | Create table with seats | T1, 4 seats | exact | PASS |
| RES-TBL-004 | Floor tile reflects ticket | occupied, items, total | 5 items · $10.45 | PASS |
| RES-POS-001 | Dine-in preselected from floor | Dine-in + T1 + seats | S1–S4 shown | PASS |
| RES-POS-002 | Ticket totals | 9.50 / 0.95 / 10.45 | exact | PASS |
| RES-POS-003 | Hold ticket | modal 5 items / 10.45 | exact | PASS |
| RES-KIT-001 | Kitchen board shows ticket | T1, lines, quantities | exact | PASS |
| RES-KIT-002 | Course badge when unassigned | "No course" | "OTHER" | FAIL → BUG-009 |
| RES-TKT-001 | Ticket drawer actions | split/merge/move/serve/seat/course | present | PASS |
| RES-TKT-002 | Split ticket (1 of 2 Spring Rolls to no table) | two tickets, correct totals | original 6.05, new 2.20 | PASS |
| RES-TKT-003 | Merge split ticket back | one ticket, original lines | LL×1 + SR×2 | PASS |
| RES-TKT-004 | Fire by course / mark served | status transitions | fire 200, served 200 | PASS |
| RES-POS-004 | Resume held table ticket | cart restored, table kept | restored, T1 retained | PASS |
| RES-ORD-001 | Settle dine-in ticket | paid, dine_in, table set, table freed | paid / dine_in / table_id / available | PASS |
| RES-ORD-002 | Partial refund (1 of 2 Spring Rolls) | refund 2.20, stock +1 | 2.20, 18→19 | PASS |
| RES-ORD-003 | Reports after partial refund | gross 10.50, net 11.55, refunds 2.20, net after 9.35 | exact | PASS |
| RES-ORD-004 | Cancel paid order under approval | 202 pending, then cancelled + stock back | cancelled, 9→10 | PASS |
| RES-INV-001 | Ticket stock decrement | 14 / 18 / 28 | exact | PASS |
| RES-ORD-002 | Held row consumed on settle | 0 held | 0 | PASS |
| RES-POS-005 | Post-sale responsiveness with auto-print off | responsive | responsive | PASS |
| RES-POS-006 | Discount + tip + tax | 7.00 − 1.00 = 6.00; tax 0.60; tip 0.50; total 7.10 | exact | PASS |
| RES-SHF-001 | Open shift / sale / close | expected 103.85, difference 0 | exact on close | PASS |
| RES-SHF-002 | Live open-shift totals | sales 3.85 during shift | 0.00 until close | **FAIL → BUG-015** |
| RES-APP-001 | Manager refund under approval policy | 202 pending, nothing executed | 202 pending, order unchanged | PASS |
| RES-APP-002 | Owner approves request | refund executes once | refund 3.85, order refunded, queue empty | PASS |
| RES-RSV-001 | Reservation create/seat/delete | booked → seated → deleted | exact | PASS |
| RES-NOT-001 | Email receipt with no address | clear refusal | 400 "no customer email" | PASS |
| RES-NOT-002 | Email receipt to customer | delivered | 200, MailHog "Your receipt for CHM-000008" | PASS |
| RES-NOT-003 | Receipt content | item, subtotal, tax, total | Iced Tea 1.00, tax 0.10, total 1.10 | PASS |
| RES-NOT-004 | Refund notification email | sent with amount/order | "Refund processed · CHM-000009", USD 3.85 | PASS |
| RES-INV-003 | Manager stock write-off under approval | 202 pending, then executes | 26→20 approved, movement recorded | PASS |
| ELE-INV-002 | Adjust a serial-tracked product's balance | rejected | 400 "Add or remove a serial unit instead" | PASS |
| RES-LOY-001 | Earn loyalty points | 1 pt per USD | 3.85 order → 3 points, customer 1→4 | PASS |
| RES-LOY-002 | Redeem points | 3 pts = 3.00 off, tax on net | subtotal 3.50, discount 3.00, tax 0.05, total 0.55 | PASS |
| RES-LOY-003 | Order API exposes loyalty | awarded/redeemed returned | stored in DB, null in response | FAIL (low) → BUG-017 |
| RES-POS-006 | Auto-print default opens blocking dialog | documented kiosk behaviour | native dialog blocks tab | ENV → BUG-003 |
| RES-DEL-001 | Delivery create → assign → out → delivered | board states + delivered_at | none→assigned→out_for_delivery→delivered, driver set | PASS |
| RES-DEL-002 | Failed delivery | status failed, no delivered_at | failed, delivered_at null | PASS |
| RES-DEL-003 | Delivery sale decrements stock | Lok Lak −1, Spring Rolls −1 | 14→13, 19→18 | PASS |
| RES-QR-001 | QR-at-table ordering | token order lands on board | held ticket T1, source qr, open, unpaid | PASS |
| RES-QR-002 | Public order status | total/status by public token | total 3.85, open, unpaid | PASS |
| RES-QR-003 | Ordering disabled by default | clear refusal | 404 "Online ordering is not available" | PASS |
| RES-REP-001 | Dine-in revenue in reports | 10.45 | NOT RUN | NOT RUN |

## Mart (`MAR`)

Tenant `QA Mart 1207` / store `QA Mart Main` / Starter.

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| MAR-ONB-001 | Onboarding + Mart vertical | mart defaults | done | PASS |
| MAR-ONB-002 | Weight/batches answers persist | capabilities include both | persisted | PASS |
| MAR-INV-001 | Seed valuation | 46.80 | 46.80 | PASS |
| MAR-PROD-001 | Create kg product | price/cost/stock saved | QA Bananas 10 kg | PASS |
| MAR-PROD-002 | Potential margin | 10 × 0.70 = 7.00 | 7.00 | PASS |
| MAR-BAT-001 | Add batches to existing stock | allocates, not adds | 6 + 4 = 10 on hand | PASS |
| MAR-BAT-002 | Batch with expiry | expiry saved | BAN-B 2026-12-20 | PASS |
| MAR-POS-001 | Sell 1.5 kg | 2.25 / 0.23 / 2.48 | exact | PASS |
| MAR-POS-002 | Stock after weight sale | 8.5 | 8.5 | PASS |
| MAR-BAT-003 | FEFO consumption | earliest expiry first | BAN-B 4→2.5, BAN-A 6 | PASS |
| MAR-POS-003 | Barcode / SKU / name lookup | item found | all three resolved QA Bananas | PASS |
| MAR-INV-002 | Expiry alert near date | batch within 30 days | BAN-B, 2.5 left, 13 days | PASS |
| MAR-PROD-003 | Variants from mart pack | variant sale | NOT RUN | NOT RUN |
| MAR-REP-001 | Reports include weight sales | 2.48 | NOT RUN | NOT RUN |

## Electronics (`ELE`)

Tenant `QA Electronics 1207` / store `QA Electronics Main` / Starter.

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| ELE-ONB-001 | Onboarding + Electronics vertical | serials pack | Trade-ins + Manage serials appear | PASS |
| ELE-PROD-001 | Create serial-tracked product | saved | QA Phone X, 2 units | PASS |
| ELE-PROD-002 | Opening stock without serials | clear behaviour | stock silently 0, no warning | FAIL → BUG-011 |
| ELE-SER-001 | Add serials with warranty | units in stock | 2 in stock, 12/12 months | PASS |
| ELE-POS-001 | Serialized sale | pick exact unit | picker listed both units | PASS |
| ELE-POS-002 | Totals | 300 / 30 / 330 | exact | PASS |
| ELE-SER-002 | Unit marked sold + linked | sold, order item set | exact | PASS |
| ELE-SER-003 | Customer warranty starts at sale | 12 months from sale | 360-day year | FAIL → BUG-012 |
| ELE-SER-004 | Remaining unit untouched | 1 in stock | 1 | PASS |
| ELE-SER-005 | Add a serial without typing a cost | defaults to product cost | 200.00 | PASS |
| ELE-AUD-001 | Historical serial-cost audit | read-only, lists mismatches | AIS-000005 frozen null vs 452.57 | PASS |
| ELE-WAR-001 | Warranty claim lifecycle | open → approved → closed | WC-000001 open→approved→closed, cost 25 | PASS |
| ELE-WAR-002 | Warranty cost in reports | 25.00 / 1 claim | exact | PASS |
| ELE-CON-001 | Condition grading + report | grade saved, report lists sold units | graded good/80%; report groups sold units | PASS |
| ELE-TRN-001 | Trade-in / buyback credit | credit applied at POS | credit 100 applied, buyback 50 paid | PASS |
| ELE-TRN-002 | Buyback creates stock | unit added | BB-001, stock +1 | PASS |
| ELE-REP-001 | Condition / trade-in reports | correct totals | NOT RUN | NOT RUN |

## Shop (`SHP`)

Tenant `QA Shop 1207` / store `QA Shop Main` / Starter.

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| SHP-ONB-001 | Onboarding + General retail | barcode+variants | done | PASS |
| SHP-ONB-002 | Capability-driven nav | no Floor/Kitchen/Deliveries/Trade-ins | exactly absent | PASS |
| SHP-POS-001 | Sell 2 T-shirts | 10.00 / 1.00 / 11.00 | exact | PASS |
| SHP-INV-001 | Stock after sale | 10 | 10 | PASS |
| SHP-POS-002 | Variant sale | size/colour | NOT RUN | NOT RUN |
| SHP-POS-003 | Barcode scan | item added | NOT RUN | NOT RUN |
| SHP-VAR-001 | Create variants with stock | S/M with 3/2 | exact | PASS |
| SHP-VAR-002 | Sell 2 Medium at 12.00 | 24.00 + 2.40 tax | 26.40, line shows Medium | PASS |
| SHP-VAR-003 | Oversell empty variant | rejected | 409 "Insufficient stock … Medium" | PASS |
| SHP-RCP-001 | Receipt preview | item, variant, tax, total | Tee · Medium, 2×12, tax 2.40, total 26.40 | PASS |

## General (`GEN`)

Tenant `QA General 1207` / store `QA General Main` / Starter. The register limit
was cleared by restarting the API; the configured 5/hour limit was **not**
changed.

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| GEN-ONB-001 | Onboarding + Other/general | core only | done | PASS |
| GEN-ONB-002 | Capability-driven nav | no Floor/Kitchen/Deliveries/Trade-ins | exactly absent | PASS |
| GEN-INV-001 | Seed valuation | 66.00 | 66.00 | PASS |
| GEN-POS-001 | Sell 1 T-shirt | 5.00 / 0.50 / 5.50 | exact | PASS |

## Cross-module: trade-in, buyback, purchasing

| ID | Scenario | Expected | Actual | Status |
|---|---|---|---|---|
| ELE-TRN-001 | Accept trade-in with grade/battery | record + credit | $100, good, 85% | PASS |
| ELE-TRN-002 | Credit applied at checkout | due 330 → 230 | 230 | PASS |
| ELE-TRN-003 | Traded unit enters resale stock | in stock, cost 100 | exact | PASS |
| ELE-TRN-004 | Trade-in linked to settled sale | order_id set | set | PASS |
| ELE-TRN-005 | Buyback payout | cash 50, unit in stock | exact | PASS |
| ELE-ORD-001 | Refund a serialized sale | unit back in stock, warranty cleared | QA-IMEI-002 in_stock, sold_at/warranty null | PASS |
| ELE-ORD-002 | Refund method on mixed sale | split back to cash/credit | whole refund stored as `trade_in` | FAIL → BUG-020 |
| ELE-TRN-006 | Reuse a refunded trade-in credit | rejected | 400 "Trade-in is not available for this sale" | PASS |
| ELE-SRV-001 | Service ticket lifecycle | open → resolved, cost stored | repair 30.00, resolved | PASS |
| ADM-004 | Custom role CRUD (Pro) | create/list/delete | role_qa_auditor, 204 delete | PASS |
| CDS-001 | Customer display cart sync | item + total shown | Latte 2.50, tax 0.25, total 2.75 | PASS |
| CDS-002 | Customer display QR at payment | QR appears for KHQR | cash tender: no QR (expected); KHQR untested | PARTIAL |
| ELE-COST-001 | Serial COGS after mixed stock | sold unit's cost | took trade-in unit cost | **FAIL → BUG-013** |
| PUR-SUP-001 | Create supplier | saved | QA Supplier Co | PASS |
| PUR-PO-001 | Create PO (2 × 210) | ordered | PO-000001 | PASS |
| PUR-PO-002 | Receive with serials | stock +2, serials in stock | 1 → 3, both serials | PASS |
| PUR-PO-003 | Purchase movement cost | 2 @ 210 | exact | PASS |
| PUR-PO-004 | Partial receive | remaining open | 2 of 3 → partially_received, then received | PASS |
| PUR-PO-005 | Cancel / delete PO | cancelled, stock unchanged | cancelled, 200 delete, stock 15→15 | PASS |
| PUR-VAL-001 | Weighted-average valuation after receipt | 27.50 | card shows 26.00 (product cost) | FAIL → BUG-014 |


