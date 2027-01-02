# Buyback (sell-back) & buyback receipts

Status: Design — not implemented.
Owners: Engineering
Scope: the buyback flow where a customer sells a device **back to the shop** that
previously sold it, the serial-number handling that enables it, and a printable,
customizable buyback receipt.

Related: `docs/trade-in-plan.md` (trade-in intake), `docs/serial-condition-report.md`
(per-unit grading), `docs/printing.md` (receipt printing), `apps/web/src/features/receipts.jsx`
(receipt template engine), `chmabapos_api/app/models.py` (`ProductSerial`, `TradeIn`).

## 1. Goal

An electronics shop sells a serialized device to a customer. Later the same
customer (or any customer) brings that **same physical device** back and sells it
to the shop. The shop must be able to:

1. take the device back into stock for resale at an assessed value,
2. **reuse its serial number** — because the serial is the permanent identity of
   that physical unit, not a one-time receipt id,
3. print a **buyback receipt** for the customer (proof of purchase from them),
4. customize that receipt independently of the normal sales receipt.

## 2. The serial-number rule (industry standard)

A manufacturer serial number / IMEI identifies one physical device for its
entire life. The established systems (Kladana, iVendNext, Arkainventory, Fixably,
RepairDesk) all treat it the same way:

> **The serial identity never changes. Only its lifecycle status changes.**

A device that was sold and then bought back is the *same* unit, so it re-enters
stock under the *same* serial record — with a new ownership cycle (new cost, new
condition, new source), not a fresh duplicate row.

Practical consequences:

- `uq_serial_company_number` (`company_id`, `serial_number`) **stays**. One
  physical unit = one row. Dropping it would break traceability, warranty and
  police/audit lookups.
- A duplicate serial on a **supplier PO receiving** is a real error (double
  shipment or counterfeit) → keep blocking / quarantine.
- A duplicate serial on a **trade-in / buyback** is **expected** → re-stock the
  existing serial instead of rejecting it.
- The previous sale history (`order_item_id`, `sold_at`, warranty dates) is
  preserved for audit; the unit starts a new resale cycle.

## 3. Current state

- `ProductSerial` carries identity, status, cost, condition, warranty and a link
  to the sale (`order_item_id`). The model already has every field a buyback
  cycle needs.
- `POST /trade-ins` (`create_trade_in`) **rejects an existing serial** with
  `Serial already exists` and creates a *new* `ProductSerial`. This is the bug
  for the sell-back scenario.
- The duplicate check is also enforced in `POST /products/{id}/serials`, the
  product create-with-serials endpoints, serial rename, and PO receiving
  (`POST /purchase-orders/{id}/receive`). Only the trade-in/buyback path should
  become idempotent.
- `TradeIn` already supports `kind="buyback"` (paid out) vs `kind="trade_in"`
  (credit against a sale), and stores `serial_number`, `assessed_value`,
  `condition_grade`, `battery_health`, `condition_report`, `customer_id`,
  `serial_id`.
- Receipts today are built for **sales orders** only. There is no buyback
  receipt. The receipt engine (`apps/web/src/features/receipts.jsx`) is fully
  template-driven and reusable; a buyback document just needs a new document
  kind and a renderer.

## 4. Data model

No new tables. Two behavioural changes:

### 4.1 `ProductSerial` lifecycle on buyback

When a buyback/trade-in matches an existing serial:

| Field | Change |
|---|---|
| `status` | `sold` → `inspection` (or directly `in_stock` if the shop trusts the grade) |
| `cost_price` | set to `assessed_value` (new cost basis for resale margin) |
| `condition_grade`, `battery_health`, `battery_cycle_count`, `condition_report` | overwritten with the new assessment |
| `graded_at`, `graded_by` | updated |
| `supplier_id` | nullable; set only for supplier intake, not customer buybacks |
| `store_id` | the accepting store |
| `order_item_id` | **cleared** (the unit is no longer attached to the old sale line) |
| `sold_at` | cleared |
| `supplier_warranty_until`, `customer_warranty_until` | recomputed from the new cycle's warranty months |

Prior sale history is retained through `StockMovement` and `TradeIn` records, so
clearing `order_item_id` does not lose the audit trail.

### 4.2 `TradeIn`

- `serial_id` already links to the `ProductSerial`. On a matching buyback it
  points at the **existing** serial (not a newly created one).
- Add `source_sale_order_id` (nullable FK to `orders`) when the buyback is for a
  device the shop previously sold — optional, captured when staff pick the
  original sale. Useful for warranty/provenance but not required.

