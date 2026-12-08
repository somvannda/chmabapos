# Security & Tenant Isolation Results

Environment: local dev, API `:8001`, two isolated tenants with separate owners.

## Scope executed

Role matrix source: `apps/web/src/lib/roleViews.js`. A built-in `cashier` is
denied the Reports, Team, Billing, Products, Inventory, Purchasing and
Suppliers views in the UI.

| ID | Test | Expected | Actual | Result |
|---|---|---|---|---|
| SEC-001 | Coffee token requests electronics store report (`store_id` swapped) | 403/404 | 200, but body is **coffee's own** report | PASS (no leak) / observation |
| SEC-002 | Coffee token requests electronics orders (`store_id` swapped) | 403/404 | 200, returns coffee's own orders | PASS (no leak) / observation |
| SEC-003 | Coffee token requests electronics products | 403/404 | 200, returns coffee's catalogue | PASS (no leak) / observation |
| SEC-004 | Invalid bearer token | 401 | 401 | PASS |
| SEC-005 | Unauthenticated public register limit | 5/hour per client | 429 with `Retry-After: 60` on the 6th | PASS |
| SEC-006 | Cashier → Team API | 403 | 403 | PASS |
| SEC-007 | Cashier → Billing API | 403 | 403 | PASS |
| SEC-008 | Cashier → consolidated report | 403 | 403 | PASS |
| SEC-009 | Cashier → Suppliers API | 403 | 403 | PASS |
| SEC-010 | Cashier → refund | 403 | 403 "Your role cannot perform this action" | PASS |
| SEC-011 | Cashier → reports summary | 200 (cashier dashboard uses it) | 200 | PASS (by design) |
| SEC-012 | Cashier → margin report | 403 (UI hides Reports) | 403 | PASS (fixed) |
| SEC-013 | Cashier → inventory | 200 (POS needs stock) | 200 | PASS (accepted) |
| SEC-014 | Invitation email + accept | token, membership | email delivered, accept 200 | PASS |
| SEC-015 | Manager → Team API | 403 | 403 | PASS |
| SEC-016 | Manager → Billing API | 403 | 403 | PASS |
| SEC-017 | Manager → reports summary | 200 | 200 | PASS |
| SEC-018 | Manager → consolidated report | 403 (Pro only) | 403 | PASS |
| SEC-019 | Manager → products | 200 | 200 | PASS |
| SEC-020 | Manager → approval policy | 200 | 200 | PASS |
| SEC-021 | IDOR: coffee token reads an electronics order by id | 404/403 | 404 with own store ctx and with foreign store_id | PASS |
| SEC-022 | Same order with its owner token | 200 | 200 | PASS |
| SEC-023 | Manager → change store settings | 403 | 403 | PASS |
| SEC-024 | Manager → change company profile | 403 | 403 | PASS |
| SEC-025 | Manager → create store | 403 | 403 | PASS |
| SEC-026 | Manager → invite staff | 403 | 403 | PASS |
| SEC-027 | Normal user token → `/admin/overview` | 403 | 403 "Platform admin access required" | PASS |
| SEC-028 | Inventory manager → create a sale | 403 | 403 | PASS (fixed) |
| SEC-029 | Inventory manager → inventory/purchasing/reports | allowed | 200 | PASS |
| SEC-030 | Inventory manager → refund | 403 | 403 | PASS (fixed) |
| SEC-031 | Inventory manager → cancel/void | 403 | 403 | PASS (fixed) |
| SEC-032 | Inventory manager → open/close shift | 403 | 403 | PASS (fixed) |
| SEC-033 | Inventory manager → held orders/tickets | 403 | 403 | PASS (fixed) |
| SEC-034 | Cashier → shift and held orders | allowed | 200 | PASS |
| SEC-035 | Inventory manager → customers | 403 | 403 | PASS (fixed) |
| SEC-036 | Inventory manager → deliveries | 403 | 403 | PASS (fixed) |
| SEC-037 | Inventory manager → approve a refund request | 403 | 403 (not an approver) | PASS |
| SEC-038 | Reports-only custom role → reports | allowed | 200 | PASS |
| SEC-039 | Reports-only custom role → catalog/inventory/orders/customers | 403 | 403 | PASS (fixed) |
| SEC-040 | Reports-only custom role in the UI | only Overview/Reports; report loads | sidebar Overview/Reports, gross 301.00 | PASS |

Cross-check: every swapped-store call returned data identical to the caller's own
store (`coffee/own` == `coffee/foreign`; `elec/own` == `elec/foreign`), so no
cross-tenant records were exposed.

