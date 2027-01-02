from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.analytics import emit
from app.billing import grace_deadline, load_entitlement
from app.config import settings
from app.timeutil import add_months
from app.models import Company, Customer, ExchangeRate, InventoryBalance, Order, OrderItem, Payment, Plan, Product, ProductBatch, ProductSerial, ProductVariant, RepairOrder, RepairOrderEvent, SerialServiceTicket, StockMovement, Store, Subscription, VariantInventoryBalance
from app.services.activity import record_activity
from app.services.pricing import cycle_months
from app.services.sale_emails import queue_repair_collected, queue_sale_emails

logger = logging.getLogger(__name__)


async def weighted_average_cost(db: AsyncSession, store_id: UUID, product_id: UUID, variant_id: UUID | None) -> Decimal | None:
    """Average per-unit cost of costed inflows for a store product/variant.

    Only positive-quantity movements that carry a ``unit_cost`` count, so sales
    and uncosted adjustments do not distort the basis. Returns ``None`` when no
    costed receipt exists yet, letting callers fall back to catalog cost.
    """
    conditions = [
        StockMovement.store_id == store_id,
        StockMovement.product_id == product_id,
        StockMovement.quantity > 0,
        StockMovement.unit_cost.is_not(None),
    ]
    if variant_id:
        conditions.append(StockMovement.variant_id == variant_id)
    else:
        conditions.append(StockMovement.variant_id.is_(None))
    total_quantity, total_cost = (await db.execute(select(func.sum(StockMovement.quantity), func.sum(StockMovement.quantity * StockMovement.unit_cost)).where(*conditions))).one()
    if total_quantity and total_quantity > 0 and total_cost is not None:
        return (Decimal(total_cost) / Decimal(total_quantity)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return None


@dataclass(frozen=True)
class InventoryCostInputs:
    """Cost layers needed to value every stocked row in one inventory read.

    Serial units carry their own receipt cost (plus capitalised refurbishment);
    non-serial stock uses FIFO/FEFO batches when the store picks that method and
    the batches cover the balance, otherwise the weighted average of costed
    receipts. Catalog cost is the final fallback for legacy stock with no
    recorded receipt cost.
    """

    serial_units: dict[tuple[UUID, UUID | None], Decimal]
    serial_known_cost: dict[tuple[UUID, UUID | None], Decimal]
    serial_missing_units: dict[tuple[UUID, UUID | None], Decimal]
    receipt_average: dict[tuple[UUID, UUID | None], Decimal]
    batch_quantity: dict[tuple[UUID, UUID | None], Decimal]
    batch_costed_quantity: dict[tuple[UUID, UUID | None], Decimal]
    batch_cost: dict[tuple[UUID, UUID | None], Decimal]

    def resolve(
        self,
        key: tuple[UUID, UUID | None],
        *,
        on_hand: Decimal,
        catalog_cost: Decimal | None,
        track_serials: bool,
        costing_method: str,
    ) -> tuple[Decimal | None, Decimal | None]:
        """Return ``(unit_cost, stock_cost)`` for a product or variant row."""
        quantity = Decimal(str(on_hand or 0))
        if quantity <= 0:
            unit = Decimal(catalog_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if catalog_cost is not None else None
            return unit, Decimal("0.00")

        if track_serials:
            known_cost = self.serial_known_cost.get(key, Decimal("0"))
            counted = self.serial_units.get(key, Decimal("0"))
            missing = self.serial_missing_units.get(key, Decimal("0")) + max(quantity - counted, Decimal("0"))
            if missing > 0:
                if catalog_cost is None:
                    return None, None
                known_cost += Decimal(catalog_cost) * missing
            total = known_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            unit = (total / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            return unit, total

        if costing_method in ("fifo", "fefo"):
            batch_qty = self.batch_quantity.get(key, Decimal("0"))
            costed_qty = self.batch_costed_quantity.get(key, Decimal("0"))
            if batch_qty == quantity and costed_qty == quantity:
                total = self.batch_cost.get(key, Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                unit = (total / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                return unit, total

        average = self.receipt_average.get(key)
        if average is not None:
            total = (average * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        elif catalog_cost is not None:
            total = (Decimal(catalog_cost) * quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        else:
            return None, None
        unit = (total / quantity).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return unit, total


async def load_inventory_cost_inputs(
    db: AsyncSession,
    *,
    company_id: UUID,
    store_id: UUID,
    product_ids: Sequence[UUID] | None,
    costing_method: str = "wac",
) -> InventoryCostInputs:
    """Load receipt, serial and batch cost layers for inventory valuation.

    ``product_ids`` scopes the three grouped queries to the inventory page so a
    large catalogue does not read every serial/movement row; pass ``None`` only
    when the caller already limited the company's rows another way.
    """
    if product_ids is not None and len(product_ids) == 0:
        return InventoryCostInputs({}, {}, {}, {}, {}, {}, {})

    serial_stmt = (
        select(
            ProductSerial.product_id,
            ProductSerial.variant_id,
            func.count(ProductSerial.id),
            func.coalesce(func.sum(func.coalesce(ProductSerial.cost_price, 0) + func.coalesce(ProductSerial.refurb_cost, 0)), 0),
            func.coalesce(
                func.sum(case((and_(ProductSerial.cost_price.is_(None), ProductSerial.refurb_cost.is_(None)), 1), else_=0)),
                0,
            ),
        )
        .join(Product, Product.id == ProductSerial.product_id)
        .where(
            Product.company_id == company_id,
            ProductSerial.status == "in_stock",
            or_(ProductSerial.store_id == store_id, ProductSerial.store_id.is_(None)),
        )
        .group_by(ProductSerial.product_id, ProductSerial.variant_id)
    )
    receipt_stmt = (
        select(
            StockMovement.product_id,
            StockMovement.variant_id,
            func.sum(StockMovement.quantity),
            func.sum(StockMovement.quantity * StockMovement.unit_cost),
        )
        .join(Product, Product.id == StockMovement.product_id)
        .where(
            Product.company_id == company_id,
            StockMovement.store_id == store_id,
            StockMovement.quantity > 0,
            StockMovement.unit_cost.is_not(None),
        )
        .group_by(StockMovement.product_id, StockMovement.variant_id)
    )
    batch_stmt = (
        select(
            ProductBatch.product_id,
            ProductBatch.variant_id,
            func.sum(ProductBatch.quantity_on_hand),
            func.coalesce(func.sum(case((ProductBatch.cost_price.is_not(None), ProductBatch.quantity_on_hand), else_=0)), 0),
            func.coalesce(
                func.sum(case((ProductBatch.cost_price.is_not(None), ProductBatch.quantity_on_hand * ProductBatch.cost_price), else_=0)),
                0,
            ),
        )
        .where(
            ProductBatch.company_id == company_id,
            ProductBatch.store_id == store_id,
            ProductBatch.quantity_on_hand > 0,
        )
        .group_by(ProductBatch.product_id, ProductBatch.variant_id)
    )
    if product_ids is not None:
        serial_stmt = serial_stmt.where(ProductSerial.product_id.in_(product_ids))
        receipt_stmt = receipt_stmt.where(StockMovement.product_id.in_(product_ids))
        batch_stmt = batch_stmt.where(ProductBatch.product_id.in_(product_ids))

    serial_units: dict[tuple[UUID, UUID | None], Decimal] = {}
    serial_known_cost: dict[tuple[UUID, UUID | None], Decimal] = {}
    serial_missing_units: dict[tuple[UUID, UUID | None], Decimal] = {}
    for product_id, variant_id, units, known_cost, missing in (await db.execute(serial_stmt)).all():
        key = (product_id, variant_id)
        serial_units[key] = Decimal(units)
        serial_known_cost[key] = Decimal(known_cost)
        serial_missing_units[key] = Decimal(missing)

    receipt_average: dict[tuple[UUID, UUID | None], Decimal] = {}
    for product_id, variant_id, total_quantity, total_cost in (await db.execute(receipt_stmt)).all():
        if total_quantity and Decimal(total_quantity) > 0 and total_cost is not None:
            receipt_average[(product_id, variant_id)] = (Decimal(total_cost) / Decimal(total_quantity)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    batch_quantity: dict[tuple[UUID, UUID | None], Decimal] = {}
    batch_costed_quantity: dict[tuple[UUID, UUID | None], Decimal] = {}
    batch_cost: dict[tuple[UUID, UUID | None], Decimal] = {}
    if costing_method in ("fifo", "fefo"):
        for product_id, variant_id, quantity, costed_quantity, cost_value in (await db.execute(batch_stmt)).all():
            key = (product_id, variant_id)
            batch_quantity[key] = Decimal(quantity)
            batch_costed_quantity[key] = Decimal(costed_quantity)
            batch_cost[key] = Decimal(cost_value)

    return InventoryCostInputs(
        serial_units=serial_units,
        serial_known_cost=serial_known_cost,
        serial_missing_units=serial_missing_units,
        receipt_average=receipt_average,
        batch_quantity=batch_quantity,
        batch_costed_quantity=batch_costed_quantity,
        batch_cost=batch_cost,
    )


def _batch_ordering(method: str):
    if method == "fifo":
        return (ProductBatch.created_at,)
    return (ProductBatch.expiry_date.asc().nulls_last(), ProductBatch.created_at)


async def received_lot_selling_prices(
    db: AsyncSession,
    *,
    store_id: UUID,
    product_ids: Sequence[UUID],
    costing_method: str = "wac",
) -> tuple[dict[UUID, Decimal | None], dict[UUID, Decimal | None]]:
    """Next received-lot selling price override per product and per variant.

    The first in-stock batch in the store's rotation order is the one the next
    sale draws from, so its override is the price the POS must show. A batch
    without an override maps to ``None`` (the catalog price applies) even when a
    later batch has one; once the first lot is consumed the next one takes over.
    """
    product_prices: dict[UUID, Decimal | None] = {}
    variant_prices: dict[UUID, Decimal | None] = {}
    if not product_ids:
        return product_prices, variant_prices
    batches = (
        await db.execute(
            select(ProductBatch)
            .where(
                ProductBatch.store_id == store_id,
                ProductBatch.product_id.in_(product_ids),
                ProductBatch.quantity_on_hand > 0,
            )
            .order_by(*_batch_ordering(costing_method))
        )
    ).scalars().all()
    for batch in batches:
        if batch.variant_id is not None:
            if batch.variant_id not in variant_prices:
                variant_prices[batch.variant_id] = batch.selling_price
        elif batch.product_id not in product_prices:
            product_prices[batch.product_id] = batch.selling_price
    return product_prices, variant_prices


async def next_received_lot_selling_price(
    db: AsyncSession,
    *,
    store_id: UUID,
    product_id: UUID,
    variant_id: UUID | None,
    costing_method: str = "wac",
) -> Decimal | None:
    """Selling price override from the next in-stock received lot, if any."""
    conditions = [
        ProductBatch.store_id == store_id,
        ProductBatch.product_id == product_id,
        ProductBatch.quantity_on_hand > 0,
    ]
    if variant_id is None:
        conditions.append(ProductBatch.variant_id.is_(None))
    else:
        conditions.append(ProductBatch.variant_id == variant_id)
    batch = (
        await db.execute(select(ProductBatch).where(*conditions).order_by(*_batch_ordering(costing_method)).limit(1))
    ).scalars().first()
    return batch.selling_price if batch is not None else None


async def stock_unit_cost_with_source(db: AsyncSession, *, company_id: UUID, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, costing_method: str = "wac") -> tuple[Decimal | None, str | None]:
    """Best-known per-unit cost for a non-serial stock draw and where it came from.

    Mirrors the costing basis a sale line gets at fulfillment: FIFO/FEFO batch
    layers first, then the weighted average of costed inflows, then the variant
    or product catalog cost. ``(None, None)`` means the cost is unknown.
    """
    if costing_method in ("fifo", "fefo"):
        batch_cost = await _batch_unit_cost(db, company_id, store_id, product_id, variant_id, quantity, costing_method)
        if batch_cost is not None:
            return batch_cost, "batch"
    average = await weighted_average_cost(db, store_id, product_id, variant_id)
    if average is not None:
        return average, "weighted_average"
    if variant_id:
        variant_cost = await db.scalar(select(ProductVariant.cost_price).where(ProductVariant.id == variant_id))
        if variant_cost is not None:
            return variant_cost, "variant"
    product_cost = await db.scalar(select(Product.cost_price).where(Product.id == product_id))
    if product_cost is not None:
        return product_cost, "product"
    return None, None


async def stock_unit_cost(db: AsyncSession, *, company_id: UUID, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, costing_method: str = "wac") -> Decimal | None:
    """Best-known per-unit cost for a non-serial stock draw.

    Mirrors the costing basis a sale line gets at fulfillment: FIFO/FEFO batch
    layers first, then the weighted average of costed inflows, then the variant
    or product catalog cost. ``None`` means the cost is unknown.
    """
    cost, _source = await stock_unit_cost_with_source(
        db,
        company_id=company_id,
        store_id=store_id,
        product_id=product_id,
        variant_id=variant_id,
        quantity=quantity,
        costing_method=costing_method,
    )
    return cost


async def consume_inventory_batches(db: AsyncSession, *, company_id: UUID, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, costing_method: str = "wac") -> None:
    """Draw a consumed quantity from the product's batch layers in rotation order."""
    remaining = Decimal(quantity)
    if remaining <= 0:
        return
    batches = (
        await db.execute(
            select(ProductBatch)
            .where(
                ProductBatch.company_id == company_id,
                ProductBatch.product_id == product_id,
                ProductBatch.variant_id == variant_id,
                ProductBatch.store_id == store_id,
                ProductBatch.quantity_on_hand > 0,
            )
            .order_by(*_batch_ordering(costing_method))
        )
    ).scalars().all()
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity_on_hand, remaining)
        batch.quantity_on_hand -= take
        remaining -= take


async def _batch_unit_cost(db: AsyncSession, company_id: UUID, store_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, method: str) -> Decimal | None:
    """Weighted per-unit cost drawn from batches in the costing-method order.

    FIFO takes the oldest-received batch first (``created_at``), FEFO takes the
    soonest-expiring batch first (``expiry_date``). Each consumed layer
    contributes its own ``cost_price`` to the average; layers without a cost are
    skipped. Returns ``None`` when no costed batch covers any of the quantity.
    """
    conditions = [
        ProductBatch.company_id == company_id,
        ProductBatch.product_id == product_id,
        ProductBatch.store_id == store_id,
        ProductBatch.quantity_on_hand > 0,
    ]
    if variant_id:
        conditions.append(ProductBatch.variant_id == variant_id)
    else:
        conditions.append(ProductBatch.variant_id.is_(None))
    batches = (await db.execute(select(ProductBatch).where(*conditions).order_by(*_batch_ordering(method)))).scalars().all()
    remaining = Decimal(quantity)
    covered_cost = Decimal("0")
    covered_qty = Decimal("0")
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity_on_hand, remaining)
        if batch.cost_price is not None:
            covered_cost += Decimal(batch.cost_price) * take
            covered_qty += take
        remaining -= take
    if covered_qty > 0:
        return (covered_cost / covered_qty).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return None


async def resolve_order_item_unit_cost(db: AsyncSession, order: Order, item: OrderItem, store: Store) -> Decimal | None:
    """Best-known per-unit cost for an order line at fulfillment time.

    Serial units carry their own receipt cost regardless of the store's costing
    method. Otherwise the store's ``costing_method`` picks the basis: WAC uses
    the weighted average of costed stock movements; FIFO/FEFO price the line
    from the matching batch layers and fall back to WAC, then the variant or
    product catalog cost. ``None`` means "unknown".
    """
    serials = list(item.serials or [])
    if serials and item.quantity:
        # A serialized line is costed from the units themselves. A unit without a
        # receipt cost falls back to its own variant/product cost - never to a
        # pooled stock layer, which may belong to a different unit (for example a
        # cheap trade-in) and would overstate the margin on this sale.
        # A unit's basis is its receipt cost plus anything capitalised into it
        # (refurbishment of a returned unit). A returned unit re-enters at zero
        # cost, so only the repair is recovered on its resale.
        known_costs = [Decimal(serial.cost_price or 0) + Decimal(serial.refurb_cost or 0) for serial in serials if serial.cost_price is not None or serial.refurb_cost is not None]
        missing = len(serials) - len(known_costs)
        total = sum(known_costs, Decimal("0"))
        if missing:
            fallback: Decimal | None = None
            if item.variant_id:
                fallback = await db.scalar(select(ProductVariant.cost_price).where(ProductVariant.id == item.variant_id))
            if fallback is None:
                fallback = await db.scalar(select(Product.cost_price).where(Product.id == item.product_id))
            if fallback is None:
                return None
            total += Decimal(fallback) * missing
        return (total / Decimal(item.quantity)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    method = store.costing_method
    if method in ("fifo", "fefo"):
        batch_cost = await _batch_unit_cost(db, store.company_id, order.store_id, item.product_id, item.variant_id, item.quantity, method)
        if batch_cost is not None:
            return batch_cost
    average = await weighted_average_cost(db, order.store_id, item.product_id, item.variant_id)
    if average is not None:
        return average
    if item.variant_id:
        variant_cost = await db.scalar(select(ProductVariant.cost_price).where(ProductVariant.id == item.variant_id))
        if variant_cost is not None:
            return variant_cost
    return await db.scalar(select(Product.cost_price).where(Product.id == item.product_id))


async def _component_unit_cost(db: AsyncSession, store_id: UUID, product_id: UUID, variant_id: UUID | None) -> Decimal | None:
    """Best-known per-unit cost for a single combo component."""
    average = await weighted_average_cost(db, store_id, product_id, variant_id)
    if average is not None:
        return average
    if variant_id:
        variant_cost = await db.scalar(select(ProductVariant.cost_price).where(ProductVariant.id == variant_id))
        if variant_cost is not None:
            return variant_cost
    return await db.scalar(select(Product.cost_price).where(Product.id == product_id))


async def resolve_combo_unit_cost(db: AsyncSession, order: Order, item: OrderItem) -> Decimal | None:
    """Per-combo cost basis: the summed cost of its components at fulfilment.

    ``None`` means every component's cost is unknown; the margin report then
    treats the line cost as unresolved rather than zero.
    """
    total = Decimal("0")
    known = False
    for component in (item.combo_components or []):
        product_id = UUID(component["product_id"])
        variant_id = UUID(component["variant_id"]) if component.get("variant_id") else None
        quantity = Decimal(str(component.get("quantity", "1")))
        cost = await _component_unit_cost(db, order.store_id, product_id, variant_id)
        if cost is not None:
            known = True
            total += cost * quantity
    if not known:
        return None
    return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _deplete_component(db: AsyncSession, order: Order, company_id: UUID, product_id: UUID, variant_id: UUID | None, quantity: Decimal, *, costing_method: str = "wac", deplete_balance: bool = True) -> None:
    """Draw one combo component down: balance, movement, then batches.

    ``deplete_balance=False`` is used for a reservation whose stock was already
    held at deposit time: the shelf balance must not be reduced twice, but the
    batch consumption still happens at collection so the chosen costing method
    tracks the sale. Batches are consumed in FIFO/FEFO order per the store's
    costing method; WAC falls back to FEFO for the physical rotation.
    """
    if deplete_balance:
        if variant_id:
            balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == order.store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
        else:
            balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == product_id).with_for_update())).scalar_one_or_none()
        if not balance or balance.on_hand < quantity:
            name = await db.scalar(select(Product.name).where(Product.id == product_id))
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {name}")
        balance.on_hand -= quantity
        db.add(StockMovement(store_id=order.store_id, product_id=product_id, variant_id=variant_id, quantity=-quantity, movement_type="sale", reason="combo_sale", reference_id=order.order_number, created_by=order.created_by))
    remaining = quantity
    batches = (
        await db.execute(
            select(ProductBatch)
            .where(
                ProductBatch.company_id == company_id,
                ProductBatch.product_id == product_id,
                ProductBatch.variant_id == variant_id,
                ProductBatch.store_id == order.store_id,
                ProductBatch.quantity_on_hand > 0,
            )
            .order_by(*_batch_ordering(costing_method))
        )
    ).scalars().all()
    for batch in batches:
        if remaining <= 0:
            break
        take = min(batch.quantity_on_hand, remaining)
        batch.quantity_on_hand -= take
        remaining -= take


async def deplete_combo_components(db: AsyncSession, order: Order, item: OrderItem, store: Store, *, deplete_balance: bool = True) -> None:
    """A combo is logical: its components carry the stock (docs/combos-plan.md)."""
    for component in (item.combo_components or []):
        product_id = UUID(component["product_id"])
        variant_id = UUID(component["variant_id"]) if component.get("variant_id") else None
        quantity = Decimal(str(component.get("quantity", "1"))) * item.quantity
        await _deplete_component(db, order, store.company_id, product_id, variant_id, quantity, costing_method=store.costing_method, deplete_balance=deplete_balance)


async def _hold_component(db: AsyncSession, order: Order, product_id: UUID, variant_id: UUID | None, quantity: Decimal) -> None:
    """Draw a reservation line off the shelf without recording it as a sale."""
    if variant_id:
        balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == order.store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
    else:
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == product_id).with_for_update())).scalar_one_or_none()
    if not balance or balance.on_hand < quantity:
        name = await db.scalar(select(Product.name).where(Product.id == product_id))
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {name}")
    balance.on_hand -= quantity
    db.add(StockMovement(store_id=order.store_id, product_id=product_id, variant_id=variant_id, quantity=-quantity, movement_type="reservation", reason="reservation_hold", reference_id=order.order_number, created_by=order.created_by))


async def hold_order_stock(db: AsyncSession, order: Order) -> None:
    """Reserve inventory for a deposit order so it cannot be sold twice.

    Balance is reduced now; batches are left untouched and consumed when the
    reservation is collected. Modifier ingredients are not held because they are
    only consumed when the item is actually made.
    """
    for item in order.items:
        if item.combo_components:
            for component in item.combo_components:
                product_id = UUID(component["product_id"])
                variant_id = UUID(component["variant_id"]) if component.get("variant_id") else None
                quantity = Decimal(str(component.get("quantity", "1"))) * item.quantity
                await _hold_component(db, order, product_id, variant_id, quantity)
            continue
        await _hold_component(db, order, item.product_id, item.variant_id, item.quantity)


async def _release_component(db: AsyncSession, order: Order, product_id: UUID, variant_id: UUID | None, quantity: Decimal, reason: str) -> None:
    """Return a held reservation line to the shelf."""
    if variant_id:
        balance = (await db.execute(select(VariantInventoryBalance).where(VariantInventoryBalance.store_id == order.store_id, VariantInventoryBalance.variant_id == variant_id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = VariantInventoryBalance(store_id=order.store_id, variant_id=variant_id, on_hand=Decimal("0"), reorder_point=10)
            db.add(balance)
            await db.flush()
    else:
        balance = (await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == product_id).with_for_update())).scalar_one_or_none()
        if not balance:
            balance = InventoryBalance(store_id=order.store_id, product_id=product_id, on_hand=Decimal("0"), reorder_point=10)
            db.add(balance)
            await db.flush()
    balance.on_hand += quantity
    db.add(StockMovement(store_id=order.store_id, product_id=product_id, variant_id=variant_id, quantity=quantity, movement_type="reservation_release", reason=reason, reference_id=order.order_number, created_by=order.created_by))


async def release_order_stock(db: AsyncSession, order: Order, reason: str) -> None:
    """Undo ``hold_order_stock`` when a reservation is cancelled or expires."""
    for item in order.items:
        if item.combo_components:
            for component in item.combo_components:
                product_id = UUID(component["product_id"])
                variant_id = UUID(component["variant_id"]) if component.get("variant_id") else None
                quantity = Decimal(str(component.get("quantity", "1"))) * item.quantity
                await _release_component(db, order, product_id, variant_id, quantity, reason)
            continue
        await _release_component(db, order, item.product_id, item.variant_id, item.quantity, reason)
    item_ids = [item.id for item in (order.items or [])]
    if not item_ids:
        return
    serials = (await db.execute(select(ProductSerial).where(ProductSerial.order_item_id.in_(item_ids), ProductSerial.status == "reserved"))).scalars().all()
    for serial in serials:
        serial.status = "in_stock"
        serial.order_item_id = None


@dataclass
class TransactionUsage:
    """A company's transaction count and the exact window that enforces it."""

    plan: Plan
    subscription: Subscription
    used: int
    limit: int
    period_start: datetime
    period_end: datetime | None
    billing_cycle: str


async def transaction_usage(db: AsyncSession, company_id: UUID) -> TransactionUsage:
    """Resolve the effective plan and count paid sales in its quota window.

    Two kinds of window exist:

    * **Paid plans** count inside the prepaid period, ending at the
      subscription's grace deadline rather than ``ends_at``: a plan stays in
      force through the grace window, so sales taken during grace must still
      count against the same quota. ``Plan.transaction_limit`` is a *monthly*
      rate, so the allowance for the period is that rate times the number of
      months the cycle covers.
    * **Free** has no prepaid period, so it uses a rolling calendar month. A
      lifetime cap would silently brick a workspace at its first limit, and the
      pricing copy promises a per-month allowance.
    """
    ent = await load_entitlement(db, company_id)
    subscription = ent.subscription
    if not subscription:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=ent.denied_reason(action="complete sales"))
    plan = ent.plan
    window_end = grace_deadline(subscription)
    if window_end is None:
        now = datetime.now(timezone.utc)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        # Never count sales from before the workspace existed, even in the
        # opening month.
        window_start = max(month_start, _naive_to_utc(subscription.starts_at))
        cutoff = now
        months = 1
        period_end = _next_month_start(month_start)
    else:
        window_start = _naive_to_utc(subscription.starts_at)
        cutoff = window_end
        months = cycle_months(subscription.billing_cycle)
        period_end = window_end
    transaction_count = await db.scalar(
        select(func.count(Order.id))
        .join(Store, Store.id == Order.store_id)
        .where(
            Store.company_id == company_id,
            Order.status == "paid",
            Order.created_at >= window_start,
            Order.created_at < cutoff,
        )
    )
    return TransactionUsage(
        plan=plan,
        subscription=subscription,
        used=int(transaction_count or 0),
        limit=int(plan.transaction_limit) * months,
        period_start=window_start,
        period_end=period_end,
        billing_cycle=subscription.billing_cycle,
    )


def _naive_to_utc(value: datetime) -> datetime:
    """Treat a naive timestamp (e.g. SQLite rows) as UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _next_month_start(month_start: datetime) -> datetime:
    if month_start.month == 12:
        return month_start.replace(year=month_start.year + 1, month=1)
    return month_start.replace(month=month_start.month + 1)



async def ensure_transaction_available(db: AsyncSession, company_id: UUID) -> None:
    """Apply the effective plan's status and transaction quota before a sale is accepted."""
    usage = await transaction_usage(db, company_id)
    if usage.used >= usage.limit:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"{usage.plan.name} plan transaction limit reached",
        )