## 5. API

### 5.1 `POST /trade-ins` becomes serial-idempotent

Current: reject if `serial_number` exists.

New behaviour:

```
existing = ProductSerial where company_id and serial_number
if existing:
    if existing.status in ("in_stock", "inspection", "refurbishing"):
        # unit is already in our stock — buying it back from a customer is
        # physically impossible unless it was lost/stolen; surface to staff
        raise 409 "Serial is already in stock: <n>. Void or sell it first."
    # sold / returned / written-off unit coming back — re-stock it
    update existing per §4.1
    trade_in.serial_id = existing.id
else:
    create ProductSerial as today
    trade_in.serial_id = new.id
```

- Same product/variant is recommended but **not enforced** (a device could be
  re-catalogued under a "used" product). If it differs, `product_id` on the
  serial changes to the buyback product.
- The `TradeIn` row is always created (it's the intake record), even when the
  serial already existed.

### 5.2 Other endpoints — no change

- `POST /products/{id}/serials`, product create-with-serials, serial rename, and
  PO receiving keep rejecting duplicates. A duplicate on supplier intake is a
  real problem.
- Optional future: PO receiving could route a duplicate to a **Quarantine**
  status with a reason instead of a hard 409, but that is out of scope here.

### 5.3 Buyback receipt payload

`GET /trade-ins/{id}/receipt` returns a `TradeIn`-shaped object enriched for
printing (customer name/phone, product name, variant, condition, serial, IMEI,
assessed value, payout method, cashier, dates). The renderer lives in the web
app (see §7); the endpoint just provides the data, mirroring how order receipts
are rendered client-side from the order object.

## 6. Stock & money

- Accepting a buyback creates a `StockMovement` with
  `movement_type="restock"`, `reason="trade_in"` or `reason="buyback"`,
  `unit_cost=assessed_value`. This matches the existing trade-in intake.
- For `kind="buyback"` the shop pays the customer. Today the plan recommends a
  stand-alone record first; the receipt is the customer-facing proof of that
  payout. A cash-out tender/expense entry can be added later without changing
  this design.
- Resale margin is computed from `cost_price = assessed_value`, so a unit bought
  back at $400 and resold at $550 reports $150 gross profit.

## 7. Buyback receipt & customization

### 7.1 Why a separate receipt

A sales receipt proves the customer bought something from the shop. A buyback
receipt proves the **shop bought something from the customer**. The two have
different legal meaning and different required fields:

| Sales receipt | Buyback receipt |
|---|---|
| "Receipt" / "Invoice" heading | "Buyback receipt" / "Purchase receipt" |
| Items with price × qty, subtotal, tax, total | One device line: product, variant, condition, serial, IMEI |
| Tenders received (cash/card/KHQR) | Payout method (cash/store credit/transfer) and amount |
| Amount due from customer | Amount paid to customer |
| "Thank you" | Signed ownership declaration line |

### 7.2 Reuse the existing receipt template engine

The web app already has a full template system
(`apps/web/src/features/receipts.jsx`):

- Named templates, the active/default template choice, and the receipt design
  settings (paper size, Classic/Professional template, language, logo, note,
  labels, item details, tax label/toggles and buyback design) are shared across
  the workspace in `company.settings` (`receipt_templates`,
  `buyback_receipt_templates`, their active/default template names, and
  `receipt_preferences` / `buyback_receipt_preferences`). Store name, address,
  phone and email still print from the active store.
- Sections from `RECEIPT_SECTIONS`: `logo`, `business_name`, `store_name`,
  `order_number`, `receipt_date`, `cashier`, `address`, `phone`, `email`,
  `tax_id`, `customer_name`, `customer_phone`, `items`, `note`, plus blank
  lines.
- Per-section customization: `enabled`, `align`, `span`, `fontSize`, `font`,
  `bold`, `italic`, `underline`.
- Sizes: `thermal` (80mm), `a5`, `a4`. Templates `classic` (thermal) and
  `professional` (A5/A4).
- Printing transport: `window.print()` (default), `--kiosk-printing` for silent,
  or QZ Tray for native per-printer targeting (`docs/native-printing.md`).

The buyback receipt reuses this engine with **two additions**:

1. **A new document kind** `PRINT_DOCUMENT.BUYBACK = "buyback"` in
   `apps/web/src/lib/printing.js`, so a store can route buybacks to a different
   printer (e.g. A5 laser for buyback receipts vs 80mm thermal for sales).
2. **Buyback-specific sections** appended to `RECEIPT_SECTIONS`:
   - `buyback_heading` — "Buyback Receipt" (or localized).
   - `device` — product name, variant, condition grade, battery health.
   - `serial_imei` — serial number and IMEI (always shown on a buyback; on
     sales receipts serials are a toggle).
   - `payout` — method (cash / store credit / bank transfer) and amount.
   - `declaration` — a fixed ownership/condition disclaimer line.

These sections are only offered in the buyback template editor; the sales
template editor keeps its current section list.

### 7.3 Default buyback template

A built-in fallback layout named `buyback` (used when a store has no saved
buyback template and the older per-store `receipt_templates` has no `buyback`
key):

```
logo                 (center)
business_name        (center)
buyback_heading      (center, bold, uppercase)
receipt_date         (left)
order_number         (right)  — buyback number: BB-<n>
customer_name        (left)
customer_phone       (left)
blank
device               (left)   — MacBook Pro 14" 2024 · 16GB/512GB
serial_imei          (left)   — Serial: M6QMF6KXKC  ·  IMEI: ...
condition            (left)   — Condition: good · Battery: 92%
payout               (left)   — Paid to customer: $ 450.00 (cash)
blank
declaration          (center, small)
note                 (center)
```

### 7.4 Customization surfaces

In **Settings → Receipts** the store gets a **Buyback** tab alongside the
existing sales receipt editor:

- **Template**: pick an existing named template or create a new one. Each named
  template is independently edited (sections added/removed/reordered, per-section
  font/align/size).
- **Paper size**: thermal 80mm / A5 / A4.
- **Buyback number prefix**: e.g. `BB-` (defaults to `BB`).
- **Logo**: reuse the sales logo or upload a different one
  (`buyback_receipt_logo`, falls back to `receipt_logo`).
- **Payout methods shown**: toggle whether to print the payout method.
- **Declaration text**: editable (defaults to a short ownership disclaimer; the
  shop can add its own legal wording). Bilingual (en/km) like the rest.
- **Print automatically**: after a buyback is accepted, print immediately
  (mirrors *Auto-print receipt* for sales).

All receipt customization is stored on the company (and mirrored onto each store
for the backend prefix/tax readers), so it survives reprints and applies
workspace-wide.

### 7.5 Printing

A buyback receipt prints the same way a sales receipt does:

- `window.print()` in a normal browser (print dialog).
- Silent with `--kiosk-printing` (`docs/printing.md`).
- Native with QZ Tray, targetable via the `buyback` document kind
  (`docs/native-printing.md`).

A **Print buyback receipt** button is shown on the trade-in detail and on each
record in the trade-ins list in the POS.

## 8. Web UI (`apps/web`)

- **Trade-in modal** (`TradeInModal` in `features/sales.jsx`): when the entered
  serial already exists and was previously sold, show a banner: *"This serial was
  sold before — it will be re-stocked as a buyback."* Show the original sale
  (date, customer) so staff can confirm it's the same unit.
- **Buyback kind toggle**: `trade_in` (credit to a sale) vs `buyback` (payout).
  For `buyback`, capture payout method.
- **Auto-close on accept**: recording a buyback/trade-in closes the modal and
  shows a toast naming the item; the printable record lives on the trade-ins
  list. For `trade_in`, the credit is applied to the current sale automatically.
- **Trade-ins list / detail**: print button per record; badges for kind and
  status.
- Behind the `serials` capability (electronics), same as trade-ins today.

## 9. Migration

- Add `source_sale_order_id` to `trade_ins` (nullable FK, additive revision
  chained to the current single head).
- No schema change to `product_serials` — all fields already exist.
- No data migration required; existing serials are unaffected.

## 10. Rollout

| # | Branch | Scope |
|---|---|---|
| 0 | `docs/buyback-and-receipts` | this document |
| 1 | `feat/buyback-restock` | `POST /trade-ins` re-stocks existing serial; tests |
| 2 | `feat/buyback-receipt` | buyback receipt renderer + `BUYBACK` print kind + defaults |
| 3 | `feat/buyback-receipt-customization` | Settings → Receipts buyback tab; per-template sections |
| 4 | `feat/buyback-pos-flow` | POS modal banner, payout method, print button |

## 11. Out of scope

- Automated price guides / market valuation for buyback offers.
- IMEI blacklist / stolen-device registry lookups (recommended as a manual step
  before accepting a buyback, not automated here).
- A cash-out expense/tender ledger entry for buyback payouts (the receipt is the
  proof; ledger integration follows).
- Cross-store buyback (device is stocked at the accepting store).
- Financing / instalment payouts to the customer.
