"""The transaction export streams every row, even when the report preview is capped."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_csv_export_is_complete_when_the_preview_is_capped(monkeypatch) -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "CSV Export Store", "Main", plan="starter", email_prefix="csv-export")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=headers,
                    json={"name": "Export Item", "sku": f"EXP-{uuid.uuid4().hex[:8]}", "price": "5.00", "opening_stock": 10},
                )
            ).json()
            for index, customer_name in enumerate(("Walk-in", "Doe, Jane", "Sok Dara")):
                created = await client.post(
                    "/api/v1/orders",
                    headers=headers,
                    json={
                        "items": [{"product_id": product["id"], "quantity": 1}],
                        "payment_method": "cash",
                        "customer_name": customer_name,
                    },
                )
                assert created.status_code == 201, created.text

            # Prove the export is not bounded by the table preview.
            monkeypatch.setattr("app.api.v1.REPORT_TRANSACTION_DETAIL_LIMIT", 1)
            summary = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            assert summary["transactions"] == 3
            assert len(summary["transactions_detail"]) == 1
            assert summary["transactions_detail_truncated"] is True

            export = await client.get("/api/v1/reports/transactions.csv", headers=headers)
            assert export.status_code == 200, export.text
            assert export.headers["content-type"].startswith("text/csv")
            lines = export.text.strip().splitlines()
            assert lines[0] == "Order,Date,Customer,Payment,Total"
            assert len(lines) == 4, lines
            assert all(line.rstrip().endswith(("5.50", "5.5")) for line in lines[1:])
            # A comma in the customer name must be quoted, not split into columns.
            assert any('"Doe, Jane"' in line for line in lines[1:])
            assert any("Cash" in line for line in lines[1:])
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
