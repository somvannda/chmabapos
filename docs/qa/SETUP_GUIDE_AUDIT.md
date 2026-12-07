# Setup Guide Audit

Method: read the published guide from `GET /api/v1/public/guides`, then execute
its steps in the live UI and compare wording, navigation names and ordering with
what the product actually does. Only guides actually walked are scored.

Scoring: Accuracy (does each instruction match the UI), Completeness (does the
guide leave the business operable), Clarity, Sequence. 1–5 each.

## Audited

### Coffee → `ring-up-your-first-sale`

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 2/5 | Step 1 offers "Takeaway, Dine-in or Delivery", but a coffee workspace has no tables pack, so Dine-in is not offered. Step 2 names **Iced Latte - 16 oz**, **Hot Latte - 12 oz** and **Butter Croissant**; a new coffee workspace seeds *Sample Iced Latte / Sample Cappuccino / Sample Iced Tea* with no sizes or oat milk. A reader cannot follow the steps literally. |
| Completeness | 4/5 | Payment, split tender, receipt and Orders check are all present. |
| Clarity | 5/5 | Excellent step granularity. |
| Sequence | 5/5 | Register → cart → pay → verify is right. |

**GDE-004 (Medium):** the guide is written against the demo workspace, not the
seeded new workspace. Fix: either name the seeded samples, or state "your menu
will differ; the same steps apply", and drop Dine-in for coffee (or say it
appears only when the Tables pack is on).

### Electronics → `sell-service-and-trade-in`

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 4/5 | Serial pick at checkout, Find a serial, trade-in before payment all match verified behaviour. Service ticket creation and "refund only the exact serialized unit" were read, not executed. |
| Completeness | 4/5 | Covers the full unit lifecycle including returned/defective stock. |
| Clarity | 5/5 | Clear and ordered. |
| Sequence | 5/5 | Sell → look up → service/trade-in is the real flow. |

No new defect; mark the service-ticket and serial-refund steps UNVERIFIED.

### Mart → `sell-and-reconcile-your-mart`

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 4/5 | Scan/search/weight and split payment match. "Record waste" has no dedicated flow verified; stock adjustment with a reason is the closest. |
| Completeness | 4/5 | Adds expiry and low-stock habits. |
| Clarity | 5/5 | Good. |
| Sequence | 5/5 | Sell → refund → close counter. |

No new defect; waste/stock-write-off remains UNVERIFIED.

### Electronics → `build-a-serial-tracked-catalogue`

Walked the product/serial creation path on the live electronics tenant.

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 3/5 | Steps 1 and 2 match the product form and the serials modal, except step 2 says **"Set unit cost"** — the Add-serials modal has only serial/IMEI, supplier and customer warranty months, and a condition block. There is no unit-cost field, so manually added serials end with `cost_price = NULL`. |
| Completeness | 3/5 | No warning that the "Opening stock" field is ignored when serial tracking is on (BUG-011). A reader can save stock that the register never sells. |
| Clarity | 5/5 | Short, ordered, unambiguous. |
| Sequence | 4/5 | Model → units → variants is right; the missing cost step breaks the margin chain later. |

**Defect GDE-002 (Medium):** the guide instructs "Set unit cost" where the UI offers
no such input. This is the documentation half of BUG-013: units enter stock with no
cost, and the sale then borrows a cost from an unrelated layer. Fix either the UI
(add cost to the Add-serials form) or the guide (point to the purchase receipt as
the only cost source), and state the warranty start rule.

### Mart → `receive-stock-and-track-expiry`

Read against the verified mart behaviour; PO receiving was exercised on the
electronics tenant, where the receive modal exposes quantity and serial/IMEI only.

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 3/5 | "Add batch and expiry on receipt" could not be confirmed: the receive modal we used has no batch/expiry input, and batches are managed separately under Products → Manage batches. Needs a mart-specific receive test before scoring higher. |
| Completeness | 3/5 | Does not explain that adding a batch **allocates existing stock** rather than increasing it (verified: 6 + 4 batches on 10 units kept stock at 10). A reader can easily double-count. |
| Clarity | 4/5 | Clear headings and weekly expiry-check habit. |
| Sequence | 4/5 | Suppliers → PO → batches → reorder is sensible. |

**Defect GDE-003 (Medium, to confirm):** "Add batch and expiry on receipt" and
"Adjust expired stock with a reason" need a mart PO-receive walkthrough; the batch
allocation semantics must be stated explicitly.

### Restaurant → `create-your-restaurant-workspace`

Walked against the live restaurant tenant while onboarding.

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 4/5 | Steps 1–2 and 4 match the real signup, verification, company, business-type and settings flow. Step 3 says to check that **"Tables"** appears in the navigation; the UI shows **Floor** and **Kitchen**, and there is no "Tables" item. |
| Completeness | 3/5 | It never tells the reader to add areas and tables in **Settings → Tables** before expecting a usable floor, nor links to the dedicated tables guide. A new owner can finish this guide with an empty Floor. |
| Clarity | 4/5 | Plain, ordered instructions. |
| Sequence | 4/5 | Menu → floor → settings is sensible; the floor step arrives after the workspace guide. |

**Defect GDE-001 (Medium):** step 3 names a non-existent navigation item
("Tables") and omits the required "add areas and tables" action. Fix: say
"Check that **Floor** and **Kitchen** appear", and add "Open Settings → Tables,
add at least one area and table" with a link to `set-up-tables-and-qr-ordering`.
This is the documentation face of BUG-010 (onboarding never surfaces tables).

### Restaurant → `set-up-tables-and-qr-ordering`

Executed: created area **Ground floor**, table **T1 / 4 seats**, opened Floor,
started a dine-in order, held it, saw the ticket on the kitchen board, resumed
and settled it.

| Criterion | Score | Notes |
|---|---|---|
| Accuracy | 5/5 | "Settings → Tables", "Add the first area name", "Add table", area/seat fields, "Open Floor" all match. |
| Completeness | 5/5 | Covers areas, tables, QR printing and the service loop (available → order → ticket → cleaning). |
| Clarity | 5/5 | Step-per-action, no jargon. |
| Sequence | 5/5 | Areas → tables → QR test → service is the correct order. |

**No defects.** QR scanning itself was not executed (no phone), so the QR steps
are "read, not verified" rather than passed.

## Not audited (33 of 37 guides)

Coffee shop (12), Mart (5), Electronics (4), General retail (4), Every shop (4),
and the remaining 6 restaurant guides. These must not be scored until walked.

## Open questions for the guide programme

- Do the coffee guides reference "Deliveries" only when the pack is on? The
  coffee tenant showed Deliveries; shop did not.
- Do the electronics guides tell the user to add serials **before** setting
  opening stock? BUG-011 (opening stock silently dropped) makes the order of
  those two actions matter.
- Do the mart guides explain that batches allocate existing stock rather than
  add to it? Verified behaviour is allocation.
