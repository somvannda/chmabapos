# Financial & Inventory Reconciliation

Method: expected values computed from source rules **before** reading the app;
actual values read from UI, API and SQL. Tenant: `QA Coffee 1207`, store
`QA Coffee Main`, currency USD, 10% service tax (store default), cost method
weighted average from opening-balance receipts.

## Scenario COF-FIN-001 — Seeded opening stock valuation

| Item | Expected | Actual | Result |
|---|---|---|---|
| Iced Latte 20 @ 1.00 | 20.00 | 20.00 | PASS |
| Cappuccino 20 @ 0.80 | 16.00 | 16.00 | PASS |
| Iced Tea 20 @ 0.50 | 10.00 | 10.00 | PASS |
| Inventory value | **46.00** | **46.00** (dashboard) | PASS |

## Scenario COF-FIN-002 — Sale CHM-000001 (2 Latte + 1 Cappuccino, cash)

Inputs: 2×2.50 + 1×2.00 = 7.00; tax 10% = 0.70.

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal | 7.00 | 7.00 | PASS |
| Tax | 0.70 | 0.70 | PASS |
| Total | 7.70 | 7.70 | PASS |
| COGS (2×1.00 + 1×0.80) | 2.80 | 2.80 (`order_items.cost_price`) | PASS |
| Gross margin | 4.20 | 4.20 | PASS |
| Latte on hand | 18 | 18 | PASS |
| Cappuccino on hand | 19 | 19 | PASS |
| Iced Tea on hand | 20 | 20 | PASS |
| Stock movements | −2, −1 sale @ frozen cost | present | PASS |
| Status | paid | paid | PASS |

## Scenario COF-FIN-003 — Sale CHM-000002 (1 Iced Tea, cash)

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal / tax / total | 1.50 / 0.15 / 1.65 | 1.50 / 0.15 / 1.65 | PASS |
| Tea on hand | 19 | 19 | PASS |
| Reports gross (pre-tax) | 8.50 | 8.50 | PASS |
| Reports transactions | 2 | 2 | PASS |
| Items sold | 4 | 4 | PASS |
| Margin revenue / cost / margin | 8.50 / 3.30 / 5.20 | 8.50 / 3.30 / 5.20 | PASS |
| Margin % | 61.2% | 61.2% | PASS |
| Payment methods cash | 9.35 (incl. tax) | 9.35 | PASS |

## Scenario COF-FIN-004 — Full refund of CHM-000001

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Order status | refunded | refunded | PASS |
| Latte on hand restored | 20 | 20 | PASS |
| Cappuccino restored | 20 | 20 | PASS |
| Refund movement type | refund +2/+1 | present | PASS |
| Reports refunds | 7.70 | 7.70 | PASS |
| Reports paid orders | 1 | 1 | PASS |
| Reports gross (pre-tax) | 1.50 | 1.50 | PASS |
| **Net after refunds** | **-6.05** | **0.00** | **FAIL → BUG-001** |
| Orders "Gross sales" | 1.65 collected incl. tax | 1.65 | PASS as value, FAIL as label (BUG-002) |

## Scenario RES-FIN-001 — Dine-in ticket T1 (1 Lok Lak + 2 Spring Rolls + 2 Iced Tea)

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal | 9.50 | 9.50 | PASS |
| Tax 10% | 0.95 | 0.95 | PASS |
| Total | 10.45 | 10.45 | PASS |
| Order type / table | dine_in / T1 | dine_in / T1 id | PASS |
| Lok Lak on hand | 14 | 14 | PASS |
| Spring Rolls | 18 | 18 | PASS |
| Iced Tea | 28 | 28 | PASS |
| Held ticket consumed | 0 | 0 | PASS |
| Table status after settle | available | available | PASS |

## Scenario RES-FIN-002 — Takeaway Iced Tea with auto-print disabled

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal / tax / total | 1.00 / 0.10 / 1.10 | order created | PASS (UI stayed responsive) |

## Scenario MAR-FIN-001 — Weight sale, 1.5 kg bananas at 1.50

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal | 2.25 | 2.25 | PASS |
| Tax 10% (0.225) | 0.23 | 0.23 | PASS |
| Total | 2.48 | 2.48 | PASS |
| On hand (10 → 8.5) | 8.5 | 8.5 | PASS |
| Batch BAN-B (4 → 2.5) | 2.5 | 2.5 | PASS |
| Batch BAN-A (no expiry) | 6 | 6 | PASS |