## Finding SEC-002 — cashier could read financial reports through the API

- **Severity:** Medium (role-based data exposure)
- **Status:** **Fixed** on `fix/qa-report-guards`
- **Steps:** owner invites `cashier`; cashier logs in; call `GET
  /reports/summary` and `GET /reports/margin`.
- **Before:** both returned 200 with revenue, cost and margin.
- **Fix:** margin, condition, custom-report and GDT export reads now depend on
  `report_roles` (`owner`/`manager`/`inventory_manager`, or a custom role with
  `reports.view`). The summary endpoint stays readable because the cashier
  dashboard shows those same sales totals; the Reports page remains hidden.
- **Verification:** `test_report_rbac.py` — cashier gets 403 for margin and
  condition, 200 for summary; owner gets 200. Inventory stays readable because
  the POS needs stock to sell.

## Finding SEC-003 — inventory manager could create a sale

- **Severity:** Medium (role boundary)
- **Status:** **Fixed**
- **Actual before fix:** `POST /orders` returned 201 for an inventory manager, even
  though the UI does not offer that role the Point of sale view.
- **Fix:** order creation now depends on `sales_roles` — owner/manager/cashier, or
  a custom role with `sales.create`. Inventory staff keep stock, purchasing and
  report access.
- **Verification:** `test_sales_role_guard.py` — inventory manager gets 403, owner
  gets 201.

## Finding SEC-004 — inventory manager could refund, void, run shifts and hold tickets

- **Severity:** Medium (role boundary, money actions)
- **Status:** **Fixed**
- **Actual before fix:** the same role that manages stock could create a refund,
  cancel a paid order, open a shift, create held tickets, and create/edit
  customers or read deliveries through the API, none of which the UI offers it.
- **Fix:** refunds and paid-order cancels require owner/manager (or the matching
  custom permission); shifts, held tickets, customers and deliveries require
  cashier-capable roles. Inventory, purchasing and report access are unchanged.
  Approval decisions already refuse a role that is not in the rule's approvers.
- **Verification:** `test_sales_role_guard.py` covers sale, refund, cancel, shift
  and held-order 403s plus the owner path.

## Finding SEC-005 — custom roles could read ungated operational lists

- **Severity:** Low (over-read; no money action)
- **Status:** **Fixed**
- **Actual before fix:** a custom role with only `reports.view` could read
  `/products`, `/inventory` and `/orders`, although the UI shows it only the
  Reports page. The workspace loader also called team/billing for every role, so
  a custom role could fail to load when those returned 403.
- **Fix:** product, inventory and order list reads require `catalog.view`,
  `inventory.view` and `orders.view`; the workspace loader tolerates a 403 by
  falling back to empty data for that surface.
- **Verification:** `test_custom_role_reads.py` — reports 200; products,
  inventory, orders and customers 403.

## Finding SEC-001 — withdrawn
The original probe passed `?store_id=` as a query parameter. The API selects the
store from the **`X-Store-ID` header**, so that parameter was simply ignored and
the caller's own store was returned. Re-tested with the header: a foreign store
returns **404 "Store not found or not accessible"**, and the caller's own store
returns 200. Not a defect; no change needed.

## Permission matrix gate — findings PM-001…PM-004

Building `tests/test_permission_matrix.py` (a pinned guard for every route under a
business prefix) surfaced four routes with no role decision:

| ID | Route | Was | Now |
|---|---|---|---|
| PM-001 | `GET /products/{id}/supplier-prices` | any member, including cashier | `purchasing.view` |
| PM-002 | `POST/PATCH/DELETE /dining/reservations` | any member | `dining.operate` (owner/manager/cashier) |
| PM-003 | `POST /customers/{id}/redeem` (deprecated) | any member | `loyalty.redeem` |
| PM-004 | `POST /orders/{id}/email-receipt`, `PATCH /orders/{id}/pickup` | any member, including inventory manager | `sales.create` |

`GET /reports/consolidated` already checked owner/manager inline; it now uses the
shared `manager_roles` guard so the matrix sees it.

The matrix is the durable control: a new route under a business prefix fails CI
until its guard is added to `EXPECTED`, and any mutating route without a guard
fails regardless.

## Not executed

- Session expiry, refresh rotation, revoked tokens.
- IDOR on order/payment/customer IDs without `store_id`.
- Rate limits on authenticated endpoints.
- File upload validation, XSS/CSRF, injection probes.
- Cross-company workspace switching abuse.
