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
| SEC-011 | Cashier → reports summary | 403 (UI hides Reports) | **200** | **FAIL → SEC-002** |
| SEC-012 | Cashier → margin report | 403 (UI hides Reports) | **200** | **FAIL → SEC-002** |
| SEC-013 | Cashier → inventory | 403 (UI hides Inventory) | 200 | FAIL (low) → SEC-002 |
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

Cross-check: every swapped-store call returned data identical to the caller's own
store (`coffee/own` == `coffee/foreign`; `elec/own` == `elec/foreign`), so no
cross-tenant records were exposed.

## Finding SEC-002 — cashier can read financial reports through the API

- **Severity:** Medium (role-based data exposure)
- **Status:** Confirmed
- **Steps:** owner invites `cashier`; cashier logs in; call `GET
  /reports/summary` and `GET /reports/margin`.
- **Expected:** 403, matching the UI matrix (`reports: owner, manager,
  inventory_manager`) and the guard already applied to `/team`, `/billing`,
  `/reports/consolidated`, `/suppliers` and refunds.
- **Actual:** both return **200** with real revenue, cost and margin for the
  store. Inventory also returns 200 even though the Inventory view is hidden.
- **Impact:** a cashier can read company profitability and stock levels directly
  from the API, bypassing the UI restriction.
- **Recommendation:** enforce the view/permission matrix server-side, keyed on
  the same permission names (`reports.view`, `inventory.view`), not only in the
  client. Add role tests for every guarded read endpoint.


## Finding SEC-001 — foreign `store_id` is silently ignored, not rejected

- **Severity:** Low (defence-in-depth / correctness, no data exposure)
- **Status:** Confirmed
- **Actual:** passing another tenant's `store_id` returns **200** with the
  caller's own store data instead of 403/404.
- **Why it matters:** authorization is implicit. A client bug or a future
  refactor can show the wrong store without any error, and the response looks
  like a successful read of the requested store.
- **Recommendation:** resolve `store_id` against the caller's membership and
  return 403 (or 404) when it is not one of their stores. Keep the current
  scoping as the second line of defence.

## Not executed

- Role-based access control per endpoint (owner/manager/cashier).
- Session expiry, refresh rotation, revoked tokens.
- IDOR on order/payment/customer IDs without `store_id`.
- Rate limits on authenticated endpoints.
- File upload validation, XSS/CSRF, injection probes.
- Cross-company workspace switching abuse.
