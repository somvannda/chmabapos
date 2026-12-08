"""A split tender keeps its breakdown in the payment-method report."""
from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_split_cash_tenders_report_as_cash() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Split Tender Store", "Main", plan="starter", email_prefix="split-tender")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = (await client.post("/api/v1/products", headers=headers, json={"name": "Split Item", "sku": f"SP-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5})).json()
            order = await client.post(
                "/api/v1/orders",
                headers=headers,
                json={
                    "items": [{"product_id": product["id"], "quantity": 1}],
                    "tenders": [
                        {"method": "cash", "currency_code": "USD", "amount": "5.00"},
                        {"method": "cash", "currency_code": "USD", "amount": "6.00"},
                    ],
                },
            )
            assert order.status_code == 201, order.text
            report = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            methods = {row["method"]: Decimal(str(row["amount"])) for row in report["payment_methods"]}
            assert methods.get("cash") == Decimal("11.00")
            assert "mixed" not in methods
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
