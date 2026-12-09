"""The report's transaction table is a bounded preview of a true total."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_summary_caps_the_detail_but_not_the_counts(monkeypatch) -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Detail Cap Store", "Main", plan="starter", email_prefix="detail-cap")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": "Cap Item", "sku": f"CAP-{uuid.uuid4().hex[:8]}", "price": "5.00", "opening_stock": 10},
                )
            ).json()
            for _ in range(3):
                created = await client.post(
                    "/api/v1/orders",
                    headers=headers,
                    json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
                )
                assert created.status_code == 201, created.text

            monkeypatch.setattr("app.api.v1.REPORT_TRANSACTION_DETAIL_LIMIT", 2)
            capped = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            assert capped["transactions"] == 3
            assert len(capped["transactions_detail"]) == 2
            assert capped["transactions_detail_truncated"] is True
            # Totals still cover every order, not just the preview.
            assert float(capped["items_sold"]) == 3.0
            assert float(capped["gross_sales"]) == 15.0
            assert float(capped["net_sales"]) == 16.5

            monkeypatch.setattr("app.api.v1.REPORT_TRANSACTION_DETAIL_LIMIT", 500)
            full = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            assert len(full["transactions_detail"]) == 3
            assert full["transactions_detail_truncated"] is False
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
