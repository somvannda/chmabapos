"""Supplier RMA credits reduce the warranty cost the shop actually bore.

The claim's gross cost stays in the period it was resolved; the credit is
recognised in the period it was received.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers) -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"Credit Serial {uuid.uuid4().hex[:6]}", "sku": f"CR-{uuid.uuid4().hex[:8]}", "price": "1200.00", "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _sold_serial_with_repair_claim(client, headers, store_headers, *, cost: str = "180.00") -> tuple[dict, dict]:
    product = await _serial_product(client, headers, store_headers)
    number = f"SN-{uuid.uuid4().hex[:10]}"
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": number, "cost_price": "600.00", "customer_warranty_months": 12}]})
    assert added.status_code == 201, added.text
    serial = next(row for row in added.json() if row["serial_number"] == number)
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "Motherboard"})
    assert claim.status_code == 201, claim.text
    approved = await client.post(f"/api/v1/warranty-claims/{claim.json()['id']}/decide", headers=store_headers, json={"approve": True, "resolution": "repair"})
    assert approved.status_code == 200, approved.text
    resolved = await client.post(f"/api/v1/warranty-claims/{claim.json()['id']}/resolve", headers=store_headers, json={"resolution": "repair", "cost": cost})
    assert resolved.status_code == 200, resolved.text
    return sold.json(), resolved.json()


async def _pnl(client, headers, **params) -> dict:
    report = await client.get("/api/v1/reports/profit-loss", headers=headers, params=params)
    assert report.status_code == 200, report.text
    return report.json()


@pytest.mark.asyncio
async def test_supplier_credit_reduces_net_warranty_cost() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Supplier Credit", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            order, claim = await _sold_serial_with_repair_claim(client, headers, store_headers)

            gross = Decimal(str(order["total"])) - Decimal("600.00")
            before = await _pnl(client, headers)
            assert Decimal(before["warranty_claims"]) == Decimal("180.00")
            assert Decimal(before["warranty_supplier_credits"]) == Decimal("0.00")
            assert Decimal(before["contribution_profit"]) == gross - Decimal("180.00")

            credited = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/supplier-credit",
                headers=store_headers,
                json={"amount": "100.00", "note": "RMA #44"},
            )
            assert credited.status_code == 200, credited.text
            body = credited.json()
            assert Decimal(str(body["supplier_credit"])) == Decimal("100.00")
            assert body["supplier_credit_at"]

            after = await _pnl(client, headers)
            # The gross expense stays where it was incurred; the credit offsets it.
            assert Decimal(after["warranty_claims"]) == Decimal("180.00")
            assert Decimal(after["warranty_supplier_credits"]) == Decimal("100.00")
            assert Decimal(after["contribution_profit"]) == gross - Decimal("80.00")
            assert Decimal(after["net_profit"]) == gross - Decimal("80.00")
            assert sum(Decimal(point["net_profit"]) for point in after["series"]) == Decimal(after["net_profit"])

            summary = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            assert summary["warranty_claim_count"] == 1
            assert Decimal(str(summary["warranty_claim_cost"])) == Decimal("80.00")

            # Correcting the credit replaces it rather than adding to it.
            corrected = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/supplier-credit",
                headers=store_headers,
                json={"amount": "120.00"},
            )
            assert corrected.status_code == 200, corrected.text
            assert Decimal(str(corrected.json()["supplier_credit"])) == Decimal("120.00")
            final = await _pnl(client, headers)
            assert Decimal(final["warranty_supplier_credits"]) == Decimal("120.00")
            assert Decimal(final["contribution_profit"]) == gross - Decimal("60.00")
            assert any(event["note"] and "Supplier credit" in event["note"] for event in corrected.json()["events"])
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_supplier_credit_guards_and_zero_clears_it() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Credit Guards", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            number = f"SN-{uuid.uuid4().hex[:10]}"
            added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [{"serial_number": number, "cost_price": "600.00"}]})
            serial = next(row for row in added.json() if row["serial_number"] == number)
            await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [number]}], "payment_method": "cash"})

            claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial["id"], "issue": "Fan"})
            claim_id = claim.json()["id"]
            # Not resolved yet.
            early = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "50.00"})
            assert early.status_code == 400, early.text

            await client.post(f"/api/v1/warranty-claims/{claim_id}/decide", headers=store_headers, json={"approve": True, "resolution": "repair"})
            still_open = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "50.00"})
            assert still_open.status_code == 400, still_open.text

            await client.post(f"/api/v1/warranty-claims/{claim_id}/resolve", headers=store_headers, json={"resolution": "repair", "cost": "180.00"})

            future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
            ahead = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "50.00", "received_at": future})
            assert ahead.status_code == 400, ahead.text
            assert "future" in ahead.json()["detail"].lower()

            long_ago = (date.today() - timedelta(days=10)).isoformat()
            stale = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "50.00", "received_at": long_ago})
            assert stale.status_code == 400, stale.text

            negative = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "-5.00"})
            assert negative.status_code == 422, negative.text

            # A zero credit reverses the earlier one.
            await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "50.00"})
            cleared = await client.post(f"/api/v1/warranty-claims/{claim_id}/supplier-credit", headers=store_headers, json={"amount": "0"})
            assert cleared.status_code == 200, cleared.text
            assert Decimal(str(cleared.json()["supplier_credit"])) == Decimal("0.00")
            assert cleared.json()["supplier_credit_at"] is None
            pnl = await _pnl(client, headers)
            assert Decimal(pnl["warranty_supplier_credits"]) == Decimal("0.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_supplier_credit_is_recognised_when_received() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Credit Period", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            _, claim = await _sold_serial_with_repair_claim(client, headers, store_headers)

            earlier = (datetime.now(timezone.utc).date() - timedelta(days=3)).isoformat()
            credited = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/supplier-credit",
                headers=store_headers,
                json={"amount": "100.00", "received_at": earlier},
            )
            assert credited.status_code == 200, credited.text

            # The credit reports on its own day ...
            past = await _pnl(client, headers, from_date=earlier, to_date=earlier)
            assert Decimal(past["warranty_claims"]) == Decimal("0.00")
            assert Decimal(past["warranty_supplier_credits"]) == Decimal("100.00")
            assert Decimal(past["contribution_profit"]) == Decimal("100.00")

            # ... while the claim's cost stays on the day it was resolved.
            today = (datetime.now(timezone.utc).date()).isoformat()
            current = await _pnl(client, headers, from_date=today, to_date=today)
            assert Decimal(current["warranty_claims"]) == Decimal("180.00")
            assert Decimal(current["warranty_supplier_credits"]) == Decimal("0.00")
            assert Decimal(current["contribution_profit"]) == Decimal(current["gross_profit"]) - Decimal("180.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])
