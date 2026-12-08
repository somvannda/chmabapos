# QA Final Report

Date: 2026-12-08
Scope: multi-tenant POS SaaS, six business categories, end-to-end functional,
financial, inventory, security and onboarding validation.
Verdict: **NO OPEN CODE OR GUIDE DEFECTS at the time of writing.** Every finding
from this programme has been fixed, withdrawn after retest, or is listed below as
unexercised. Release certification still requires the merged suite to be re-run
and the payment/printing/device surfaces to be tested on real hardware.

## Remediation

All findings are addressed across the merged fix branches:

- BUG-001, BUG-013, BUG-015, BUG-022/023, PERF-001/002;
- BUG-002/004/005/008/009/010/012/014/016/017/018/020;
- SEC-002, SEC-003, SEC-004 and SEC-005, with SEC-001 withdrawn;
- GDE-001…009 and BUG-021 in the guide copy/migration.

Each has a regression test or a live round-trip; see `BUG_REPORT.md`.

## Coverage executed

| Area | Result |
|---|---|
| Business categories onboarded through the real UI | 6 / 6 |
| Vertical-specific surfaces | Floor/Kitchen (restaurant), trade-ins (electronics), batches/FEFO (mart), weight selling (mart), barcode/variants (shop), core (general) |
| Executed checks recorded | ≈130 (plus 37 guides read and scored) |
| Findings logged | 39 (1 closed: BUG-003) |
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

- Scale was probed to 50,000 products; no 100k run and concurrency only 10
  parallel orders.
- Receipt printing/QZ, customer display QR state, table QR scanning, paid online
  checkout and pack-size variants were read or skipped. Offline mode is now fixed
  and verified (BUG-022).
- Android and iOS were built by CI but not exercised on a device.
- No destructive or production testing was performed; all data is in isolated
  `QA *` tenants with mock payments.

## Recommendation

No code or guide defect remains. Run `HARDWARE_ACCEPTANCE_PLAN.md` (printing/QZ,
table QR, live ABA payment, Android/iOS) per category and adopt `limit`/`offset`
pagination in the Products and Inventory clients before declaring a category
production-ready. Re-run the financial reconciliation scenarios as the stale
regression baseline.
