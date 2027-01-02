"""Inventory valuation and report-projection fields.

``/inventory`` now exposes the retail price and the cost basis (product and
variant level) so the storefront can present potential revenue and margin, and
``/reports/summary`` exposes a trailing run rate. These are presentation-only
additions, but they must be populated from the catalog and stay internally
consistent.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_inventory_exposes_price_and_cost_for_valuation() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Valuation Store", "Valuation Counter", plan="starter", email_prefix="value")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]

            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={
                    "name": "Valuation Widget",
                    "sku": f"VW-{uuid.uuid4().hex[:8]}",
                    "price": "10.00",
                    "cost_price": "4.00",
                    "category_id": category_id,
                    "opening_stock": 5,
                    "reorder_point": 1,
                },
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]

            rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            row = next(item for item in rows if item["product_id"] == product_id)
            assert row["price"] == "10.00"
            assert row["cost_price"] == "4.00"
            assert row["on_hand"] == 5

            # Variants carry their own price/cost so a mixed catalog values correctly.
            variants = await client.put(
                f"/api/v1/products/{product_id}/variants",
                headers=store_headers,
                json={"variants": [{"sku": f"VW-128-{uuid.uuid4().hex[:6]}", "name": "128GB", "price": "12.00", "cost_price": "5.00", "opening_stock": 3}]},
            )
            assert variants.status_code == 200, variants.text

            rows_after = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            row_after = next(item for item in rows_after if item["product_id"] == product_id)
            variant_row = row_after["variants"][0]
            assert variant_row["price"] == "12.00"
            assert variant_row["cost_price"] == "5.00"

            # A product without a recorded cost must report null, never zero.
            no_cost = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "No Cost Widget", "sku": f"NC-{uuid.uuid4().hex[:8]}", "price": "7.00", "category_id": category_id, "opening_stock": 2},
            )
            assert no_cost.status_code == 201, no_cost.text
            rows_final = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            no_cost_row = next(item for item in rows_final if item["product_id"] == no_cost.json()["id"])
            assert no_cost_row["cost_price"] is None
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inventory_valuation_uses_received_serial_cost_not_catalog() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Serial Valuation Store", "Main", plan="starter", email_prefix="serial-value")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Value Laptop", "sku": f"VL-{uuid.uuid4().hex[:8]}", "price": "950.00", "cost_price": "804.85", "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            variants = await client.put(
                f"/api/v1/products/{product_id}/variants",
                headers=store_headers,
                json={"variants": [{"sku": f"VL-512-{uuid.uuid4().hex[:6]}", "name": "512GB", "price": "950.00", "cost_price": "804.85"}]},
            )
            assert variants.status_code == 200, variants.text
            variant_id = variants.json()["variants"][0]["id"]
            purchase = await client.post(
                "/api/v1/purchases",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "variant_id": variant_id, "quantity": 2, "unit_cost": "750.00"}]},
            )
            assert purchase.status_code == 201, purchase.text
            tag = uuid.uuid4().hex[:8]
            received = await client.post(
                f"/api/v1/purchases/{purchase.json()['id']}/receive",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "variant_id": variant_id, "quantity": 2, "serials": [{"serial_number": f"VL-{tag}-1"}, {"serial_number": f"VL-{tag}-2"}]}]},
            )
            assert received.status_code == 200, received.text

            rows = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            row = next(item for item in rows if item["product_id"] == product_id)
            variant_row = row["variants"][0]
            assert row["on_hand"] == 2
            assert row["cost_price"] == "750.00"
            assert row["stock_cost"] == "1500.00"
            assert variant_row["cost_price"] == "750.00"
            assert variant_row["stock_cost"] == "1500.00"

            # The catalog cost stays the fallback/manual value; the PO cost only
            # changes the stock valuation basis.
            catalog = next(item for item in (await client.get("/api/v1/products", headers=store_headers)).json() if item["id"] == product_id)
            assert catalog["cost_price"] == "804.85"
            assert catalog["variants"][0]["cost_price"] == "804.85"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inventory_valuation_sums_mixed_serial_costs_exactly() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Mixed Serial Store", "Main", plan="starter", email_prefix="mixed-serial")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Mixed Laptop", "sku": f"ML-{uuid.uuid4().hex[:8]}", "price": "1000.00", "cost_price": "900.00", "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            tag = uuid.uuid4().hex[:8]
            for index, cost in enumerate(("750.00", "800.00"), start=1):
                purchase = await client.post(
                    "/api/v1/purchases",
                    headers=store_headers,
                    json={"items": [{"product_id": product_id, "quantity": 1, "unit_cost": cost}]},
                )
                assert purchase.status_code == 201, purchase.text
                received = await client.post(
                    f"/api/v1/purchases/{purchase.json()['id']}/receive",
                    headers=store_headers,
                    json={"items": [{"product_id": product_id, "quantity": 1, "serials": [{"serial_number": f"ML-{tag}-{index}"}]}]},
                )
                assert received.status_code == 200, received.text

            row = next(item for item in (await client.get("/api/v1/inventory", headers=store_headers)).json() if item["product_id"] == product_id)
            assert row["on_hand"] == 2
            assert row["stock_cost"] == "1550.00"
            assert row["cost_price"] == "775.00"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inventory_valuation_uses_weighted_average_receipt_cost_for_plain_stock() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Weighted Value Store", "Main", plan="starter", email_prefix="weighted-value")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Weighted Widget", "sku": f"WW-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "60.00"},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            for cost in ("40.00", "60.00"):
                restocked = await client.post(f"/api/v1/inventory/{product_id}/restock", headers=store_headers, json={"quantity": 2, "unit_cost": cost})
                assert restocked.status_code == 200, restocked.text

            row = next(item for item in (await client.get("/api/v1/inventory", headers=store_headers)).json() if item["product_id"] == product_id)
            assert row["on_hand"] == 4
            assert row["cost_price"] == "50.00"
            assert row["stock_cost"] == "200.00"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inventory_valuation_follows_a_corrected_purchase_cost() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Corrected Value Store", "Main", plan="starter", email_prefix="corrected-value")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Corrected Laptop", "sku": f"CL-{uuid.uuid4().hex[:8]}", "price": "1000.00", "cost_price": "900.00", "track_serials": True},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            purchase = await client.post(
                "/api/v1/purchases",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "unit_cost": "900.00"}]},
            )
            assert purchase.status_code == 201, purchase.text
            created = purchase.json()
            received = await client.post(
                f"/api/v1/purchases/{created['id']}/receive",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 1, "serials": [{"serial_number": f"CL-{uuid.uuid4().hex[:8]}"}]}]},
            )
            assert received.status_code == 200, received.text
            corrected = await client.patch(
                f"/api/v1/purchases/{created['id']}/lines/cost",
                headers=store_headers,
                json={"product_id": product_id, "unit_cost": "750.00"},
            )
            assert corrected.status_code == 200, corrected.text

            row = next(item for item in (await client.get("/api/v1/inventory", headers=store_headers)).json() if item["product_id"] == product_id)
            assert row["cost_price"] == "750.00"
            assert row["stock_cost"] == "750.00"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_inventory_valuation_uses_remaining_fifo_batch_cost() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "FIFO Value Store", "Main", plan="starter", email_prefix="fifo-value")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers, store_id = ctx["headers"], ctx["store_headers"], ctx["store_id"]
            updated = await client.patch(f"/api/v1/stores/{store_id}", headers=headers, json={"preferences": {"costing_method": "fifo"}})
            assert updated.status_code == 200, updated.text
            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "FIFO Widget", "sku": f"FW-{uuid.uuid4().hex[:8]}", "price": "100.00", "cost_price": "60.00"},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]
            for cost in ("40.00", "70.00"):
                purchase = await client.post(
                    "/api/v1/purchases",
                    headers=store_headers,
                    json={"items": [{"product_id": product_id, "quantity": 2, "unit_cost": cost, "selling_price": "100.00"}]},
                )
                assert purchase.status_code == 201, purchase.text
                received = await client.post(f"/api/v1/purchases/{purchase.json()['id']}/receive", headers=store_headers, json={})
                assert received.status_code == 200, received.text
            # FIFO sells the 2 units at 40; the remaining 2 came from the 70 lot.
            sold = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": product_id, "quantity": 2}], "payment_method": "cash"},
            )
            assert sold.status_code == 201, sold.text

            row = next(item for item in (await client.get("/api/v1/inventory", headers=store_headers)).json() if item["product_id"] == product_id)
            assert row["on_hand"] == 2
            assert row["stock_cost"] == "140.00"
            assert row["cost_price"] == "70.00"
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_report_summary_exposes_run_rate_projection() -> None:
    email: str | None = None
    company_id: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Projection Store", "Projection Counter", plan="starter", email_prefix="proj")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]

            product = await client.post(
                "/api/v1/products",
                headers=store_headers,
                json={"name": "Projection Widget", "sku": f"PW-{uuid.uuid4().hex[:8]}", "price": "10.00", "cost_price": "4.00", "category_id": category_id, "opening_stock": 20, "reorder_point": 1},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]

            sale = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product_id, "quantity": 3}], "payment_method": "cash"})
            assert sale.status_code == 201 and sale.json()["status"] == "paid", sale.text

            report = await client.get("/api/v1/reports/summary", headers=store_headers)
            assert report.status_code == 200, report.text
            body = report.json()

            # Default window is month-to-date, so the sale today is in range.
            assert body["days_in_period"] >= 1
            expected_daily = round(float(body["net_after_refunds"]) / body["days_in_period"], 2)
            assert abs(float(body["average_daily_net"]) - expected_daily) <= 0.01
            assert abs(float(body["projected_next_30_days"]) - float(body["average_daily_net"]) * 30) <= 0.01
    finally:
        await cleanup_company(company_id, [email] if email else [])
