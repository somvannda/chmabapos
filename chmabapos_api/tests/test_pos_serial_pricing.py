"""The POS receives serial price ranges so it can show one priced product card."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_products_and_search_expose_serial_price_range() -> None:
    email: str | None = None
    company_id: str | None = None
    tag = uuid.uuid4().hex[:6]
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Range Store", "Main", plan="starter", email_prefix="serial-range")
            email, company_id, headers = ctx["email"], ctx["company_id"], ctx["store_headers"]
            name = f"Range Phone {tag}"
            created = await client.post(
                "/api/v1/products",
                headers=headers,
                json={"name": name, "sku": f"SR-{tag}", "price": "1500.00", "track_serials": True},
            )
            assert created.status_code == 201, created.text
            product_id = created.json()["id"]

            # One unit at the catalog price (no override) and one at a PO override.
            plain = await client.post(
                f"/api/v1/products/{product_id}/serials",
                headers=headers,
                json={"serials": [{"serial_number": f"SR-{tag}-PLAIN"}]},
            )
            assert plain.status_code in (200, 201), plain.text

            po = await client.post(
                "/api/v1/purchases",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": product_id,
                            "quantity": 1,
                            "unit_cost": "900.00",
                            "selling_price": "2100.00",
                        }
                    ]
                },
            )
            assert po.status_code == 201, po.text
            po_id = po.json()["id"]
            received = await client.post(
                f"/api/v1/purchases/{po_id}/receive",
                headers=headers,
                json={
                    "items": [
                        {
                            "product_id": product_id,
                            "quantity": 1,
                            "serials": [{"serial_number": f"SR-{tag}-PRICED"}],
                        }
                    ]
                },
            )
            assert received.status_code == 200, received.text

            products = (await client.get("/api/v1/products", headers=headers)).json()
            phone = next(row for row in products if row["id"] == product_id)
            assert phone["serial_price_min"] == "1500.00"
            assert phone["serial_price_max"] == "2100.00"

            search = await client.get("/api/v1/pos/search", headers=headers, params={"q": f"Range Phone {tag}"})
            assert search.status_code == 200, search.text
            hit = next(row for row in search.json()["products"] if row["product_id"] == product_id)
            assert hit["serial_price_min"] == "1500.00"
            assert hit["serial_price_max"] == "2100.00"
    finally:
        await cleanup_company(company_id or "", [email] if email else [])
