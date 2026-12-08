# Hardware & External-Service Acceptance Plan

Everything in `docs/qa/` up to this point was exercised against the local API and
browser. The checks below need hardware, a phone or a live payment provider and
are the only remaining release gates.

## 1. Receipt printing / QZ Tray

Preconditions: a receipt printer installed on the station; QZ Tray available;
store print method set to QZ.

1. Settings → Receipts: set the receipt printer for `receipt`, save.
2. Open a paid order → Print receipt. Expect one page, correct logo, store
   address, order number, item lines, tax and total.
3. With `print_cash_drawer` on, confirm the drawer opens on a cash sale.
4. Repeat for a refund receipt and a Z-report (shift close).
5. Fallback: switch `print_method` to browser; confirm a normal print dialog and
   that no sale is blocked (auto-print should be off for counter stations unless
   the browser runs `--kiosk-printing`).
6. Failure path: stop QZ Tray; a sale must still complete and fall back to the
   browser dialog with a visible notice.

## 2. Table QR / public ordering

Preconditions: a phone on the same network; restaurant store with a table.

1. Settings → Tables: print T1's QR; confirm the table name and store name on
   the landing page.
2. Add two dishes, submit; confirm a held ticket labelled T1 with source `qr`
   appears on Floor and Kitchen.
3. Confirm the public status page shows the same total, unpaid.
4. Settle from the register via Held orders → resume → Charge; confirm the table
   returns to Available.
5. Rotate the QR; the old token must stop resolving and a new scan must work.

## 3. Paid online checkout (ABA PayWay / ChmabaPay)

Preconditions: a sandbox ABA PayWay link for USD, `require_online_payment` on.

1. Settings → Bank & KHQR: save the sandbox link; Test connection must pass.
2. Place a storefront order; expect a QR/payment state, not a held ticket yet.
3. Pay in the sandbox; the webhook/reconcile must mark the order paid and land
   the ticket on the board.
4. Abandon a QR; it must expire per the configured window and release stock.
5. Refund the paid order; confirm the refund is recorded against the provider.

## 4. Android POS (`apps/android`)

1. Install the CI-built debug APK on a device; sign in as the QA tenant.
2. Ring a cash sale, a discount, a refund; confirm totals match the web.
3. Sell a serial unit; confirm the serial is selected and marked sold.
4. Turn airplane mode on: a cash sale must queue; restore network and confirm it
   syncs once (same `client_order_id`).
5. Open a shift, sell, close with a count; verify the Z summary.
6. Print to the device's configured printer; verify the receipt.

## 5. iOS POS (`apps/ios`)

Same journeys as Android, deployed with xtool from WSL per `apps/ios/README.md`.
The CI job only checks icon parsing and a back path, so the sale, serial,
offline, shift and print journeys must be walked by hand.

## 6. Scale pagination (implemented — verify)

`GET /products` and `GET /inventory` accept `limit` (≤5000) and `offset`.
Workspace loads the first 1,000, the Products/Inventory pages page on demand, and
POS resolves an unloaded product through search.

1. At 50k products, confirm the initial network request is `limit=1000`, not a
   whole-table read.
2. Products → Load more must append the next 1,000 without duplicates.
3. POS search for a SKU beyond the loaded page must add it to the cart with the
   right price/stock.
4. Resume a held order whose product is outside the loaded page; it must restore.
5. Acceptance: first page under 1 s, search under 100 ms.

## Acceptance gate

A category is signed off only when sections 1–5 relevant to it pass and the
pagination adoption is in place for large catalogues. Any failure gets a bug
report with reproduction steps before release.
