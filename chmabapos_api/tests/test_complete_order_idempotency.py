"""Two settlement paths must not draw the same sale's stock twice."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.db import SessionLocal
from app.main import app
from app.models import InventoryBalance, Order, OrderItem, Payment, Product, StockMovement
from app.services.orders import complete_order
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_complete_order_refreshes_a_stale_identity_map_before_drawing_stock() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Idempotent Settlement Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            product = await client.post(
                "/api/v1/products",
                headers=ctx["store_headers"],
                json={"name": "Idempotent Widget", "sku": f"IW-{uuid.uuid4().hex[:8]}", "price": "10.00", "cost_price": "4.00", "opening_stock": 5},
            )
            assert product.status_code == 201, product.text
            product_body = product.json()

            order_number = f"IDEM-{uuid.uuid4().hex[:8]}"
            async with SessionLocal() as setup:
                order = Order(
                    store_id=ctx["store_id"],
                    order_number=order_number,
                    status="payment_pending",
                    currency_code="USD",
                    subtotal=10,
                    total=10,
                    items=[
                        OrderItem(
                            product_id=product_body["id"],
                            product_name=product_body["name"],
                            sku=product_body["sku"],
                            unit_price=10,
                            quantity=1,
                            line_total=10,
                        )
                    ],
                    payments=[Payment(provider="khqr", status="paid", amount=10, currency_code="USD", reference_id=order_number)],
                )
                setup.add(order)
                await setup.commit()
                order_id = order.id

            # Load the order in one session, as the till poll does, then let a
            # second session (the webhook) complete and commit it.
            async with SessionLocal() as stale:
                loaded = (await stale.execute(select(Order).where(Order.id == order_id).options(selectinload(Order.items)))).scalar_one()
                assert loaded.status == "payment_pending"
                await stale.commit()

                async with SessionLocal() as webhook:
                    await complete_order(webhook, order_id)
                    await webhook.commit()

                # The stale session still holds its pre-completion Order copy.
                # Without populate_existing it repeats the sale and draws again.
                await complete_order(stale, order_id)
                await stale.commit()

            async with SessionLocal() as check:
                movements = (
                    await check.execute(
                        select(func.count())
                        .select_from(StockMovement)
                        .where(StockMovement.reference_id == order_number, StockMovement.movement_type == "sale")
                    )
                ).scalar_one()
                balance = (
                    await check.execute(select(InventoryBalance.on_hand).where(InventoryBalance.store_id == ctx["store_id"], InventoryBalance.product_id == product_body["id"]))
                ).scalar_one()
                product_cost = (await check.execute(select(Product.cost_price).where(Product.id == product_body["id"]))).scalar_one()
                final = (await check.execute(select(Order).where(Order.id == order_id))).scalar_one()
            assert movements == 1, "a second settlement must not draw the sale's stock again"
            assert balance == 4, "only one unit should have left the shelf"
            assert final.status == "paid"
            assert product_cost == 4
    finally:
        await cleanup_company(company_id, [email] if email else [])
