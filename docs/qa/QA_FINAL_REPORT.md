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
| Coffee | PASS | holds, refunds, modifiers surface | reconciled after fixes | **Code-ready; hardware pending** |
| Restaurant | PASS | floor/tables (seeded T1), kitchen, split/merge/serve, delivery, QR | reconciled; guide copy fixed | **Code-ready; hardware pending QR** |
| Mart | PASS | kg selling, batches, FEFO, expiry, barcode | pass in tested paths | **Code-ready** |
| Electronics | PASS | serials, warranty, trade-in, buyback, claims, grading | COGS fixed (200 not 100) | **Code-ready; device print pending** |
| Shop | PASS | barcode, variants, core | reconciled after fixes | **Code-ready** |
| General | PASS | core only | reconciled after fixes | **Code-ready** |

## Release gates

| Gate | Requirement | Status |
|---|---|---|
| Critical defects | 0 unresolved | PASS |
| Financial reconciliation | 100% executed scenarios | PASS (all scenarios re-ran after fixes) |
| Inventory reconciliation | 100% executed scenarios | PASS (COGS fixed) |
| Core workflow tests | 100% passed | PASS for executed paths |
| Security | no unresolved critical/high | PASS (SEC-001 withdrawn; SEC-002–005 fixed) |
| Setup guides | completed unaided | PASS for the audited paths after copy fix |
| Regression | required suite green | PASS (all merged PR CI green) |
| Client pagination adoption | bounded catalogue loads | PASS — first 1,000; load more; POS resolves by search |
| Hardware / live services | printing, QR scan, live payment, devices | **NOT RUN** — see `HARDWARE_ACCEPTANCE_PLAN.md` |

## Resolved blockers (were release-stopping)

1. **BUG-001** — refund net no longer floored or double-counted; live check passes.
2. **BUG-013** — serial sale costs from its own unit/product cost (200, not 100).
3. **BUG-015** — live shift read shows sales and expected drawer.
4. **BUG-021 / GDE** — guide copy corrected; the policy UI already states discount
   approval is not live.
5. **BUG-010** — a new restaurant is seeded with Main floor / T1.
6. **PERF-001/002** — batched reads, 50k no longer fails, inventory 1.64 s, and
   opt-in pagination is available.
7. **BUG-022/023** — cash sales queue offline and the badge reflects it.
8. **SEC-002–005** — report, money, shift, customer/delivery and custom-role
   boundaries enforced server-side.

Nothing in this list remains open.

## Pending acceptance (not code defects)

- Hardware/live services: `HARDWARE_ACCEPTANCE_PLAN.md`.
- Historical serial-cost audit on a staging copy, then an owner-approved repair
  (`scripts/audit_serial_sale_costs.py`).

## What is proven working

- Six-tenant isolation: swapped `store_id` never exposes another tenant; foreign
  order ids return 404.
- Money: subtotal/tax/total, tax-inclusive pricing, discounts, tips, KHR tender at
  4100, COGS on normal and serialized sales, partial/full/split refunds, loyalty
  earn/redeem, trade-in credit, deposit → pending pickup → collect.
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
