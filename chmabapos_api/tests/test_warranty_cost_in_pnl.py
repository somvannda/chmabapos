"""Warranty cost and stock write-offs in the profit-and-loss statement.

Scenario 1: a repair on a unit sold in an earlier period is an expense in the
period the claim is resolved.
Scenario 2: a warranty replacement hands over a stock unit (its cost is warranty
expense), and the returned unit re-enters at zero cost so its resale recovers
only the repair capitalised into it.
Write-offs: scrapping a unit is a loss at its book basis; parking it as defective
is not.
"""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _serial_product(client, headers, store_headers, *, price: str = "1200.00") -> dict:
    category_id = (await client.get("/api/v1/categories", headers=headers)).json()[0]["id"]
    created = await client.post(
        "/api/v1/products",
        headers=store_headers,
        json={"name": f"P&L Serial {uuid.uuid4().hex[:6]}", "sku": f"PS-{uuid.uuid4().hex[:8]}", "price": price, "category_id": category_id, "opening_stock": 0, "track_serials": True},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _add_serial(client, store_headers, product: dict, *, cost: str | None = None, months: int | None = 12) -> dict:
    number = f"SN-{uuid.uuid4().hex[:10]}"
    body: dict = {"serial_number": number}
    if cost is not None:
        body["cost_price"] = cost
    if months is not None:
        body["customer_warranty_months"] = months
    added = await client.post(f"/api/v1/products/{product['id']}/serials", headers=store_headers, json={"serials": [body]})
    assert added.status_code == 201, added.text
    return next(row for row in added.json() if row["serial_number"] == number)


async def _sell(client, store_headers, product: dict, serial_number: str) -> dict:
    sold = await client.post("/api/v1/orders", headers=store_headers, json={"items": [{"product_id": product["id"], "quantity": 1, "serial_numbers": [serial_number]}], "payment_method": "cash"})
    assert sold.status_code == 201, sold.text
    return sold.json()


async def _serial(client, store_headers, product_id: str, serial_number: str) -> dict:
    rows = (await client.get(f"/api/v1/products/{product_id}/serials", headers=store_headers)).json()
    return next(row for row in rows if row["serial_number"] == serial_number)


async def _open_claim(client, store_headers, serial_id: str) -> dict:
    claim = await client.post("/api/v1/warranty-claims", headers=store_headers, json={"serial_id": serial_id, "issue": "Motherboard failure"})
    assert claim.status_code == 201, claim.text
    approved = await client.post(f"/api/v1/warranty-claims/{claim.json()['id']}/decide", headers=store_headers, json={"approve": True, "resolution": "repair"})
    assert approved.status_code == 200, approved.text
    return approved.json()


async def _pnl(client, headers) -> dict:
    report = await client.get("/api/v1/reports/profit-loss", headers=headers)
    assert report.status_code == 200, report.text
    return report.json()


@pytest.mark.asyncio
async def test_repair_expense_lands_in_the_period_it_is_resolved() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "P&L Repair", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, product, cost="600.00")
            order = await _sell(client, store_headers, product, faulty["serial_number"])

            before = await _pnl(client, headers)
            assert Decimal(before["cost_of_goods"]) == Decimal("600.00")
            assert Decimal(before["warranty_claims"]) == Decimal("0.00")
            assert Decimal(before["write_offs"]) == Decimal("0.00")
            assert Decimal(before["gross_profit"]) == Decimal(str(order["total"])) - Decimal("600.00")
            assert Decimal(before["contribution_profit"]) == Decimal(before["gross_profit"])

            claim = await _open_claim(client, store_headers, faulty["id"])
            resolved = await client.post(f"/api/v1/warranty-claims/{claim['id']}/resolve", headers=store_headers, json={"resolution": "repair", "cost": "180.00"})
            assert resolved.status_code == 200, resolved.text

            after = await _pnl(client, headers)
            # The original sale is untouched; the repair is an expense this period.
            assert Decimal(after["cost_of_goods"]) == Decimal("600.00")
            assert Decimal(after["warranty_claims"]) == Decimal("180.00")
            assert Decimal(after["contribution_profit"]) == Decimal(after["gross_profit"]) - Decimal("180.00")
            assert Decimal(after["net_profit"]) == Decimal(after["contribution_profit"])
            assert sum(Decimal(point["net_profit"]) for point in after["series"]) == Decimal(after["net_profit"])
            assert after["gross_margin_percent"] == before["gross_margin_percent"]

            summary = (await client.get("/api/v1/reports/summary", headers=headers)).json()
            assert summary["warranty_claim_count"] == 1
            assert Decimal(str(summary["warranty_claim_cost"])) == Decimal("180.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_replacement_resale_recovers_only_the_repair_cost() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "P&L Recycle", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            faulty = await _add_serial(client, store_headers, product, cost="900.00")
            spare = await _add_serial(client, store_headers, product, cost="950.00")
            first = await _sell(client, store_headers, product, faulty["serial_number"])

            claim = await _open_claim(client, store_headers, faulty["id"])
            replaced = await client.post(
                f"/api/v1/warranty-claims/{claim['id']}/resolve",
                headers=store_headers,
                json={"resolution": "replace", "replacement_serial_id": spare["id"]},
            )
            assert replaced.status_code == 200, replaced.text
            body = replaced.json()
            assert Decimal(str(body["cost"])) == Decimal("950.00")

            returned = await _serial(client, store_headers, product["id"], faulty["serial_number"])
            # The returned unit re-enters at zero basis; its original cost was
            # expensed on the first sale.
            assert returned["status"] == "defective"
            assert Decimal(str(returned["cost_price"])) == Decimal("0.00")
            assert returned["refurb_cost"] is None

            after_swap = await _pnl(client, headers)
            assert Decimal(after_swap["warranty_claims"]) == Decimal("950.00")
            assert Decimal(after_swap["cost_of_goods"]) == Decimal("900.00")

            # Repairing a unit the shop owns capitalises into its basis, and
            # editing the ticket cost never double-counts.
            ticket = await client.post(f"/api/v1/serials/{faulty['id']}/tickets", headers=store_headers, json={"summary": "Board swap", "cost": "100.00"})
            assert ticket.status_code == 201, ticket.text
            assert Decimal(str((await _serial(client, store_headers, product["id"], faulty["serial_number"]))["refurb_cost"])) == Decimal("100.00")
            updated = await client.patch(f"/api/v1/tickets/{ticket.json()['id']}", headers=store_headers, json={"status": "resolved", "cost": "180.00"})
            assert updated.status_code == 200, updated.text
            assert Decimal(str((await _serial(client, store_headers, product["id"], faulty["serial_number"]))["refurb_cost"])) == Decimal("180.00")

            # Put the repaired unit back on the shelf and resell it.
            restored = await client.patch(f"/api/v1/serials/{faulty['id']}", headers=store_headers, json={"status": "in_stock"})
            assert restored.status_code == 200, restored.text
            resale = await _sell(client, store_headers, product, faulty["serial_number"])

            final = await _pnl(client, headers)
            expected_cogs = Decimal("900.00") + Decimal("180.00")
            assert Decimal(final["cost_of_goods"]) == expected_cogs
            expected_revenue = Decimal(str(first["total"])) + Decimal(str(resale["total"]))
            assert Decimal(final["net_revenue"]) == expected_revenue
            assert Decimal(final["gross_profit"]) == expected_revenue - expected_cogs
            assert Decimal(final["warranty_claims"]) == Decimal("950.00")
            # Lifetime profit: 300 on the first sale − 950 replacement + (1200 − 180) resale.
            assert Decimal(final["contribution_profit"]) == expected_revenue - expected_cogs - Decimal("950.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_scrapping_a_unit_is_a_write_off_at_its_basis() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "P&L Scrap", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = await _serial_product(client, headers, store_headers)
            broken = await _add_serial(client, store_headers, product, cost="300.00")

            # Repair cost capitalised, then the unit is beyond repair.
            ticket = await client.post(f"/api/v1/serials/{broken['id']}/tickets", headers=store_headers, json={"summary": "Diagnosis", "cost": "50.00"})
            assert ticket.status_code == 201, ticket.text

            scrapped = await client.patch(f"/api/v1/serials/{broken['id']}", headers=store_headers, json={"status": "scrapped"})
            assert scrapped.status_code == 200, scrapped.text
            body = scrapped.json()
            assert body["status"] == "scrapped"
            assert body["scrapped_at"]
            assert Decimal(str(body["write_off_cost"])) == Decimal("350.00")

            inventory = (await client.get("/api/v1/inventory", headers=store_headers)).json()
            assert Decimal(str(next(row for row in inventory if row["product_id"] == product["id"])["on_hand"])) == Decimal("0")

            pnl = await _pnl(client, headers)
            assert Decimal(pnl["write_offs"]) == Decimal("350.00")
            assert Decimal(pnl["warranty_claims"]) == Decimal("0.00")

            # A defective unit parked for repair is not a loss until it is scrapped.
            second = await _add_serial(client, store_headers, product, cost="200.00")
            parked = await client.patch(f"/api/v1/serials/{second['id']}", headers=store_headers, json={"status": "defective"})
            assert parked.status_code == 200, parked.text
            still = await _pnl(client, headers)
            assert Decimal(still["write_offs"]) == Decimal("350.00")
    finally:
        await cleanup_company(company_id, [email] if email else [])


@pytest.mark.asyncio
async def test_non_serial_stock_adjustment_is_valued_as_a_write_off() -> None:
    company_id: str | None = None
    email: str | None = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "P&L Stock", "Main", plan="starter")
            email, company_id = ctx["email"], ctx["company_id"]
            headers, store_headers = ctx["headers"], ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=store_headers,
                    json={"name": f"P&L Stock {uuid.uuid4().hex[:6]}", "sku": f"PST-{uuid.uuid4().hex[:8]}", "price": "150.00", "cost_price": "100.00", "opening_stock": 5},
                )
            ).json()
            adjusted = await client.patch(f"/api/v1/inventory/{product['id']}", headers=store_headers, json={"quantity": "3", "reason": "Damaged in storage"})
            assert adjusted.status_code == 200, adjusted.text
            assert Decimal(str(adjusted.json()["on_hand"])) == Decimal("3")

            pnl = await _pnl(client, headers)
            assert Decimal(pnl["write_offs"]) == Decimal("200.00")
            assert Decimal(pnl["contribution_profit"]) == Decimal(pnl["gross_profit"]) - Decimal("200.00")
            assert date.today().isoformat() >= pnl["from_date"] <= pnl["to_date"]
    finally:
        await cleanup_company(company_id, [email] if email else [])
