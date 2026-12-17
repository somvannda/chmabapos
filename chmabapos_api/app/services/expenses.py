"""Operating expenses, recurring bills and the numbers behind profit & loss.

Three ideas shape this module:

* An expense is a *posted* row on the day the cost belongs to (``spent_on``),
  not the day it was typed in. Drafts and rows waiting for approval are
  deliberately excluded from every report.
* A null ``store_id`` is a company-wide cost and is included in each store's
  view. The consolidated report will read the same rows once at company scope.
* Stock is not an expense. Purchase orders buy an asset; the cost enters the
  profit-and-loss statement as cost of goods sold when the unit is sold. This
  module computes that cost with the same precedence as the margin report:
  the frozen line cost, then serial costs, then variant/product fallback.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Expense, ExpenseCategory, Order, OrderItem, Product, ProductVariant, Refund

# The starter chart of accounts. Kept deliberately short: a merchant who needs
# a finer split adds a category, and a long default list only makes the picker
# slower to read. "Stock purchases" is absent on purpose - supplier bills belong
# to a purchase order, and recording them here would double-count cost of goods.
DEFAULT_EXPENSE_CATEGORIES: tuple[str, ...] = (
    "Rent",
    "Salaries & wages",
    "Utilities",
    "Supplies",
    "Transport & fuel",
    "Marketing",
    "Repairs & maintenance",
    "Bank & payment fees",
    "Taxes & licences",
    "Other",
)


async def seed_default_expense_categories(db: AsyncSession, company_id: UUID) -> None:
    """Give a new workspace the starter chart of accounts, once."""
    existing = set(
        (
            await db.execute(select(ExpenseCategory.name).where(ExpenseCategory.company_id == company_id))
        ).scalars().all()
    )
    for name in DEFAULT_EXPENSE_CATEGORIES:
        if name not in existing:
            db.add(ExpenseCategory(company_id=company_id, name=name))


def next_occurrence(day: date, recurrence: str) -> date:
    """The next date a bill repeats on, clamping to the target month's length.

    Monthly rent on the 31st becomes the 28th/30th in shorter months and returns
    to the 31st afterwards; anchoring on the original ``spent_on`` day would make
    that drift permanent, so the caller advances from the previous occurrence.
    """
    if recurrence == "weekly":
        return day + timedelta(days=7)
    months = {"monthly": 1, "quarterly": 3, "yearly": 12}.get(recurrence)
    if not months:
        return day
    index = day.month - 1 + months
    year = day.year + index // 12
    month = index % 12 + 1
    # Clamp the day to the target month by walking back from the 1st of the next
    # month, which works for every month length without importing a calendar.
    return date(year, month, 1) + timedelta(days=min(day.day, _days_in_month(year, month)) - 1)


def _days_in_month(year: int, month: int) -> int:
    first_next = date(year + (month == 12), (month % 12) + 1, 1)
    return (first_next - timedelta(days=1)).day


async def run_recurring_expenses(db: AsyncSession, today: date | None = None) -> dict:
    """Post every recurring bill that is due, then advance its schedule.

    Idempotent: the unique index on ``(source_expense_id, spent_on)`` means a
    second run (or a second API worker) inserts nothing. Generated rows are
    posted directly because the template was approved when it was created; they
    still land in the audit log with the source id.
    """
    today = today or datetime.now(timezone.utc).date()
    sources = (
        await db.execute(
            select(Expense).where(
                Expense.recurrence != "none",
                Expense.next_due_on.is_not(None),
                Expense.next_due_on <= today,
                Expense.status == "posted",
                Expense.source_expense_id.is_(None),
            )
        )
    ).scalars().all()
    created = 0
    advanced = 0
    for source in sources:
        due = source.next_due_on
        if due is None:
            continue
        if source.recurrence_end_on is not None and due > source.recurrence_end_on:
            source.next_due_on = None
            advanced += 1
            continue
        values = {
            "company_id": source.company_id,
            "store_id": source.store_id,
            "allocations": source.allocations,
            "category_id": source.category_id,
            "spent_on": due,
            "amount": source.amount,
            "tax_amount": source.tax_amount,
            "currency_code": source.currency_code,
            "payee": source.payee,
            "payment_method": source.payment_method,
            "reference": source.reference,
            "note": source.note,
            "status": "posted",
            "recurrence": "none",
            "created_by": source.created_by,
            "source_expense_id": source.id,
        }
        statement = pg_insert(Expense).values(**values).on_conflict_do_nothing(
            index_elements=["source_expense_id", "spent_on"],
            index_where=Expense.source_expense_id.is_not(None),
        )
        result = await db.execute(statement)
        created += result.rowcount or 0
        following = next_occurrence(due, source.recurrence)
        source.next_due_on = None if (source.recurrence_end_on is not None and following > source.recurrence_end_on) else following
        advanced += 1
    await db.commit()
    return {"sources": len(sources), "created": created, "advanced": advanced}


@dataclass
class SaleRow:
    at: datetime
    revenue: Decimal
    cost: Decimal
    # Carried for the consolidated report: the sale's own currency and the frozen
    # rate booked on the order. The store-level P&L ignores both.
    currency_code: str | None = None
    base_rate: Decimal | None = None


@dataclass
class RefundEvent:
    at: datetime
    amount: Decimal
    currency_code: str | None = None
    base_rate: Decimal | None = None


@dataclass
class PeriodFigures:
    gross_sales: Decimal
    refunded_revenue: Decimal
    refunds: Decimal
    cost_of_goods: Decimal
    sales: list[SaleRow]
    refund_events: list[RefundEvent]
    refunded_orders: list[RefundEvent]

    @property
    def net_revenue(self) -> Decimal:
        return self.gross_sales + self.refunded_revenue - self.refunds


async def period_figures(db: AsyncSession, store, start_at: datetime, end_at: datetime) -> PeriodFigures:
    """Sales, refunds and cost of goods for one store window.

    The revenue side mirrors ``/reports/summary`` exactly, including the
    add-back for orders that left the paid set because they were fully
    refunded. Cost stays on the paid orders only, matching the margin report:
    a fully refunded order is not a cost of goods sold in this period.
    """
    orders = (
        await db.execute(
            select(Order)
            .where(
                Order.store_id == store.id,
                Order.status == "paid",
                func.coalesce(Order.paid_at, Order.created_at) >= start_at,
                func.coalesce(Order.paid_at, Order.created_at) < end_at,
            )
            .options(selectinload(Order.items))
        )
    ).scalars().unique().all()

    product_ids = {item.product_id for order in orders for item in order.items}
    variant_ids = {item.variant_id for order in orders for item in order.items if item.variant_id}
    product_costs = (
        {pid: cost for pid, cost in (await db.execute(select(Product.id, Product.cost_price).where(Product.id.in_(product_ids)))).all()}
        if product_ids
        else {}
    )
    variant_costs = (
        {vid: cost for vid, cost in (await db.execute(select(ProductVariant.id, ProductVariant.cost_price).where(ProductVariant.id.in_(variant_ids)))).all()}
        if variant_ids
        else {}
    )

    def item_cost(item: OrderItem) -> Decimal:
        if item.cost_price is not None:
            return item.cost_price * item.quantity
        serial_costs = [Decimal(serial.cost_price or 0) + Decimal(serial.refurb_cost or 0) for serial in (item.serials or []) if serial.cost_price is not None or serial.refurb_cost is not None]
        if serial_costs and len(serial_costs) == len(item.serials or []):
            return sum(serial_costs, Decimal("0"))
        unit_cost = variant_costs.get(item.variant_id) if item.variant_id else None
        if unit_cost is None:
            unit_cost = product_costs.get(item.product_id)
        return (unit_cost or Decimal("0")) * item.quantity

    sales: list[SaleRow] = []
    gross_sales = Decimal("0.00")
    cost_of_goods = Decimal("0.00")
    for order in orders:
        cost = sum((item_cost(item) for item in order.items), Decimal("0.00"))
        at = order.paid_at or order.created_at
        sales.append(SaleRow(at=at, revenue=order.total, cost=cost, currency_code=order.currency_code, base_rate=order.company_base_rate))
        gross_sales += order.total
        cost_of_goods += cost

    refunded_rows = (
        await db.execute(
            select(func.coalesce(Order.paid_at, Order.created_at), Order.total, Order.currency_code, Order.company_base_rate).where(
                Order.store_id == store.id,
                Order.status == "refunded",
                func.coalesce(Order.paid_at, Order.created_at) >= start_at,
                func.coalesce(Order.paid_at, Order.created_at) < end_at,
            )
        )
    ).all()
    refunded_orders = [RefundEvent(at=row[0], amount=row[1], currency_code=row[2], base_rate=row[3]) for row in refunded_rows]

    refund_rows = (
        await db.execute(
            select(Refund.created_at, Refund.total, Refund.currency_code).where(
                Refund.store_id == store.id,
                Refund.created_at >= start_at,
                Refund.created_at < end_at,
            )
        )
    ).all()
    refund_events = [RefundEvent(at=row[0], amount=row[1], currency_code=row[2]) for row in refund_rows]

    return PeriodFigures(
        gross_sales=gross_sales,
        refunded_revenue=sum((row.amount for row in refunded_orders), Decimal("0.00")),
        refunds=sum((row.amount for row in refund_events), Decimal("0.00")),
        cost_of_goods=cost_of_goods,
        sales=sales,
        refund_events=refund_events,
        refunded_orders=refunded_orders,
    )


def expense_scope(company_id: UUID, store_id: UUID):
    """A store's own costs plus the company-wide ones it shares."""
    return (
        Expense.company_id == company_id,
        or_(Expense.store_id == store_id, Expense.store_id.is_(None)),
    )


