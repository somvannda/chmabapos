# Backdated sales

Status: Implemented 2026-12-14. Applies to `apps/web` and any client that
creates an order.

## Why

A sale does not always reach the system on the day it happened: the till was
offline, the power was out, or the shop closed before the day's takings were
keyed in. Keying it the next morning used to put the revenue in the wrong
reporting period and start the serial warranty clock on the wrong day.

## The two dates

| Field | Meaning | Drives |
|---|---|---|
| `Order.paid_at` | The **business date** of the sale. Can be backdated. | Revenue, items sold, margin, GDT period, serial `sold_at` and the customer warranty clock |
| `Order.recorded_at` | When the sale was **keyed in**. Always "now". | Shift totals and the cash drawer (Z-report) |

A normal sale sets both to the same instant. A backdated sale sets `paid_at` to
the chosen day and leaves `recorded_at` at the moment of entry, so yesterday's
revenue and today's cash are both correct.

Without the split, a backdated sale would fall outside today's shift window
*and* outside yesterday's already-closed shift: the cashier's drawer would show
a surplus and the sale would appear in no Z-report at all. The shift query
therefore reads `coalesce(recorded_at, paid_at)`, so orders that predate this
change keep their old behaviour.

## Rules

- At most **3 days** back. A longer correction is a data fix, not a sale.
- Never in the future.
- **Only a sale paid in full now.** A KHQR payment settles when the provider
  says so and a reservation deposit is collected later, so neither can be given
  a date the money did not follow. Split cash/card sales (no QR) are fine.
- A **reason** is required, and the order gets a `sale_backdated` audit entry —
  the correction moves revenue between tax periods.
- Role: owner or manager, or a custom role holding `sales.backdate`.

## What it does not do

- It does not edit an existing sale. Rewriting history is a different (and much
  more dangerous) operation; a wrongly dated sale is refunded and re-keyed.
- It does not change the receipt number, the shift a sale was rung in, or the
  stock movements: stock still leaves the shelf when the sale is keyed.

## Where it lives

- `POST /orders` accepts `sale_date` (date) and `backdate_reason` (string).
- `complete_order(..., completed_at_override=...)` carries the date into
  `paid_at` and the sold serials.
- The POS payment panel shows a **Sale date** field for permitted roles; it is
  empty by default, and the reason is required before the sale can complete.