def order_payment_method_label(order: Order) -> str:
    """The tender(s) that paid a sale, for the activation funnel.

    ``mixed`` is its own honest value: a split cash + KHQR sale is not a cash
    sale, and reporting it as one would flatter the KHQR numbers.
    """
    methods = [str(tender.method) for tender in (order.tenders or []) if getattr(tender, "kind", None) == "payment" and getattr(tender, "method", None)]
    if not methods:
        methods = [str(payment.provider) for payment in (order.payments or []) if getattr(payment, "provider", None) and payment.provider not in {"manual"}]
    unique = sorted(set(methods))
    if not unique:
        return "unknown"
    if len(unique) == 1:
        return unique[0][:40]
    return "mixed"


def order_item_count(order: Order) -> int:
    """Units sold, falling back to line count when the quantities are fractional."""
    try:
        units = int(sum((item.quantity or 0) for item in (order.items or [])) or 0)
    except (TypeError, ValueError):
        units = 0
    return units or len(order.items or [])


def order_total_bucket(total: Decimal | None) -> str:
    """A coarse order-value band. The currency travels with it, so a KHR sale
    is never read as a USD one."""
    try:
        amount = Decimal(str(total if total is not None else 0))
    except (TypeError, ValueError, ArithmeticError):
        return "unknown"
    if amount < 10:
        return "0-10"
    if amount < 50:
        return "10-50"
    if amount < 200:
        return "50-200"
    return "200+"


