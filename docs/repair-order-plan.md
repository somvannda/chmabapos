# Repair orders (paid repairs)

Status: Implemented — paid repair jobs ship end to end (phases 0–5) with
serialised parts, part holds from start, KHQR collection, quote approval gates
and shop-owned unit refurbishment; see §6a.
Owners: Engineering
Scope: design proposal for taking a customer's device into the shop for a
charged repair. The lightweight path — selling a "repair labour" service product
plus the part on one order — is already shipped (#1178).

Related: `docs/warranty-claim-plan.md`, `docs/expenses-and-profit-loss.md`,
`docs/trade-in-plan.md`, `docs/product-model.md`, `app/models.py`
(`SerialServiceTicket`, `ProductSerial`, `Order`), `app/services/expenses.py`.

## 1. Goal

A customer walks in with a device that is out of warranty (or was bought
elsewhere). The shop should be able to:

1. record the intake — customer, device, serial if known, reported fault,
   accessories, condition;
2. diagnose it and quote labour and parts;
3. get the customer to approve (or decline) the quote;
4. track the work through to ready;
5. consume the parts from stock, invoice the job and collect payment;
6. keep the unit's own history (serial, warranty, condition) and the
   profit-and-loss statement honest.

## 2. Current state

- **Warranty work** is covered by `WarrantyClaim` (file → decide → resolve) on
  a unit the shop sold; repair cost is an expense on the day the claim is
  resolved, replacements come from stock, returned units re-enter at zero basis.
- **Service history** exists per serial: `SerialServiceTicket` (`ticket_type`,
  `status`, `summary`, `cost`, `resolved_at`) and the serial drawer's Service
  panel.
- **The lightweight paid repair** (#1178): a non-inventory service product
  (e.g. "Repair labour") sold alongside the part on a normal order. Revenue and
  the part's cost land on the sale date. This works for a one-visit repair, but
  has no intake record, no quote/approval, no status, no reservation of parts
  and no customer notification.

Gaps this design closes:

- no record of what arrived, when, and in what condition;
- no quote that the customer approved before work starts;
- no job status (intake / quoted / in progress / ready / collected);
- parts are only taken off the shelf when the sale is rung up, which happens
  after the work — or not at all if the customer changes their mind;
- a shop-owned unit brought back from a warranty swap and repaired for resale
  has no repair job to attach its refurbishment to;
- the customer is not told when the device is ready.

## 3. Design principles

1. **The job is the spine.** One `RepairOrder` per visit; every line, event and
   payment hangs from it. The serial (when known) links it to the unit's history.
2. **Money only moves through real payments.** A quote is not revenue; the
   invoice is an ordinary `Order` created at collection, so tax, tenders,
   discounts, refunds and the shift drawer work unchanged.
3. **Parts leave stock when consumed, not when quoted**, and their cost is
   frozen on the line at that moment.
4. **A customer's unit is never capitalised into shop stock.** Parts are cost
   of goods sold against the invoice. A **shop-owned** unit (in stock /
   returned / defective) is repaired without an invoice and its cost
   capitalises into `refurb_cost` (the #1173 rule), so the resale recovers the
   repair only.
5. **Warranty first.** If the unit is inside warranty, file a `WarrantyClaim`
   instead and link it; the repair order bills nothing.
6. **Reuse the primitives**: `SerialServiceTicket` for the work log on a
   serialised unit, `StockMovement` for parts, `ApprovalRequest` for expensive
   quotes, the existing mail/notification services for "ready" notices.

## 4. Data model

### 4.1 `RepairOrder`

- `id`, `company_id`, `store_id`
- `job_number` — per store via `next_document_number(scope="repair", prefix="RO")`
- `customer_id` (nullable FK `customers`) — walk-ins allowed
- `serial_id` (nullable FK `product_serials`), `serial_number` snapshot,
  `imei` optional — known when the device was sold by the shop or its serial
  was read at intake
- `device_description` (brand / model text), `accessories` (JSON list)
- `issue` (what the customer reports), `diagnosis` (what the technician found)
- `status` — `intake | quoted | approved | in_progress | ready | collected |
  declined | cancelled`
- `technician_id` (nullable FK `users`)
- `quote_total` (snapshot), `approved_at`, `approved_by` (who recorded the
  customer's yes), `promised_at`
- `order_id` (nullable FK `orders`) — the invoice created at collection
- `warranty_claim_id` (nullable FK `warranty_claims`) — when the repair turns
  out to be warranty work
- `service_ticket_id` (nullable FK `serial_service_tickets`) — the work log
  entry on a serialised unit
- `received_at`, `completed_at`, `collected_at`, `created_by`, timestamps

### 4.2 `RepairOrderLine`

- `id`, `repair_order_id`, `company_id`
- `kind` — `labour | part | fee`
- `description`, `quantity`, `unit_price`
- `product_id` / `variant_id` (nullable FK, required for `kind = part` so the
  part can be drawn from stock)
- `unit_cost` — frozen when the part is consumed, `None` for labour
- `stock_consumed` (bool) — whether the line has drawn from stock yet

A `labour` line is not a product sale; at collection it maps to the invoice
line against a configurable service product (or a direct non-stock line) so the
existing order machinery prices it.

### 4.3 `RepairOrderEvent`

`id`, `repair_order_id`, `from_status`, `to_status`, `note`, `actor_id`,
`created_at` — append-only, like `WarrantyClaimEvent`.

## 5. Workflow

1. **Intake** — create the job at the counter: customer, device, serial if
   known, issue, accessories, condition note/photos (reuse serial photos when a
   serial exists). Status `intake`. If the unit is a **sold serial inside the
   customer warranty**, offer a warranty claim instead and link it.
2. **Diagnose & quote** — the technician adds `labour` / `part` / `fee` lines.
   Submitting the quote moves to `quoted` and freezes `quote_total`. Quotes
   above the configured threshold go through `ApprovalRequest` (action
   `repair_quote`), reusing the approval policy.
3. **Customer decision** — the counter records approve (`approved`) or decline
   (`declined`, device returned untouched, no charge).
4. **Repair** — `in_progress`: part lines **reserve** their stock (or consume
   on start — decision §10). A part that is unavailable stays a backordered
   line and blocks `ready`.
5. **Ready** — when work is finished the technician marks `ready`, the customer
   is notified (email if present, in-app notification), and the invoice draft is
   prepared but not yet charged.
6. **Collect** — creates the `Order` (labour mapped to the service product,
   parts drawn from stock with their frozen cost), takes payment through the
   usual tenders, marks `collected`. Revenue and parts COGS land on this date.
7. **Cancel / decline** — before collection: release any reservations, return
   the device; a collected job can only be refunded through the order refund.

If a job turns out to be warranty work at diagnosis, the technician links a
`WarrantyClaim` and the job closes without an invoice (warranty cost rules apply).

**Shop-owned units**: a unit the shop owns (e.g. the defective MacBook from a
warranty swap) is also a repair job, but `collect` is replaced by
"return to stock": parts consume from stock and capitalise into
`ProductSerial.refurb_cost`, no invoice is created, and the resale carries the
repair as its cost of goods.

## 6. Accounting & P&L

| Event | Treatment |
|---|---|
| Quote submitted / approved | No P&L effect — not revenue |
| Part consumed for a customer's unit | The invoice line carries the frozen part cost → **COGS** on the invoice date |
| Labour line collected | **Revenue** on the invoice date, zero COGS (service line) |
| Job collected | Revenue and COGS on the collection date (the invoice's `paid_at`) |
| Shop-owned unit repaired | No revenue; cost capitalised in `refurb_cost`, recovered on resale |
| Warranty link | `WarrantyClaim` rules: expense on `resolved_at`, replacement from stock, supplier credit when received |
| Cancelled before collection | No effect; reservations released, parts returned |

No new P&L lines are needed: repair revenue is ordinary sales revenue and part
cost sits in cost of goods sold, so the existing statement and contribution
line stay the single source of truth.

### 6a. Phase 3 implementation notes (as shipped)

- The invoice is created at collection through the normal sale endpoint, with
  each line priced at the amount the customer approved (`OrderItemRequest.unit_price`,
  guarded by `sales.price_override`). Requests without an override still price
  from the catalogue.
- Labour and fee lines are billed through a store-configured **non-inventory
  service product** (`repair_service_product_id` in store preferences), chosen
  on the first collection and remembered afterwards.
- Quote lines that map to the same product and variant are merged into one
  invoice line with a quantity-weighted unit price, so the invoice total equals
  the approved quote (to the cent).
- Part lines are consumed by the sale itself: stock leaves the shelf and its
  cost is frozen on the invoice line. A **serialised part** names its exact
  in-stock unit on the line (one unit per line): the serial is checked in stock
  and not already on another open job when quoted, and sold by the invoice at
  collect, freezing that unit's own cost as COGS.
- **Parts are held from `start`.** Starting a repair takes each quoted part off
  the shelf (a `repair_reservation` movement for stock, `reserved` status for a
  serialised unit), so neither the till nor another repair can take it while the
  work is open. Collecting releases the hold just before the invoice draws the
  part itself; cancelling releases it back to the shelf.
- Cash, card and bank collection settle immediately. **KHQR** collection creates a
  payment-pending invoice, links it and leaves the job `ready`; the job becomes
  `collected` when the payment settles (webhook or payment recheck). Collecting
  again while that invoice is pending, or cancelling the job, is refused until
  the pending invoice is cancelled in Orders; cancelling it lets the job be
  collected another way. The web, Android and iOS repair drawers show the
  payment QR (Android draws it with ZXing, iOS with CoreImage), poll the linked
  invoice and refresh the job to `collected` when it settles; if that invoice
  is cancelled, expired or failed the job returns to the collect panel so it
  can be paid another way.
- **High-value quotes reuse the approval policy.** The `repair_quote` action
  gates the customer approval (`POST /repair-orders/{id}/approve`) at the quote
  total threshold. Under an `approval` rule a non-approver (or a manager when
  maker-checker is on) gets `202 pending_approval` and the job stays `quoted`
  until the request is decided; approving it records the customer approval and
  moves the job to `approved`, with the approver named in the event. An
  allowed approver self-approving (owner, or maker-checker off) approves
  directly. A `review` rule approves and flags the quote to managers. Editing
  a quote line, declining or cancelling the job expires any open request, and
  the request carries the quote total it was raised for, so approving an old
  amount is refused. The web Settings approval-policy table exposes the rule
  and the repair drawer reports the queued approval; mobile surfaces the
  pending-approval outcome too.
- **Shop-owned units return to stock instead of being invoiced.** A job whose
  typed serial (or `serial_id`) matches a unit the shop owns (status `in_stock`,
  `returned` or `defective`) is marked `shop_owned`. It runs the same
  intake → quoted → approved → in_progress → ready flow (so parts are held from
  `start`), but `collect` is refused; `POST /repair-orders/{id}/return-to-stock`
  consumes the parts (non-serial stock at its costing basis, serialised parts
  leave stock) and capitalises their cost into `ProductSerial.refurb_cost`,
  records a resolved `SerialServiceTicket`, returns the unit to `in_stock` (and
  back into its store balance) with terminal status `returned_to_stock`. No
  order, payment or revenue is created; the resale's COGS is the unit's
  `cost_price + refurb_cost`. The web, Android and iOS drawers offer **Return to
  stock** on these jobs and the stock ledger labels `repair_consumed` /
  `repair_returned` movements.
- **Warranty work closes the repair without an invoice.** An open repair can
  link a customer `WarrantyClaim` for the same sold unit via
  `POST /repair-orders/{id}/warranty` (`claim_id`, optional `note`): any held
  parts go back to the shelf, open quote approvals expire, the job ends in
  terminal status `warranty` with `warranty_claim_id` set and `completed_at`
  stamped, and no order, payment or revenue is created. The claim keeps its
  own status; deciding/resolving it later applies the existing warranty cost
  rules (expense on `resolved_at`, supplier credit when received). Linking is
  refused when the claim is for a different unit or store, is denied/replaced/
  refunded, already belongs to another repair job, or the job is shop-owned or
  closed. The web drawer loads the store's claims, offers the matching ones for
  the job's serial and a **Close as warranty** button; mobile renders the new
  status.
- **Serial history drawer.** `GET /serials/{id}` returns the unit together
  with its linked repair orders (job number, status, issue, quote total and
  timestamps), warranty claims and service tickets. Both web serial drawers —
  Find a serial and a product's Serials service panel — load that detail and
  list repair orders and warranty claims alongside the existing tickets.
- **Serial-drawer intake.** `GET /serials` now also returns the sold unit's
  `customer_id` (from its original order). The web Find a serial drawer offers
  **New repair order** for `sold`, `in_stock`, `returned` and `defective` units:
  the modal prefills the unit/device, carries the sale customer, shows the
  customer warranty check (inside warranty suggests a claim, absent/expired
  otherwise) or the shop-owned refurbishment notice, and posts `serial_id`
  (plus `customer_id` for a sold unit) to open the repair job and refresh the
  drawer's service history.
- **Customer repairs keep a service ticket.** A repair job linked to a serial
  creates one `SerialServiceTicket` at intake (`summary` = job number + issue),
  linked through `RepairOrder.service_ticket_id`, and keeps it in step: start
  sets `in_progress`; diagnosis edits update its description; collect (cash/
  card/bank or settled KHQR via `complete_order`) resolves it; return-to-stock
  reuses it and records the capitalised cost and matching `capitalized_cost` so
  later ticket edits never double-count; cancelling, declining or closing as
  warranty marks it `cancelled`. Walk-in jobs without a serial keep no ticket,
  and quote lines stay on the job.
- **Collected customer notice.** Collecting a customer repair — cash/card/bank,
  a settled KHQR payment via `complete_order`, or a self-healed paid invoice —
  queues a transactional `repair_collected` email (gated by `email_receipts`,
  deduped per job) naming the job, device, invoice number and total with the
  same public status link. Shop-owned returns and walk-ins without a customer
  email send nothing; a mail failure never undoes the collection.

## 7. API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/repair-orders` | create at intake |
| `GET` | `/repair-orders` | list, filter by status / customer / serial |
| `GET` | `/repair-orders/{id}` | detail with lines and events |
| `PATCH` | `/repair-orders/{id}` | diagnosis, device, technician, promised date |
| `POST` | `/repair-orders/{id}/lines` | add a labour / part / fee line (before approval) |
| `DELETE` | `/repair-orders/{id}/lines/{line_id}` | remove a line (before approval) |
| `POST` | `/repair-orders/{id}/quote` | submit quote (approval gate) → `quoted` |
| `POST` | `/repair-orders/{id}/approve` | record customer approval → `approved` |
| `POST` | `/repair-orders/{id}/decline` | record decline → `declined` |
| `POST` | `/repair-orders/{id}/start` | begin work (reserve parts) → `in_progress` |
| `POST` | `/repair-orders/{id}/ready` | finish work, create draft invoice → `ready` |
| `POST` | `/repair-orders/{id}/collect` | invoice + payment → `collected` |
| `POST` | `/repair-orders/{id}/cancel` | cancel before collection → `cancelled` |
| `GET` | `/serials/{id}` | include linked repair orders alongside claims (backfill the serial drawer's history) |

Every transition writes a `RepairOrderEvent`; the new routes need entries in
`tests/test_permission_matrix.py` and a regenerated `openapi.json` + API client.

## 8. UI

- **Web — Repairs view** (workspace nav, behind the `repairs` capability / plan
  feature): list by status with age and customer, like the warranty claims list.
- **Job drawer**: device + customer + serial, issue/diagnosis, quote lines with
  add/remove, events timeline, status actions (Quote, Approve/Decline, Start,
  Ready, Collect, Cancel), and the invoice once collected.
- **Intake** from the Repairs view or from a serial's drawer (prefilled serial,
  customer, warranty check). The web Find a serial drawer offers **New repair
  order** for sold and shop-owned units; the lookup carries the sale's
  `customer_id` and the prefilled intake shows the unit, customer, warranty
  state and shop-owned notice before creating the job.
- **Serial drawer**: linked repair orders, warranty claims and service tickets
  in the Service panel (both Find a serial and a product's Serials drawer).
- **Customer status page** (later phase): a signed link with job status, like
  the online-order tracking page.
- **Android / iOS**: list, job detail, status transitions in a later phase.

## 9. Permissions

- `repairs.view` — see jobs
- `repairs.manage` — intake, diagnose, quote, start, ready, cancel
- `repairs.collect` — approve/decline on behalf of the customer and collect payment
- High-value quotes reuse the approval policy: action `repair_quote` with a
  threshold and approvers, like `refund` / `stock_write_off`.

Owner and manager get all three by default; cashier gets view + collect.

## 10. Open decisions

1. **When stock leaves the shelf.** Resolved: **hold at start, consume at
   collect** (release on cancel). Starting a repair draws non-serial part stock
   from its balance and marks serialised units reserved; collecting releases the
   hold just before the invoice draws the part as a sale, and cancelling releases
   it back to the shelf.
2. **When the invoice exists.** Recommendation: create the `Order` at **collect**
   only. A deposit, if wanted, reuses the reservation `.deposit` machinery.
3. **Labour line mapping.** Recommendation: a per-store setting naming the
   non-inventory "Repair labour" service product; if unset, the collect step
   refuses with a clear message until the product is chosen.
4. **Work log reuse.** Recommendation: keep `SerialServiceTicket` and link one
   when the unit has a serial, so the existing serial Service panel keeps
   working; the quote lines are separate from the ticket.
5. **Customer notifications.** Recommendation: email (when the customer has an
   address) + in-app; SMS later.
6. **Approval gate.** Resolved: `repair_quote` is part of the approval policy
   (default `review` over 100) and gates the customer approval transition, so
   a large quote needs a manager even if the customer said yes at the counter.

## 11. Migration

Additive tables only: `repair_orders`, `repair_order_lines`,
`repair_order_events`, plus indexes on `(store_id, status, created_at)` and
`(serial_id)`. No change to `orders`, `product_serials` or `warranty_claims`.
New per-store document scope `repair`.

## 12. Rollout

| # | Branch | Scope |
|---|---|---|
| 0 | `docs/repair-order-plan` | this document |
| 1 | `feat/repair-order-core` | models, migration, CRUD + quote/approve/start/ready/collect/cancel, events, tests, permission matrix |
| 2 | `feat/repair-order-ui` | web Repairs view + job drawer + serial drawer link, openapi + API client |
| 3 | `feat/repair-order-accounting` | invoice creation at collect, part reservation/consumption, shop-owned unit capitalisation, warranty-claim link |
| 4 | `feat/repair-order-notify` | ready/collected notifications + customer status page |
| 5 | `feat/repair-order-mobile` | Android and iOS parity |

## 13. Out of scope

- Technician dispatch / scheduling and route optimisation.
- Supplier purchase automation for backordered parts.
- Third-party repair-centre or warranty-registry integrations.
- Customer self-service booking.
- Warranty-claim auto-detection from external serial registries.
