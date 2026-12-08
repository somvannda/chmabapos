# Regression Test Results

Final independent run on merged `main` (`d0e28fc7` plus the pagination UI PR),
Wednesday 2026-12-08.

## Backend — clean database

Created `chmaba_qa_fulltest`, ran `alembic upgrade head` (single head) and
`scripts/seed.py`, then the whole suite with `ENVIRONMENT=test`:

```
857 passed in 787.51s (13:07)
```

Zero failures, zero skips reported. The earlier local run failed one telemetry
test only because the shared dev database contained leftover journey events from
manual QA; the clean database isolates it exactly as CI does. The temporary
database was dropped afterwards.

Includes every regression added by this programme:

- `test_report_refund_net` — full refund net
- `test_serial_sale_cost_fallback` — serial COGS fallback
- `test_shift_open_totals` — live shift read
- `test_report_split_tender`, `test_refund_breakdown` — tender/refund composition
- `test_restaurant_setup_floor` — seeded area/table
- `test_timeutil` — calendar-month warranty
- `test_customer_duplicate`, `test_order_loyalty_response`
- `test_report_rbac`, `test_sales_role_guard`, `test_custom_role_reads`
- `test_pagination` — catalogue/inventory paging

## Web

- `npm test`: **381 passed, 0 failed**
- `npm run build`: success (chunk-size warning only)
- Pagination adoption verified in the browser at 50k: initial `limit=1000`,
  Products 1,000 → 2,000, search `QA-BULK-49999` added, held order resumed.

## CI

Every merged PR (#1128–#1143) ran the full ten-job pipeline; the latest runs were
green:

- API, API client drift, Web, Storefront, Admin, E2E (37 Playwright tests),
  Android, iOS, Ops config, Front image build.

## Not covered by this run

Hardware/live-service acceptance (printer/QZ, phone QR, live ABA PayWay,
Android/iOS devices) remains in `HARDWARE_ACCEPTANCE_PLAN.md`.
