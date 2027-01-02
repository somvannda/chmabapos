"""Cost resolution shared by the reporting endpoints.

A completed sale normally carries the per-unit cost frozen at fulfilment on
``order_items.cost_price``. Older rows can have no snapshot; reports must not
silently fall back to the catalog while stock movements and serials still carry
the real receipt cost. The resolver mirrors the inventory/sale precedence:

* frozen line cost, when present
* serial unit cost (plus capitalised refurbishment)
* FIFO/FEFO batch, weighted-average receipt, then variant/product catalog
"""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OrderItem, Store
from app.services.orders import stock_unit_cost_with_source


class ReportCostResolver:
    """Resolve report line costs with one cache per request."""

    def __init__(self, db: AsyncSession, store: Store) -> None:
        self.db = db
        self.store = store
        self._stock_cache: dict[tuple[UUID, UUID | None, Decimal], tuple[Decimal | None, str | None]] = {}

    async def _stock_cost(self, product_id: UUID, variant_id: UUID | None, quantity: Decimal) -> tuple[Decimal | None, str | None]:
        key = (product_id, variant_id, quantity)
        if key not in self._stock_cache:
            self._stock_cache[key] = await stock_unit_cost_with_source(
                self.db,
                company_id=self.store.company_id,
                store_id=self.store.id,
                product_id=product_id,
                variant_id=variant_id,
                quantity=quantity,
                costing_method=self.store.costing_method,
            )
        return self._stock_cache[key]

    @staticmethod
    def _serial_cost(serial) -> Decimal | None:
        if serial.cost_price is None and serial.refurb_cost is None:
            return None
        return Decimal(serial.cost_price or 0) + Decimal(serial.refurb_cost or 0)

    async def _fallback_cost(self, item: OrderItem, quantity: Decimal) -> tuple[Decimal, str | None]:
        serials = list(item.serials or [])
        if serials:
            known_total = Decimal("0")
            known_units = 0
            for serial in serials:
                unit = self._serial_cost(serial)
                if unit is not None:
                    known_total += unit
                    known_units += 1
            missing = max(quantity - Decimal(len(serials)), Decimal("0")) + Decimal(len(serials) - known_units)
            source: str | None = "serial" if known_units else None
            total = known_total
            if missing > 0:
                unit_cost, fallback_source = await self._stock_cost(item.product_id, item.variant_id, missing)
                if unit_cost is not None:
                    total += Decimal(unit_cost) * missing
                    source = source or fallback_source
            return total, source

        if item.combo_components:
            unit_total = Decimal("0")
            known = False
            source: str | None = None
            for component in item.combo_components:
                product_id = UUID(str(component["product_id"]))
                variant_id = UUID(str(component["variant_id"])) if component.get("variant_id") else None
                component_quantity = Decimal(str(component.get("quantity", "1")))
                unit_cost, component_source = await self._stock_cost(product_id, variant_id, component_quantity)
                if unit_cost is not None:
                    known = True
                    unit_total += Decimal(unit_cost) * component_quantity
                    source = source or component_source
            return (unit_total * quantity if known else Decimal("0")), source

        unit_cost, source = await self._stock_cost(item.product_id, item.variant_id, quantity)
        if unit_cost is None:
            return Decimal("0"), None
        return Decimal(unit_cost) * quantity, source

    async def item_cost_with_source(self, item: OrderItem) -> tuple[Decimal, str | None]:
        quantity = Decimal(str(item.quantity or 0))
        if item.cost_price is not None:
            return Decimal(item.cost_price) * quantity, None
        return await self._fallback_cost(item, quantity)

    async def item_cost(self, item: OrderItem) -> Decimal:
        total, _source = await self.item_cost_with_source(item)
        return total
