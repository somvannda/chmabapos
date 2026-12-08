# Setup Guide Audit

Method: read every published guide from `/api/v1/public/guides`, then compare its
instructions with the behaviour verified in the live product. 37 guides were read.
A guide is scored on accuracy (does each instruction match the UI), completeness,
clarity and sequence (1–5). "Verified" means the step was executed; "read" means
the wording was checked against known UI but the specific flow was not run.

Scores reflect accuracy against the **current** product, not writing quality.

## Remediation

All nine guide defects were corrected in `app/guide_content.py` and pushed to
existing databases by `20261208_refresh_guide_copy.py`:

- **GDE-001** — restaurant workspace now says Floor/Kitchen and mentions the
  seeded Main floor / T1.
- **GDE-002** — electronics no longer claims Add serials has a unit-cost field;
  cost comes from the receipt.
- **GDE-003** — mart batches are added under Products → Manage batches after
  receiving, and the copy says batches split existing stock.
- **GDE-004** — coffee first sale uses sample drinks and only the order types the
  coffee pack offers.
- **GDE-005** — adjust takes the new counted quantity, not a minus delta.
- **GDE-006** — discount approval is described as a review flag, not a block.
- **GDE-007** — a table ticket is resumed from Held orders before Charge.
- **GDE-008** — kitchen copy says Fire all (per-course firing is not available).
- **GDE-009** — online tickets are settled from Held orders.

`test_guide_copy_qa_fixes.py` keeps the stale phrases out of the seed copy.

## Score table

| # | Path | Guide | Score | Notes |
|---|---|---|---|---|
| 1 | Coffee | plan-your-coffee-shop | 5 | Planning advice; no UI claims. |
| 2 | Coffee | create-your-workspace | 4 | Matches onboarding and settings. |
| 3 | Coffee | build-your-coffee-menu | 4 | Modifier-group location read, not executed. |
| 4 | Coffee | sizes-milk-and-extras | 3 | Assumes demo sizes/oat milk; "each size as its own tile" unverified. |
| 5 | Coffee | price-for-margin | 3 | "Turn on the approval requirement for larger discounts" does not block (BUG-021). |
| 6 | Coffee | payments-receipts-and-display | 4 | KHQR and customer display not executed (no provider/monitor). |
| 7 | Coffee | ring-up-your-first-sale | 2 | **GDE-004**: names non-seeded drinks and Dine-in that coffee does not offer. |
| 8 | Coffee | holds-splits-and-refunds | 4 | Hold/refund verified; cancel-pending unverified. |
| 9 | Coffee | keep-stock-honest | 3 | **GDE-005**: "Adjust and a minus quantity" — adjust takes an absolute quantity. |
| 10 | Coffee | open-and-close-the-day | 4 | Close verified and reconciles; live shift view bug is BUG-015. |
| 11 | Coffee | train-your-team | 4 | Invite/manager/cashier verified; custom roles not. |
| 12 | Coffee | coffee-shop-launch-checklist | 4 | KHQR/printing items read only. |
| 13 | Restaurant | plan-your-restaurant | 5 | Planning advice. |
| 14 | Restaurant | create-your-restaurant-workspace | 3 | **GDE-001**: says "Tables" appears in nav (it is Floor/Kitchen) and omits adding tables. |
| 15 | Restaurant | build-a-menu-the-kitchen-can-run | 4 | Modifier printing unverified. |
| 16 | Restaurant | set-up-tables-and-qr-ordering | 5 | Areas, table, seats, floor and service loop verified; QR scan not (no phone). |
| 17 | Restaurant | take-a-dine-in-order | 3 | **GDE-007**: "Open the ticket and choose Charge" — the ticket drawer has no Charge; settle via Held orders. |
| 18 | Restaurant | run-the-kitchen-and-deliveries | 3 | **GDE-008**: per-course "Fire" button does not exist; the drawer offers Fire all. Delivery verified. |
| 19 | Restaurant | close-the-day-and-read-reports | 4 | Close, reports, reservations verified; waste wording shares GDE-005. |
| 20 | Restaurant | train-your-team-and-launch | 4 | Split/close verified; discount approval gap (BUG-021). |
| 21 | Mart | plan-your-mart | 5 | Planning advice. |
| 22 | Mart | create-your-mart-workspace | 4 | Plan claim (purchasing/batches) correct. |
| 23 | Mart | build-your-mart-catalogue | 4 | Barcode search and kg sale verified; pack variants not. |
| 24 | Mart | receive-stock-and-track-expiry | 3 | **GDE-003**: "record the expiry batch on receipt" not available in the receive modal; batch allocation semantics unstated. |
| 25 | Mart | sell-and-reconcile-your-mart | 4 | Weight/refund/expiry verified; waste flow unverified. |
| 26 | Electronics | plan-your-electronics-store | 5 | Planning advice. |
| 27 | Electronics | create-your-electronics-workspace | 4 | Feature packs exist; wording fine. |
| 28 | Electronics | build-a-serial-tracked-catalogue | 3 | **GDE-002**: "Set unit cost" in Add serials — no cost field; units get NULL cost (BUG-013). |
| 29 | Electronics | sell-service-and-trade-in | 4 | Serial sale, serial refund and trade-in verified; service ticket read only. |
| 30 | General retail | plan-your-retail-shop | 5 | Planning advice. |
| 31 | General retail | create-your-retail-workspace | 4 | Matches onboarding/feature packs. |
| 32 | General retail | build-your-retail-catalogue | 4 | Variant-tile claim unverified. |
| 33 | General retail | sell-and-close-your-retail-shop | 4 | Sale verified; waste unverified. |
| 34 | Every shop | take-orders-online | 3 | **GDE-009**: says settle online tickets from "Orders → Pending"; they land in Held orders. |
| 35 | Every shop | get-paid-with-khqr | 4 | Not executable without an ABA PayWay link; guard verified. |
| 36 | Every shop | set-up-staff-access | 4 | Invite/roles verified; custom roles need Pro, unverified. |
| 37 | Every shop | buy-stock-from-suppliers | 5 | Supplier, PO, partial receive, cancel all verified. |