async def posted_expenses(db: AsyncSession, company_id: UUID, store_id: UUID, start_on: date, end_on: date) -> list[Expense]:
    return list(
        (
            await db.execute(
                select(Expense)
                .where(*expense_scope(company_id, store_id), Expense.status == "posted", Expense.spent_on >= start_on, Expense.spent_on <= end_on)
                .order_by(Expense.spent_on, Expense.created_at)
            )
        ).scalars().all()
    )


def expense_share_for_store(expense: Expense, store_id: UUID) -> Decimal:
    """What one store's statement should deduct for this expense.

    A store's own expense counts in full. A company-wide expense with
    ``allocations`` counts only at this store's percentage (zero when it is not
    listed); without allocations it keeps the legacy shared behaviour and counts
    in every store in full.
    """
    allocations = expense.allocations if isinstance(expense.allocations, list) else []
    if expense.store_id is None and allocations:
        for row in allocations:
            if isinstance(row, dict) and str(row.get("store_id")) == str(store_id):
                percent = Decimal(str(row.get("percent") or "0"))
                return (expense.amount * percent / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return Decimal("0.00")
    return expense.amount


async def posted_expense_shares(db: AsyncSession, company_id: UUID, store_id: UUID, start_on: date, end_on: date) -> list[tuple[Expense, Decimal]]:
    rows = await posted_expenses(db, company_id, store_id, start_on, end_on)
    return [(row, expense_share_for_store(row, store_id)) for row in rows]
