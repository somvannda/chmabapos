# Expenses and profit & loss

Status: shipped — expense recording, recurring bills, approval, and the
profit-and-loss report are available on the web POS, Android and iOS.

## Why expenses are separate from purchasing

A purchase order buys **stock**, which is an asset. The cost only becomes a cost
of doing business when the unit is sold, at which point it enters the statement
as cost of goods sold. Recording a purchase order as an expense *and* counting
its cost again at sale time would deduct the same money twice. The expense
ledger therefore holds operating costs only: rent, wages, utilities, supplies,
transport, marketing, repairs, bank fees, taxes and other sundries.

The starter chart of accounts is seeded per company. "Stock purchases" is
deliberately absent.

## Data model

| Table | Purpose |
|-------|---------|
| `expense_categories` | Company-wide chart of accounts. Archived, not deleted, once a category has history. |
| `expenses` | One operating cost: `spent_on`, amount, tax included, payee, payment method, reference, note, optional receipt photo, status, recurrence, approval link. |

`store_id` null means a **company-wide** cost (head-office rent, an accountant).
A store view includes its own costs plus the company-wide ones. A company-wide
cost can carry **allocations** — a list of `{store_id, percent}` summing to 100 —
in which case each store's profit and loss (and budget actuals) deduct only its
percentage share, while the consolidated statement still counts the cost once.
Without allocations the legacy behaviour stays: the full cost is shown in every
store. Allocations are set on the web expense form and, like the amount, are
immutable once the expense is posted (mobile expense forms are store-scoped, so
company-wide costs and their split are recorded on the web). Amounts are recorded in the current store's
currency; multi-currency consolidation is a later piece of work.

## Statuses

| Status | Counts in reports? | Meaning |
|--------|--------------------|---------|
| `draft` | No | Saved but unfinished. |
| `pending` | No | Waiting for an approver. |
| `posted` | Yes | Entered and final. |
| `rejected` | No | An approver declined it; can be edited and resubmitted. |
| `void` | No | Was posted, now reversed. Kept for the audit trail. |

Editing a pending expense withdraws the approval request and returns it to a
draft. A posted expense is corrected by voiding it and recording the
replacement, so a closed month never changes underneath a report that was already
read.

## Approval

`expense` is an action in the company approval policy (Settings → Approval
policy). When the policy is enabled and the amount is over the threshold:

* an owner (or an approver when maker-checker allows) posts immediately;
* anyone else's expense is created as `pending` and an `approval_requests` row
  points at it;
* approving posts it, rejecting marks it `rejected`;
* nothing reaches profit and loss until it is posted.

## Recurring bills

An expense can repeat weekly, monthly, quarterly or yearly. The API stores
`next_due_on`; an in-process worker posts the next occurrence on its date and
advances the schedule. A partial unique index on `(source_expense_id, spent_on)`
makes the sweep idempotent. Voiding a recurring bill stops its schedule.

## Budgets

`expense_budgets` holds one monthly limit per category per store. Budgets are a
plan, separate from the ledger, so changing a plan never rewrites a past actual.
An amount of zero deletes the row, and a category the payload does not mention
keeps its stored budget.

`GET /expense-budgets?month=YYYY-MM` compares the plan with posted spend for the
same store + company-wide scope as profit and loss. It returns each category's
budget, actual, variance, variance percentage and an `over_budget` flag, plus
`unallocated_actual` for spend in categories with no budget. `PUT` the same route
sets the month's amounts.

The web Expenses page shows a **Budget vs actual** card under the summary tiles
and a budget editor per category. Both are hidden for date presets that are not a
whole month, so a one-day view never compares one day's spend with a month's
budget.

Android and iOS show the same card for the current-month view and can edit it:
a sheet lists every category with its posted spend so far and a field for the
month's limit, then `PUT /expense-budgets` saves the month.

## Cash out and the shift drawer

A cash expense leaves the drawer, so the Z-report now includes it. The expected
drawer is:

```
opening float
+ cash sales
− cash refunds
− cash expenses        (posted, payment_method = cash)
− cash buybacks        (accepted trade-in with payout_method = cash)
= expected cash
```

