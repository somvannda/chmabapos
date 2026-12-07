# Setup Guide Audit

Method: read the published guide from `GET /api/v1/public/guides`, then execute
its steps in the live UI and compare wording, navigation names and ordering with
what the product actually does. Only guides actually walked are scored.

Scoring: Accuracy (does each instruction match the UI), Completeness (does the
guide leave the business operable), Clarity, Sequence. 1–5 each.

## Audited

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
