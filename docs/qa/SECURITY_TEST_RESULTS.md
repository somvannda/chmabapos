# Security & Tenant Isolation Results

Environment: local dev, API `:8001`, two isolated tenants with separate owners.

## Scope executed

| ID | Test | Expected | Actual | Result |
|---|---|---|---|---|
| SEC-001 | Coffee token requests electronics store report (`store_id` swapped) | 403/404 | 200, but body is **coffee's own** report | PASS (no leak) / observation |
| SEC-002 | Coffee token requests electronics orders (`store_id` swapped) | 403/404 | 200, returns coffee's own orders | PASS (no leak) / observation |
| SEC-003 | Coffee token requests electronics products | 403/404 | 200, returns coffee's catalogue | PASS (no leak) / observation |
| SEC-004 | Invalid bearer token | 401 | 401 | PASS |
| SEC-005 | Unauthenticated public register limit | 5/hour per client | 429 with `Retry-After: 60` on the 6th | PASS |

Cross-check: every swapped-store call returned data identical to the caller's own
store (`coffee/own` == `coffee/foreign`; `elec/own` == `elec/foreign`), so no
cross-tenant records were exposed.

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
