"""Catalogue and inventory list endpoints support opt-in pagination."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_catalogue_and_inventory_can_be_paged() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Page Store", "Main", plan="starter", email_prefix="page")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            for index in range(5):
                created = await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": f"Page Item {index}", "sku": f"PG-{uuid.uuid4().hex[:8]}", "price": "1.00", "opening_stock": 1},
                )
                assert created.status_code == 201, created.text

            first = (await client.get("/api/v1/products", headers=headers, params={"search": "Page Item", "limit": 2, "offset": 0})).json()
            second = (await client.get("/api/v1/products", headers=headers, params={"search": "Page Item", "limit": 2, "offset": 2})).json()
            third = (await client.get("/api/v1/products", headers=headers, params={"search": "Page Item", "limit": 2, "offset": 4})).json()
            assert len(first) == len(second) == 2 and len(third) == 1
            names = {row["name"] for row in first + second + third}
            assert len(names) == 5

            inventory = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 3, "offset": 0})).json()
            middle = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 3, "offset": 3})).json()
            tail = (await client.get("/api/v1/inventory", headers=headers, params={"limit": 3, "offset": 6})).json()
            assert len(inventory) == 3 and len(middle) == 3 and len(tail) == 2
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_a_page_carries_stock_for_simple_variant_and_serial_products() -> None:
    """Scoping balances/variants/serials to the page must not change the numbers."""
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Paged Stock Store", "Main", plan="starter", email_prefix="paged-stock")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]

            simple = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": "Paged Stock A", "sku": f"PSA-{uuid.uuid4().hex[:8]}", "price": "1.00", "opening_stock": 3},
                )
            ).json()

            variant = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": "Paged Stock B", "sku": f"PSB-{uuid.uuid4().hex[:8]}", "price": "2.00"},
                )
            ).json()
            variants = await client.put(
                f"/api/v1/products/{variant['id']}/variants",
                headers=headers,
                json={
                    "variants": [
                        {"sku": f"PSB-S-{uuid.uuid4().hex[:6]}", "name": "Small", "price": "2.00", "opening_stock": 2},
                        {"sku": f"PSB-L-{uuid.uuid4().hex[:6]}", "name": "Large", "price": "2.00", "opening_stock": 4},
                    ]
                },
            )
            assert variants.status_code == 200, variants.text

            serial = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": "Paged Stock C", "sku": f"PSC-{uuid.uuid4().hex[:8]}", "price": "3.00", "track_serials": True},
                )
            ).json()
            added = await client.post(
                f"/api/v1/products/{serial['id']}/serials",
                headers=headers,
                json={"serials": [{"serial_number": f"PSN-{uuid.uuid4().hex[:8]}"}, {"serial_number": f"PSN-{uuid.uuid4().hex[:8]}"}]},
            )
            assert added.status_code in (200, 201), added.text

            for offset, expected_name, expected_stock in (
                (0, "Paged Stock A", 3.0),
                (1, "Paged Stock B", 6.0),
                (2, "Paged Stock C", 2.0),
            ):
                rows = (
                    await client.get(
                        "/api/v1/products",
                        headers=headers,
                        params={"search": "Paged Stock", "limit": 1, "offset": offset},
                    )
                ).json()
                assert len(rows) == 1, rows
                assert rows[0]["name"] == expected_name
                assert float(rows[0]["on_hand"]) == expected_stock, rows[0]

                inventory = (
                    await client.get(
                        "/api/v1/inventory",
                        headers=headers,
                        params={"limit": 1, "offset": offset},
                    )
                ).json()
                assert len(inventory) == 1, inventory
                assert inventory[0]["product_name"] == expected_name
                assert float(inventory[0]["on_hand"]) == expected_stock, inventory[0]

            # A page past the end is empty, not a reason to read the whole table.
            assert (await client.get("/api/v1/products", headers=headers, params={"limit": 5, "offset": 500})).json() == []
            assert (await client.get("/api/v1/inventory", headers=headers, params={"limit": 5, "offset": 500})).json() == []

            simple_row = (
                await client.get("/api/v1/products", headers=headers, params={"search": "Paged Stock A", "limit": 1})
            ).json()[0]
            assert simple_row["id"] == simple["id"]
            assert not simple_row["variants"]
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
