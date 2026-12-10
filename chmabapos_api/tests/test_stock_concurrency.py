"""Concurrent cashiers must not oversell stock or sell the same unit twice.

The 100k fixtures measured read paths; this exercises the real sale pipeline with
parallel requests against one balance, which is where a non-atomic stock check
would show up as a negative balance or two sales of the last unit.
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_parallel_sales_cannot_oversell_the_last_units() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Race Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            rounds = 5
            per_round_stock = 5
            attempts = 15
            total_sold = 0
            for round_index in range(rounds):
                product = await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={
                        "name": f"Race Item {round_index}",
                        "sku": f"RACE-{round_index}-{uuid.uuid4().hex[:6]}",
                        "price": "2.00",
                        "opening_stock": per_round_stock,
                    },
                )
                assert product.status_code == 201, product.text
                product_id = product.json()["id"]

                async def sell(index: int):
                    return await client.post(
                        "/api/v1/orders",
                        headers=headers,
                        json={
                            "items": [{"product_id": product_id, "quantity": 1}],
                            "payment_method": "cash",
                            "client_order_id": f"race-{round_index}-{index}-{uuid.uuid4().hex[:6]}",
                        },
                    )

                responses = await asyncio.gather(*(sell(index) for index in range(attempts)))
                sold = [response for response in responses if response.status_code == 201]
                refused = [response for response in responses if response.status_code != 201]
                assert len(sold) == per_round_stock, (
                    round_index,
                    [(r.status_code, r.text[:120]) for r in refused][:3],
                )
                assert all(response.status_code == 409 for response in refused), sorted({r.status_code for r in refused})
                total_sold += len(sold)

                inventory = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 100})).json()
                row = next(item for item in inventory if item["product_id"] == product_id)
                assert float(row["on_hand"]) == 0.0, (round_index, row["on_hand"])

            orders = (await client.get("/api/v1/orders", headers=headers, params={"limit": 100})).json()
            assert len(orders) == total_sold == rounds * per_round_stock
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_two_parallel_sales_cannot_take_the_same_serial_unit() -> None:
    company_id = None
    email = None
    serial = f"RACE-SERIAL-{uuid.uuid4().hex[:8]}"
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Race Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=headers,
                json={"name": "Race Laptop", "sku": f"RS-{uuid.uuid4().hex[:8]}", "price": "900.00", "opening_stock": 0, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            received = await client.post(
                f"/api/v1/inventory/{product_id}/restock",
                headers=headers,
                json={"quantity": 1, "unit_cost": "600.00", "serials": [{"serial_number": serial, "unit_cost": "600.00"}]},
            )
            assert received.status_code == 200, received.text

            async def sell(index: int):
                return await client.post(
                    "/api/v1/orders",
                    headers=headers,
                    json={
                        "items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial]}],
                        "payment_method": "cash",
                        "client_order_id": f"serial-race-{index}-{uuid.uuid4().hex[:6]}",
                    },
                )

            first, second = await asyncio.gather(sell(1), sell(2))
            statuses = sorted((first.status_code, second.status_code))
            assert statuses[0] == 201 and statuses[1] >= 400, (first.text[:200], second.text[:200])

            inventory = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 100})).json()
            row = next(item for item in inventory if item["product_id"] == product_id)
            assert float(row["on_hand"]) == 0.0
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_two_parallel_refunds_cannot_return_the_same_item_twice() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Refund Race Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=headers,
                json={"name": "Refund Race Item", "sku": f"RR-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            sale = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text
            order = sale.json()
            item_id = (await client.get(f"/api/v1/orders/{order['id']}", headers=headers)).json()["items"][0]["id"]

            async def refund(index: int):
                return await client.post(
                    f"/api/v1/orders/{order['id']}/refund",
                    headers=headers,
                    json={
                        "method": "cash",
                        "reason": f"race {index}",
                        "items": [{"product_id": product_id, "order_item_id": item_id, "quantity": 1}],
                    },
                )

            first, second = await asyncio.gather(refund(1), refund(2))
            statuses = sorted((first.status_code, second.status_code))
            assert statuses[0] in (200, 201) and statuses[1] >= 400, (first.text[:200], second.text[:200])

            refunds = (await client.get(f"/api/v1/orders/{order['id']}/refunds", headers=headers)).json()
            refunded_units = sum(float(line["quantity"]) for entry in refunds for line in entry["items"])
            assert refunded_units == 1.0, refunds

            detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=headers)).json()
            assert float(detail["refunded_amount"]) <= float(detail["total"])

            inventory = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 100})).json()
            row = next(item for item in inventory if item["product_id"] == product_id)
            # Four left after the sale, plus exactly one returned unit.
            assert float(row["on_hand"]) == 5.0, row["on_hand"]
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_two_parallel_balance_collections_cannot_take_the_money_twice() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Collect Race Co", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=headers,
                json={"name": "Collect Race Item", "sku": f"CR-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            reservation = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={
                    "items": [{"product_id": product_id, "quantity": 1}],
                    "tenders": [{"method": "cash", "currency_code": "USD", "amount": "2.00"}],
                    "pickup_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
                    "hold_stock": True,
                },
            )
            assert reservation.status_code == 201, reservation.text
            order = reservation.json()
            assert order["status"] == "pending_pickup", order["status"]
            balance = round(float(order["total"]) - 2.0, 2)
            assert balance > 0

            async def collect(index: int):
                return await client.post(
                    f"/api/v1/orders/{order['id']}/collect",
                    headers=headers,
                    json={"tenders": [{"method": "cash", "currency_code": "USD", "amount": f"{balance:.2f}"}]},
                )

            first, second = await asyncio.gather(collect(1), collect(2))
            statuses = sorted((first.status_code, second.status_code))
            assert statuses[0] in (200, 201) and statuses[1] >= 400, (first.text[:200], second.text[:200])

            detail = (await client.get(f"/api/v1/orders/{order['id']}", headers=headers)).json()
            paid = sum(float(payment["amount"]) for payment in detail["payments"] if payment["status"] == "paid")
            assert paid <= float(detail["total"]) + 0.001, (paid, detail["total"])
            assert detail["status"] == "paid"
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