## Scenario ELE-FIN-001 — Serialized sale of QA Phone X

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal / tax / total | 300 / 30 / 330 | exact | PASS |
| Unit QA-IMEI-001 | sold, linked to order item | sold, linked | PASS |
| Unit QA-IMEI-002 | in stock | in stock | PASS |
| On hand | 1 | 1 | PASS |
| Customer warranty 12 months | 2027-12-07 | 2027-12-02 (360-day year) | FAIL → BUG-012 |

## Scenario ELE-FIN-002 — Trade-in credit and buyback

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Trade-in assessed | 100.00 | 100.00, grade good, 85% | PASS |
| Amount due (330 − 100) | 230.00 | 230.00 | PASS |
| Trade-in linked to sale | order_id set | set | PASS |
| Traded unit in stock | 1 @ cost 100 | TRADE-IN-001 in_stock | PASS |
| Buyback payout | 50.00 cash | 50.00, cash | PASS |
| Buyback unit in stock | +1 | BB-001, Power Bank 8→9 | PASS |

## Scenario ELE-FIN-003 — Purchase receipt and serial COGS (FAIL)

Inputs: on hand 1 @ 200; PO for 2 @ 210, received as PO-RECV-001/002.

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| On hand after receipt | 3 | 3 | PASS |
| Purchase movement | +2 @ 210 | exact | PASS |
| Unit costs on received serials | 210 each | 210 each | PASS |
| Second sale COGS | 200 or 210 | **100** | **FAIL → BUG-013** |
| Report cost (two sales) | 400–410 | 300 | **FAIL** |
| Report margin | 200–190 | 300 | **FAIL** |
| Report margin % | 33.3–31.7% | 50.0% | **FAIL** |

## Scenario SHP-FIN-001 — Two T-shirts at 5.00

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal / tax / total | 10.00 / 1.00 / 11.00 | exact | PASS |
| Stock 12 → 10 | 10 | 10 | PASS |

## Scenario RES-FIN-003 — Ticket split / merge

| Step | Expected | Actual | Result |
|---|---|---|---|
| Create ticket LL×1 + SR×2 | total 8.25 | 7.50 + 0.75 tax | PASS |
| Split 1 SR to no table | original 6.05, new 2.20 | exact | PASS |
| Merge back | LL×1 + SR×2 | exact | PASS |

## Scenario RES-FIN-004 — Partial refund and report reconciliation

Refund 1 of 2 Spring Rolls from CHM-000001 (2.00 + 0.20 tax).

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Refund total | 2.20 | 2.20 (cash) | PASS |
| Stock restored | 18 → 19 | 19 | PASS |
| Gross sales | 10.50 | 10.50 | PASS |
| Net (paid totals) | 11.55 | 11.55 | PASS |
| Refunds | 2.20 | 2.20 | PASS |
| Net after refunds | 9.35 | 9.35 | PASS |
| Items sold | 6 | 6 | PASS |
| Tax | 1.05 | 1.05 | PASS |

## Scenario COF-FIN-005 — Concurrent oversell guard

Product with **5 units**, ten orders of 1 unit fired in parallel.

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Accepted orders | 5 | 5 × 201 | PASS |
| Rejected orders | 5 | 5 × 409 | PASS |
| On hand after | 0, never negative | 0.0 | PASS |

## Scenario COF-FIN-006 — Multi-currency tender

Order 1.50 + 10% = 1.65 USD, rate 4100 KHR/USD, tender 6765 KHR.

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Converted tender | 1.65 USD | 1.65 | PASS |
| Stored payment | cash, USD 1.65 | exact | PASS |
| Overpay 8200 KHR | paid, change in KHR | paid | PASS |

Tax-inclusive run: subtotal 1.50, tax 0.14, total 1.50.

## Scenario SHP-FIN-002 — Variant pricing and stock

Small 10.00 (stock 3), Medium 12.00 (stock 2). Sell 2 Medium.

| Figure | Expected | App/DB | Result |
|---|---|---|---|
| Subtotal | 24.00 | 24.00 | PASS |
| Tax 10% | 2.40 | 2.40 | PASS |
| Total | 26.40 | 26.40 | PASS |
| COGS (2 × 4.50) | 9.00 | 9.00 in order line cost | PASS |
| Medium on hand | 0 | 0 | PASS |
| Small on hand | 3 | 3 | PASS |
| Oversell Medium | rejected | 409 insufficient stock | PASS |

## Open reconciliation gaps

- Discounts, tips, split/mixed tenders, multi-currency, partial refunds.
- Purchasing → receiving → sale → valuation chain (weighted average vs FIFO/FEFO).
- Purchase returns, supplier balances, trade-in credit, loyalty redemption.
- Tax-inclusive vs tax-exclusive store and per-product rates.