All five are scoped to the cashier and the shift window, like sales and refunds.
Expenses use their entry time (`created_at`), not `spent_on`: the cash left the
drawer when the cost was recorded, even if the cost belongs to an earlier month.
A KHQR, bank or card expense does not touch the drawer and is not subtracted.
The shift record, the Z-report email and the web shift summary all show the two
cash-out lines.

## Cash flow report

`GET /reports/cash-flow` is the monthly view of the same cash-only idea:

```
cash in  = cash tenders on paid sales
cash out = cash refunds + cash expenses + cash buybacks
net cash = cash in − cash out
```

Cash sales use the day the sale was keyed in (`recorded_at`, falling back to
`paid_at`), so a backdated sale still belongs to the drawer that took the money.
Cash expenses and buybacks use their entry time. KHQR, bank and card settlements
are excluded: they are revenue or cost, but no cash moved. Supplier payments are
not included either, because the API does not track when a purchase order was
paid.

The report returns the four components, totals, a day-by-day series and the same
figures for the preceding period. The web Reports page renders it as a **Cash
flow** card beside profit and loss.

## Consolidated multi-store profit and loss

`GET /reports/consolidated/profit-loss` (owner/manager + `consolidated_reports`)
runs each store's own statement in its own currency and translates the result to
the company base currency:

- revenue uses the exchange rate frozen on each sale, like the consolidated sales
  report;
- cost of goods, warranty claims, supplier credits and write-offs use the rate
  effective on the day the cost belongs to;
- store expenses are converted from the expense's own currency on its `spent_on`
  date;
- company-wide expenses appear once in the company total (with any per-store
  allocation shown only on the store statements) so the total is not inflated.

The report returns per-store rows plus company totals. The web Reports page shows
it in **All stores** mode above the sales-by-store table. A store with no sales
or costs still appears with zeros; a store in a currency with no exchange rate
configured is refused with a clear error rather than silently treated as 1:1.

`GET /reports/consolidated/cash-flow` does the same for the drawer: per store
cash sales, refunds, expenses and buybacks, cash in/out and net cash, plus company
totals in the base currency. Each cash movement is translated at the rate
effective on its own day. Company-wide costs without a store have no drawer and
are excluded. The web shows it beside the consolidated P&L card.

Android and iOS show both statements as **all stores** cards on Reports when the
plan includes `consolidated_reports`: totals in the base currency, then one row
per store with its revenue/expenses and net profit (or cash in/out and net cash).
The API still enforces the owner/manager role, so other roles simply do not see
the cards.

## Vendor bills

`supplier_bills` tracks a supplier invoice and its due date. A bill is a payable:
an open bill issued inside a P&L window is **accrued** as a separate "unpaid
bills" deduction, so the cost lands in the period it belongs to even before it is
paid.

Paying a bill (`POST /supplier-bills/{id}/pay`) creates one posted expense with the
bill's category, tax and vendor, dated on the bill's `issued_on` (not the payment
date), then links it through `expense_id`. The posted expense replaces the
accrual in that period, so the cost is counted once; the expense's entry time is
the payment day, so the cash-flow statement sees the cash leave on `paid_on`. A
partial unique index on `expense_id` makes paying twice impossible, and a paid
bill cannot be edited or voided; voiding an expense is the ledger's correction
path. Only open bills can be edited, voided or paid.

`GET /reports/bills-due?as_of_date&horizon_days` returns the open bills, totals
(open, overdue, due within the horizon), aging buckets (Current, 1-30, 31-60,
61-90, 90+ days) and a per-vendor summary. `GET /supplier-bills` lists all
statuses for the store, filterable by status and vendor/invoice search.

The web page is **Bills** in the workspace sidebar, owner/manager only, and both
Android and iOS expose the same Bills destination: aging summary, status tabs,
record/edit/void and a pay dialog that explains the accrual replacement.

## Profit and loss

`GET /reports/profit-loss` (advanced reports + `expenses.view`):

```
gross sales (paid orders, net of discounts)
+ revenue of orders fully refunded in the window
− refunds issued in the window
= net revenue
− cost of goods sold (frozen line cost, serial cost, then variant/product)
= gross profit
− warranty claims resolved in the window
+ supplier warranty credits received in the window
− stock written off (scrapped units at basis, downward stock adjustments)
= contribution
− posted operating expenses (store + company-wide)
− unpaid supplier bills accrued (open bills issued in the window)
= net profit
```

