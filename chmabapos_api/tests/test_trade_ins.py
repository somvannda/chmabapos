from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _create_product(client, store_headers, category_id: str, name: str, price: str, stock: int = 0) -> dict:
    response = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": name, "sku": f"TI-{uuid.uuid4().hex[:8]}", "price": price, "category_id": category_id, "opening_stock": stock},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _on_hand(client, store_headers, product_id: str) -> float:
    products = (await client.get("/api/v1/products", headers=store_headers)).json()
    return next(product["on_hand"] for product in products if product["id"] == product_id)


async def _variant_on_hand(client, store_headers, product_id: str, variant_id: str) -> float:
    products = (await client.get("/api/v1/products", headers=store_headers)).json()
    row = next(product for product in products if product["id"] == product_id)
    return next(variant["on_hand"] for variant in row["variants"] if variant["id"] == variant_id)


@pytest.mark.asyncio
async def test_trade_in_intakes_stock_at_assessed_value_and_voids() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Trade-in Store", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            used_phone = await _create_product(client, store_headers, category_id, "iPhone 13 (used)", "500.00", stock=0)

            created = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": used_phone["id"], "serial_number": f"TRD-{uuid.uuid4().hex[:8]}", "imei": "356789012345678", "condition_grade": "good", "battery_health": 88, "assessed_value": "300.00", "kind": "trade_in"},
            )
            assert created.status_code == 201, created.text
            trade_in = created.json()
            assert trade_in["status"] == "accepted"
            assert trade_in["assessed_value"] == "300.00"
            assert trade_in["serial_id"]

            # The device is now a graded serial on the shelf, stocked at the value.
            serials = (await client.get(f"/api/v1/products/{used_phone['id']}/serials", headers=store_headers)).json()
            assert len(serials) == 1
            assert serials[0]["status"] == "in_stock"
            assert serials[0]["condition_grade"] == "good"
            assert serials[0]["cost_price"] == "300.00"
            assert await _on_hand(client, store_headers, used_phone["id"]) == 1

            # Voiding pulls the unit back out before it is used or sold.
            voided = await client.post(f"/api/v1/trade-ins/{trade_in['id']}/void", headers=store_headers)
            assert voided.status_code == 200, voided.text
            assert voided.json()["status"] == "void"
            assert await _on_hand(client, store_headers, used_phone["id"]) == 0
            assert (await client.get(f"/api/v1/products/{used_phone['id']}/serials", headers=store_headers)).json() == []
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_trade_in_restocks_a_previously_sold_serial_instead_of_rejecting() -> None:
    """A unit sold to a customer and bought back must re-enter stock under its
    existing serial row, not as a duplicate (docs/buyback-and-receipts.md)."""
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Buyback Store", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]

            # A serial-tracked product with one unit on the shelf.
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "MacBook Pro 14", "sku": f"BB-{uuid.uuid4().hex[:8]}", "price": "2000.00", "category_id": category_id, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            serial_number = f"BB-SERIAL-{uuid.uuid4().hex[:6]}"

            restocked = await client.post(
                f"/api/v1/inventory/{product_id}/restock",
                headers=store_headers,
                json={"quantity": 1, "serial_numbers": [serial_number], "cost_price": "1200.00"},
            )
            assert restocked.status_code == 200, restocked.text

            # Sell the unit to a customer so the serial leaves the shop.
            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"},
            )
            assert sale.status_code == 201, sale.text

            serials = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
            assert len(serials) == 1
            assert serials[0]["status"] == "sold"

            # The same customer sells the device back: it must re-stock the
            # existing serial, not reject it and not duplicate it.
            buyback = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={
                    "product_id": product_id,
                    "serial_number": serial_number,
                    "condition_grade": "good",
                    "battery_health": 91,
                    "assessed_value": "1500.00",
                    "kind": "buyback",
                },
            )
            assert buyback.status_code == 201, buyback.text
            assert buyback.json()["serial_id"] == serials[0]["id"]

            serials = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
            assert len(serials) == 1
            assert serials[0]["status"] == "in_stock"
            assert serials[0]["condition_grade"] == "good"
            assert serials[0]["battery_health"] == 91
            assert serials[0]["cost_price"] == "1500.00"
            assert await _on_hand(client, store_headers, product_id) == 1

            # A unit already on the shelf cannot be bought back.
            blocked = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": product_id, "serial_number": serial_number, "assessed_value": "1600.00"},
            )
            assert blocked.status_code == 409, blocked.text
            assert "already in stock" in blocked.json()["detail"]

            # Voiding the buyback reverts the unit to its prior sold state
            # instead of deleting the permanent serial record.
            voided = await client.post(f"/api/v1/trade-ins/{buyback.json()['id']}/void", headers=store_headers)
            assert voided.status_code == 200, voided.text
            assert voided.json()["status"] == "void"

            serials = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
            assert len(serials) == 1
            assert serials[0]["status"] == "sold"
            assert await _on_hand(client, store_headers, product_id) == 0
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_buyback_records_payout_method() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Buyback Store", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            used_phone = await _create_product(client, store_headers, category_id, "Galaxy S22 (used)", "450.00", stock=0)

            # A buyback can name how the customer is paid.
            noted = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": used_phone["id"], "serial_number": f"BUY-{uuid.uuid4().hex[:8]}", "assessed_value": "150.00", "kind": "buyback", "payout_method": "khqr"},
            )
            assert noted.status_code == 201, noted.text
            assert noted.json()["kind"] == "buyback"
            assert noted.json()["payout_method"] == "khqr"

            # A buyback with no named method defaults to cash.
            default_payout = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": used_phone["id"], "serial_number": f"BUY-{uuid.uuid4().hex[:8]}", "assessed_value": "80.00", "kind": "buyback"},
            )
            assert default_payout.status_code == 201, default_payout.text
            assert default_payout.json()["payout_method"] == "cash"

            # A trade-in settles as store credit by default.
            trade_in = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": used_phone["id"], "serial_number": f"BUY-{uuid.uuid4().hex[:8]}", "assessed_value": "40.00"},
            )
            assert trade_in.status_code == 201, trade_in.text
            assert trade_in.json()["kind"] == "trade_in"
            assert trade_in.json()["payout_method"] == "store_credit"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_trade_in_credit_settles_an_order_once() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Trade-in Sale", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            # No tax, so the trade-in + cash must equal the item price exactly.
            await client.patch(f"/api/v1/stores/{ctx['store_id']}", headers=headers, json={"service_tax_rate": 0})
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
            used_phone = await _create_product(client, store_headers, category_id, "Pixel 7 (used)", "400.00", stock=0)
            case = await _create_product(client, store_headers, category_id, "Phone Case", "50.00", stock=5)

            trade_in = (await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": used_phone["id"], "serial_number": f"TRD-{uuid.uuid4().hex[:8]}", "assessed_value": "30.00"},
            )).json()

            sale = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": case["id"], "quantity": 1}], "tenders": [
                    {"method": "trade_in", "currency_code": "USD", "amount": "30.00", "trade_in_id": trade_in["id"]},
                    {"method": "cash", "currency_code": "USD", "amount": "20.00"},
                ]},
            )
            assert sale.status_code == 201, sale.text
            assert sale.json()["total"] == "50.00"

            # The credit is now spent and cannot be reused.
            applied = (await client.get(f"/api/v1/trade-ins/{trade_in['id']}", headers=store_headers)).json()
            assert applied["order_id"] == sale.json()["id"]

            reuse = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": case["id"], "quantity": 1}], "tenders": [
                    {"method": "trade_in", "currency_code": "USD", "amount": "30.00", "trade_in_id": trade_in["id"]},
                    {"method": "cash", "currency_code": "USD", "amount": "20.00"},
                ]},
            )
            assert reuse.status_code == 400
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_trade_in_requires_a_variant_on_a_variant_product() -> None:
    """An unattributed serial on a variant product is counted nowhere the till
    can see (the POS sums variant stock), so a buyback/trade-in without a
    variant must be refused instead of accepting a unit that still reads zero."""
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Variant Buyback Store", "Main", plan="pro")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]

            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "MacBook Pro 14 (used)", "sku": f"VB-{uuid.uuid4().hex[:8]}", "price": "1450.00", "category_id": category_id, "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            variants = await client.put(
                f"/api/v1/products/{product_id}/variants",
                headers=store_headers,
                json={"variants": [{"sku": f"VB-A-{uuid.uuid4().hex[:6]}", "name": "M4 Pro"}, {"sku": f"VB-B-{uuid.uuid4().hex[:6]}", "name": "M4 Max"}]},
            )
            assert variants.status_code == 200, variants.text
            variant_id = variants.json()["variants"][0]["id"]

            # Without a variant the unit would land outside every variant balance,
            # so the API refuses it and stocks nothing.
            blocked = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": product_id, "serial_number": f"VB-{uuid.uuid4().hex[:8]}", "assessed_value": "900.00", "kind": "buyback"},
            )
            assert blocked.status_code == 400, blocked.text
            assert blocked.json()["detail"] == "Choose a variant to receive into"
            assert await _on_hand(client, store_headers, product_id) == 0

            # With a variant the unit is counted and visible at the till.
            accepted = await client.post(
                "/api/v1/trade-ins",
                headers=store_headers,
                json={"product_id": product_id, "variant_id": variant_id, "serial_number": f"VB-{uuid.uuid4().hex[:8]}", "assessed_value": "900.00", "kind": "buyback"},
            )
            assert accepted.status_code == 201, accepted.text
            assert await _variant_on_hand(client, store_headers, product_id, variant_id) == 1
    finally:
        await cleanup_company(company_id, [email] if email else [])