Average accuracy across 37 guides: **4.0 / 5**.

## Guide defects

- **GDE-001 (Medium)** — restaurant workspace: names a non-existent "Tables" nav
  item and never says to add areas/tables before using the floor.
- **GDE-002 (Medium)** — electronics catalogue: "Set unit cost" in Add serials,
  but the modal has no cost field. Documentation half of BUG-013.
- **GDE-003 (Medium)** — mart receiving: "record the expiry batch on receipt" was
  not found in the receive modal; batches allocate existing stock, which the guide
  does not say.
- **GDE-004 (Medium)** — coffee first sale: uses demo drinks ("Iced Latte - 16 oz",
  "Butter Croissant") a new workspace does not have, and offers Dine-in that the
  coffee pack does not.
- **GDE-005 (Low)** — coffee/mart/restaurant waste: "Adjust and a minus quantity";
  the adjust endpoint takes an absolute on-hand quantity.
- **GDE-006 (Medium)** — coffee margin: "Turn on the approval requirement for
  larger discounts" — the policy is review-only for discounts; it does not hold
  the sale (BUG-021).
- **GDE-007 (Medium)** — restaurant dine-in: "Open the ticket and choose Charge" —
  the ticket drawer has no Charge; the ticket must be resumed from Held orders.
- **GDE-008 (Low)** — restaurant kitchen: "Choose Fire for the course" — only
  Fire all exists.
- **GDE-009 (Medium)** — every-shop online orders: says to settle from Orders →
  Pending; online tickets are Held orders until paid.

## Read but not executed

KHQR payment, customer display, receipt printing/QZ, table QR scanning, custom
roles, service tickets, pack-size variants, online paid checkout, waste flow.
These are marked read-only above and must not be counted as verified.
