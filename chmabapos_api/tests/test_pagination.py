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
