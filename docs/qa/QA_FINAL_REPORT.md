# QA Final Report

Date: 2026-12-07
Scope: multi-tenant POS SaaS, six business categories, end-to-end functional,
financial, inventory, security and onboarding validation.
Verdict: **NOT PRODUCTION-READY** for any category under the programme's own
release gates, because two High financial defects and several onboarding/guide
defects remain open.

## Remediation branch

`fix/qa-release-blockers` fixes BUG-001, BUG-013, BUG-015, BUG-022, BUG-023,
PERF-001 and PERF-002, each with a regression test or a live round-trip:

- refund net no longer double-subtracts a full refund;
- serialized lines cost from their own units (fallback product cost, not a
  pooled layer);
- open-shift reads compute live totals;
- an unreachable API queues a cash sale and syncs it on reconnect;
- `/inventory` at 50k drops from 24.7 s to 1.64 s, and `/products` returns 200
  instead of 500;
- cashiers now get 403 from margin/condition/custom report reads
  (`test_report_rbac.py`);
- the Orders summary is relabelled "Collected (incl. tax)" and the inventory card
  says "On hand × product cost";
- mixed tenders now keep their breakdown and reports split cash/KHQR/credit;
- a new restaurant starts with Main floor / T1, the kitchen says "No course",
  warranty uses calendar months, and duplicate phone+email customers are refused;
- a split refund records its tender breakdown, so the cash drawer and shift report
  only count the cash part.

After those fixes the remaining blockers are **BUG-021 (discount approval is
review-only; the coffee guide must say so)** and the onboarding/guide content
(GDE-001/004/007/008/009), plus the unverified printing/QR/online-payment
surfaces. The verdict stays "not ready" until the guide copy is corrected and
the reconciliation suite is re-run.

## Coverage executed

| Area | Result |
|---|---|
| Business categories onboarded through the real UI | 6 / 6 |
| Vertical-specific surfaces | Floor/Kitchen (restaurant), trade-ins (electronics), batches/FEFO (mart), weight selling (mart), barcode/variants (shop), core (general) |
| Executed checks recorded | ≈130 (plus 37 guides read and scored) |
| Findings logged | 36 (1 closed: BUG-003) |
| Setup guides audited | 37 / 37 (average accuracy 4.0/5) |
| Data-volume probe | up to 10,000 products |

## Per-category readiness

| Category | Core selling | Signature features | Financials | Verdict |
|---|---|---|---|---|
| Coffee | PASS | holds, refunds, modifiers surface | BUG-001 refund net; BUG-015 live shift; BUG-021 discount approval | **Not ready** |
| Restaurant | PASS | floor, tables, kitchen, split/merge/fire/serve, delivery, QR | reconciled dine-in/delivery/refund; guide defects GDE-001/007/008 | **Not ready** |
| Mart | PASS | kg selling, batches, FEFO, expiry alert, barcode search | pass in tested paths; GDE-003 | **Not ready (docs)** |
| Electronics | PASS | serials, warranty, trade-in, buyback, claims, grading | **BUG-013 COGS**; BUG-011; GDE-002 | **Not ready** |
| Shop | PASS | barcode, variants pack, core | shares BUG-001/002 | **Not ready (shared)** |
| General | PASS | core only | shares BUG-001/002 | **Not ready (shared)** |

## Release gates

| Gate | Requirement | Status |
|---|---|---|
| Critical defects | 0 unresolved | PASS (none classified critical) |
| Financial reconciliation | 100% executed scenarios | **FAIL** — BUG-001, BUG-013, BUG-014 |
| Inventory reconciliation | 100% executed scenarios | **FAIL** — COGS layer error (BUG-013) |
| Core workflow tests | 100% passed | PASS for executed paths |
| Security | no unresolved critical/high | PASS (SEC-001/002 are low/medium) |
| Setup guides | completed unaided | **FAIL** — GDE-001, GDE-004, GDE-007, GDE-009 |
| Regression | required suite green | PASS (all PR CI green) |

## The defects that block release

1. **BUG-001 (High)** — net-after-refunds is floored at $0.00 and a full refund is
   double-counted. A refund-heavy day reports no loss.
2. **BUG-013 (High)** — a serialized sale can freeze COGS from an unrelated
   trade-in unit (100 instead of 200), overstating margin from 33% to 50%.
3. **BUG-015 (Medium)** — the live open-shift view reports zero sales and a zero
   expected drawer until the shift is closed.
4. **BUG-021 (Medium)** — "approval" for discounts does not hold the sale; cashiers
   can discount freely after the policy is switched on.
5. **BUG-010 / GDE-001** — restaurant onboarding never routes the owner to tables;
   the workspace guide names a nav item that does not exist.
6. **PERF-001 / PERF-002** — `/inventory` takes ~5 s at 10k and 24.7 s at 50k;
   `/products` **fails with 500 at 50k** (32,767 SQL parameter limit). A 50k
   catalogue cannot be opened.
7. **BUG-022 (Medium)** — a cash sale is not queued when the API is unreachable;
   the register shows a raw "Failed to fetch"/502 and cannot complete the sale.

## What is proven working

- Six-tenant isolation: swapped `store_id` never exposes another tenant; foreign
  order ids return 404.
- Money: subtotal/tax/total, tax-inclusive pricing, discounts, tips, KHR tender at
  4100, COGS on normal sales, partial and full refunds (except the net floor),
  loyalty earn/redeem, trade-in credit, deposit → pending pickup → collect.
- Stock: decrement on sale, refund restore, FEFO batches, transfers, PO receipt,
  partial receiving, concurrent oversell guard (5/5), serial in/out of stock.
- Workflows: dine-in ticket → kitchen → split/merge/fire/serve → settle; delivery
  dispatch incl. failure; QR-at-table; storefront online ticket; approvals for
  refunds, stock write-offs and paid-order cancellation; service tickets.
- Plans: Free 300-transaction cap exact, upgrade lifts it, scheduled downgrade,
  store limits, custom role CRUD.
- Reports: sales, margin, category/product, refunds, trade-in, warranty cost,
  condition, consolidated across stores.
- Admin: platform pages load and normal tokens are refused 403.

## Not executed / limitations

- No real load test beyond 10k products; no concurrency beyond 10 parallel orders.
- Receipt printing/QZ, customer display, table QR scanning, paid online checkout
  and pack-size variants were read or skipped, not verified. Offline mode was
  tested and failed (BUG-022).
- Android and iOS were built by CI but not exercised on a device.
- No destructive or production testing was performed; all data is in isolated
  `QA *` tenants with mock payments.

## Recommendation

Do not certify any category yet. Fix BUG-001 and BUG-013 first (both corrupt
reported profit), then BUG-015 and BUG-021, then the restaurant/coffee guide
defects and PERF-001. Re-run the financial reconciliation scenarios after each fix;
they are the programme's regression baseline.