async def complete_order(db: AsyncSession, order_id: UUID, approved_at: datetime | None = None, completed_at_override: datetime | None = None) -> Order:
    result = await db.execute(
        select(Order)
        .where(Order.id == order_id)
        .options(selectinload(Order.items), selectinload(Order.payments), selectinload(Order.tenders), selectinload(Order.customer), selectinload(Order.refunds))
        .with_for_update()
    )
    order = result.scalar_one_or_none()
    if not order:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    # A second settlement path (till poll and webhook arriving together) can
    # already have this order in its identity map as payment_pending. The row
    # lock is not enough if SQLAlchemy returns that stale copy: it would draw
    # the stock a second time. Read the locked row's status as a scalar, which
    # bypasses the identity map, without refreshing the money columns (their
    # Numeric(12,2) scale must not become a KHR total with cents).
    fresh_status, fresh_paid_at = (await db.execute(select(Order.status, Order.paid_at).where(Order.id == order_id))).one()
    if fresh_status == "paid":
        order.status = "paid"
        order.paid_at = fresh_paid_at
        return order
    if order.status == "paid":
        return order
    store_result = await db.execute(select(Store).where(Store.id == order.store_id))
    store = store_result.scalar_one_or_none()
    if not store:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Store not found")
    # Quota is enforced when the order is created. A sale that was already
    # accepted - and may already have been paid by KHQR - must still settle if
    # the limit filled in between; blocking here would take money for a sale we
    # then refuse to complete.
    completed_at = approved_at or completed_at_override or datetime.now(timezone.utc)
    # Freeze the company-base rate with the sale. Every report converts into the
    # company's base currency; without this the conversion is re-derived from the
    # mutable rate table, so editing a rate rewrites past revenue. Legacy orders
    # have no rate here and keep the table fallback.
    if order.company_base_rate is None:
        company = await db.get(Company, store.company_id)
        base_code = ((company.default_currency_code if company else None) or "USD").upper()
        order_code = (order.currency_code or base_code).upper()
        if order_code == base_code:
            order.company_base_rate = Decimal("1")
        else:
            direct = (
                await db.execute(
                    select(ExchangeRate)
                    .where(
                        ExchangeRate.company_id == store.company_id,
                        ExchangeRate.base_currency_code == order_code,
                        ExchangeRate.quote_currency_code == base_code,
                        ExchangeRate.is_active.is_(True),
                        ExchangeRate.effective_from <= completed_at,
                    )
                    .order_by(ExchangeRate.effective_from.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if direct is not None:
                order.company_base_rate = direct.rate
            else:
                inverse = (
                    await db.execute(
                        select(ExchangeRate)
                        .where(
                            ExchangeRate.company_id == store.company_id,
                            ExchangeRate.base_currency_code == base_code,
                            ExchangeRate.quote_currency_code == order_code,
                            ExchangeRate.is_active.is_(True),
                            ExchangeRate.effective_from <= completed_at,
                        )
                        .order_by(ExchangeRate.effective_from.desc())
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if inverse is not None and inverse.rate:
                    order.company_base_rate = (Decimal("1") / inverse.rate).quantize(Decimal("0.00000001"), rounding=ROUND_HALF_UP)
    tracked_product_ids: set[UUID] = set()
    untracked_product_ids: set[UUID] = set()
    if order.items:
        product_rows = (
            await db.execute(
                select(Product.id, Product.track_serials, Product.track_inventory).where(
                    Product.id.in_({item.product_id for item in order.items}),
                )
            )
        ).all()
        tracked_product_ids = {row[0] for row in product_rows if row[1]}
        untracked_product_ids = {row[0] for row in product_rows if not row[2]}
    stock_shortfall: list[dict[str, str]] = []
    for item in order.items:
        # Freeze the cost basis on the sale line so later catalog cost edits
        # cannot rewrite this order's margin.
        if item.combo_components:
            item.cost_price = await resolve_combo_unit_cost(db, order, item)
            await deplete_combo_components(db, order, item, store, deplete_balance=not order.stock_held)
            continue
        item.cost_price = await resolve_order_item_unit_cost(db, order, item, store)
        serials = (await db.execute(select(ProductSerial).where(ProductSerial.order_item_id == item.id, ProductSerial.status.in_(["in_stock", "reserved"])))).scalars().all()
        tracked_line = item.product_id in tracked_product_ids
        # A lapsed QR releases its serial back to the shelf while keeping the
        # order's claim on it. If another sale took the unit before the late
        # payment landed, complete the money record but never draw stock that
        # has already left; the shortfall is reported to the manager instead.
        available_units = Decimal(len(serials))
        if tracked_line and available_units < item.quantity:
            stock_shortfall.append({"product_name": item.product_name, "missing_units": str(item.quantity - available_units)})
        # A non-inventory line (a service such as repair labour) has no shelf
        # count to draw or to run short of.
        if not order.stock_held and item.product_id not in untracked_product_ids:
            # A reservation already drew the balance down at deposit time; only
            # batch consumption and serial transitions remain for collection.
            line_quantity = min(item.quantity, available_units) if tracked_line else item.quantity
            if item.variant_id:
                balance_result = await db.execute(
                    select(VariantInventoryBalance)
                    .where(VariantInventoryBalance.store_id == order.store_id, VariantInventoryBalance.variant_id == item.variant_id)
                    .with_for_update()
                )
                balance = balance_result.scalar_one_or_none()
                draw = line_quantity
                if not balance or balance.on_hand < line_quantity:
                    if not tracked_line:
                        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {item.product_name}")
                    # A serial-tracked line was validated against its units at
                    # checkout. Never block the sale because a legacy balance
                    # lags behind the serial list; draw only what is there.
                    draw = balance.on_hand if balance else Decimal("0")
                if balance is not None and draw > 0:
                    balance.on_hand -= draw
                    db.add(
                        StockMovement(
                            store_id=order.store_id,
                            product_id=item.product_id,
                            variant_id=item.variant_id,
                            quantity=-draw,
                            movement_type="sale",
                            reason="completed_order",
                            reference_id=order.order_number,
                            unit_cost=item.cost_price,
                            created_by=order.created_by,
                        )
                    )
            else:
                balance_result = await db.execute(
                    select(InventoryBalance)
                    .where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == item.product_id)
                    .with_for_update()
                )
                balance = balance_result.scalar_one_or_none()
                draw = line_quantity
                if not balance or balance.on_hand < line_quantity:
                    if not tracked_line:
                        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Insufficient stock for {item.product_name}")
                    draw = balance.on_hand if balance else Decimal("0")
                if balance is not None and draw > 0:
                    balance.on_hand -= draw
                    db.add(
                        StockMovement(
                            store_id=order.store_id,
                            product_id=item.product_id,
                            quantity=-draw,
                            movement_type="sale",
                            reason="completed_order",
                            reference_id=order.order_number,
                            unit_cost=item.cost_price,
                            created_by=order.created_by,
                        )
                    )
        for serial in serials:
            serial.status = "sold"
            # The customer warranty clock starts at the moment of sale, not at
            # the moment the unit was received from the supplier.
            serial.sold_at = completed_at
            serial.warranty_anchor_at = completed_at
            if serial.customer_warranty_months:
                serial.customer_warranty_until = add_months(completed_at, serial.customer_warranty_months)
        # Snapshot the unit grade onto the line when every sold serial agrees on
        # one grade (the usual one-serial-per-line case). Mixed-grade lines keep
        # the per-unit grades on the serials and leave the line grade empty.
        sold_grades = {serial.condition_grade for serial in serials if serial.condition_grade}
        if len(sold_grades) == 1:
            item.condition_grade = sold_grades.pop()
        for entry in (item.modifiers or []):
            ingredient_id = entry.get("ingredient_product_id")
            if not ingredient_id:
                continue
            ingredient_quantity = int(entry.get("ingredient_quantity", 1)) * item.quantity
            ingredient_balance_result = await db.execute(select(InventoryBalance).where(InventoryBalance.store_id == order.store_id, InventoryBalance.product_id == UUID(ingredient_id)).with_for_update())
            ingredient_balance = ingredient_balance_result.scalar_one_or_none()
            if ingredient_balance:
                ingredient_balance.on_hand -= ingredient_quantity
                db.add(StockMovement(store_id=order.store_id, product_id=UUID(ingredient_id), quantity=-ingredient_quantity, movement_type="sale", reason="modifier_recipe", reference_id=order.order_number, created_by=order.created_by))
        remaining = item.quantity
        batches = (await db.execute(select(ProductBatch).where(ProductBatch.company_id == store.company_id, ProductBatch.product_id == item.product_id, ProductBatch.variant_id == item.variant_id, ProductBatch.store_id == order.store_id, ProductBatch.quantity_on_hand > 0).order_by(*_batch_ordering(store.costing_method)))).scalars().all()
        for batch in batches:
            if remaining <= 0:
                break
            take = min(batch.quantity_on_hand, remaining)
            batch.quantity_on_hand -= take
            remaining -= take
    if stock_shortfall:
        # Transient marker read by the payment callers. It deliberately is not
        # persisted: the order is still a completed sale, and the money is real.
        order.stock_shortfall = stock_shortfall
    order.status = "paid"
    order.paid_at = completed_at
    # The drawer reconciles against when the sale was keyed in, not the business
    # date it may have been backdated to.
    order.recorded_at = order.recorded_at or datetime.now(timezone.utc)
    # A repair whose invoice is paid asynchronously (KHQR) becomes collected here,
    # whenever the webhook or payment recheck settles the linked sale.
    repair = (await db.execute(select(RepairOrder).where(RepairOrder.order_id == order.id, RepairOrder.status == "ready").with_for_update())).scalar_one_or_none()
    if repair is not None:
        repair.status = "collected"
        repair.collected_at = completed_at
        for repair_line in repair.lines:
            if repair_line.kind == "part":
                repair_line.stock_consumed = True
        db.add(RepairOrderEvent(repair_order_id=repair.id, from_status="ready", to_status="collected", note=f"Collected · invoice {order.order_number}", actor_id=order.created_by))
        if repair.service_ticket_id:
            repair_ticket = await db.get(SerialServiceTicket, repair.service_ticket_id)
            if repair_ticket is not None and repair_ticket.status != "resolved":
                repair_ticket.status = "resolved"
                repair_ticket.resolved_at = completed_at
        customer = order.customer
        if not repair.shop_owned and customer is not None and customer.email:
            try:
                status_url = f"{settings.frontend_url.rstrip('/')}/repair/{repair.public_token}" if repair.public_token else None
                await queue_repair_collected(db, store, recipient=customer.email, customer_name=customer.name, job_number=repair.job_number, device_description=repair.device_description, status_url=status_url, invoice_number=order.order_number, total=order.total, currency_code=order.currency_code)
            except Exception:
                logger.exception("Could not queue the repair-collected email")
    # The single authoritative transition to paid, whichever path settled the
    # sale (till checkout, KHQR webhook/reconcile, manual mark-paid, reservation
    # collection). emit() adds the row to this transaction and never raises, so
    # the milestone survives or rolls back with the sale.
    emit(
        db,
        "order.paid",
        company_id=store.company_id,
        store_id=order.store_id,
        properties={
            "payment_method": order_payment_method_label(order),
            "currency": (order.currency_code or "USD")[:8],
            "items": order_item_count(order),
            "total_bucket": order_total_bucket(order.total),
        },
    )
    for payment in order.payments:
        if payment.status != "paid" or payment.approved_at is None:
            payment.status = "paid"
            payment.approved_at = order.paid_at
    if order.customer_id:
        award = 0
        rate = Decimal(dict(store.preferences or {}).get("loyalty_pts_per_usd", 1))
        if dict(store.preferences or {}).get("loyalty_enabled", True) and rate > 0:
            try:
                entitlement = await load_entitlement(db, store.company_id)
            except Exception:
                entitlement = None
            if entitlement is not None and entitlement.plan.capabilities.get("loyalty"):
                award = int((order.total - order.tip) * rate)
        order.loyalty_awarded = award
        if award > 0:
            customer = (await db.execute(select(Customer).where(Customer.id == order.customer_id).with_for_update())).scalar_one_or_none()
            if customer:
                customer.points = customer.points + award
    await record_activity(db, "order.paid", company_id=store.company_id, store_id=order.store_id, details={"store": store.name, "order_number": order.order_number, "amount": f"{order.total} {order.currency_code}"})
    # Queue the optional owner alert / customer receipt. The rows ride the
    # caller's transaction and the mailing worker delivers them, so nothing here
    # touches the network. A failure must never break the sale.
    try:
        await queue_sale_emails(db, order, store)
    except Exception:
        logger.exception("sale emails could not be queued for order %s", order.order_number)
    return order