Cost of goods uses the same precedence as `/reports/margin`; a test pins the two
together so they cannot drift. A fully refunded order leaves the paid set and is
added back to revenue, exactly as the sales summary already does, so it never
subtracts twice.

**Warranty claims** are recognised on `resolved_at` — the day the cost is
incurred — never on the original sale date and never on the day the fault was
reported. A replacement claim's cost defaults to the replacement unit's own
cost; a repair claim carries the repair cost. A **supplier credit** recorded on
the claim (an RMA credit or a free unit) is recognised on the day it was
received: the claim's gross cost stays in its period and the credit offsets
warranty cost in its own, so a late credit never rewrites a closed month.

**Stock written off** counts a serial scrapped (`status = scrapped`) at its book
basis (`cost_price + refurb_cost`, snapshotted on the unit) plus downward manual
adjustments on non-serialised stock, valued at cost. A unit parked as `defective`
or `returned` is *not* a loss: it is still owned and may be repaired and resold.
A returned unit re-enters at zero cost, and repairs on units the shop owns
capitalise into `refurb_cost`, so its resale's cost of goods is the repair only.

The report returns totals, margins, a breakdown by category / vendor / payment
method, a day-or-month series (day for a window up to 62 days, month beyond), and
the same figures for the immediately preceding period. The series and previous
period carry the accrued-bill line the same way.

## Useful reports built on this

1. **Profit & loss** — the statement above, with the previous period alongside.
2. **Expenses** — the register, with posted/pending/draft totals and filters.
3. **Budget vs actual** — the month's plan per category, with variance and overspend.
4. **Where the money went** — category share of spend, inside the P&L card.
5. **Cash flow** — cash in, cash out and net cash by day, with the four components.
6. **Vendor spend** — top payees for the period (returned by the P&L endpoint).
7. **Bills due** — open vendor invoices by aging bucket and vendor.

All of these now exist across the web and mobile clients, including receipt
photo attachments on every client.

## Exports

Two CSV exports hand the same figures to an accountant:

- `GET /reports/profit-loss.csv` — the statement, the expense categories, top
  vendors and the payment-method split. It reuses the P&L computation rather than
  rebuilding it, so the file and the screen cannot disagree.
- `GET /reports/expenses.csv` — one row per expense in the window (date, category,
  store, payee, method, amount, tax, currency, status, reference, note, repeat).
- `GET /reports/consolidated/profit-loss.csv` — the consolidated statement in the
  company base currency with a row per store. The web offers it as
  **Consolidated P&L CSV** in All stores mode.
- `GET /reports/bills-due.csv` — the open-bill aging schedule: summary, buckets, by
  vendor and one line per open bill with days overdue. The web offers it as
  **Export** on the Bills page.
- `GET /reports/consolidated/cash-flow.csv` — the consolidated cash statement in
  the base currency with per-store rows. The web offers it as **Cash flow CSV**
  in All stores mode.
- `GET /reports/expense-budget.csv?month=YYYY-MM` — the month's budget vs actual
  per category with variance, over-budget flags and unallocated spend. The web
  offers it as **CSV** on the Budget vs actual card.

Both are UTF-8 with a byte-order mark so Excel opens accents and riel signs
correctly, and both quote fields containing commas or quotes. The web exposes
them as **P&L CSV** in Reports and **Export** on the Expenses page.

## Client coverage

- **Web** — full ledger: add/edit/void/submit/delete, receipts, recurring bills,
  category management, monthly budgets, vendor bills with aging and payments, and
  the P&L, cash flow and consolidated P&L/cash-flow cards in Reports.
- **Android** — Expenses destination under More → Business: period and status
  filters, summary tiles, add/edit drafts, post, void, delete, recurring bills,
  receipt photo upload/replace/view (picked photos are scaled to 1600px and
  compressed to JPEG before going to `POST /media/assets`, then stored as the
  expense's `receipt_url`), an editable budget-vs-actual card for the current
  month, the P&L, cash flow and consolidated all-stores cards on Reports, and
  the Bills destination (aging, record/edit/void, pay).
- **iOS** — the same destinations, receipt photo upload/replace/view through
  PhotosPicker with the same resize/JPEG compression and relative-media-path
  resolution, editable budget card, P&L, cash flow and consolidated all-stores
  cards, plus Bills with the same list, aging, forms and pay dialog. Category
  management remains web-only for now.
