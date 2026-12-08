"""Role guards added by the route/permission matrix review.

These cover the gaps the matrix found: routes that mutate sales-adjacent data or
expose supplier cost without a role decision.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


async def _invite(client: AsyncClient, owner_headers: dict, store_id: str, role: str, prefix: str) -> tuple[dict, str]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    invite = await client.post(
        "/api/v1/team/invitations",
        headers=owner_headers,
        json={"email": email, "role": role, "store_ids": [store_id]},
    )
    assert invite.status_code == 201, invite.text
    accepted = await client.post(
        "/api/v1/team/invitations/accept",
        json={"token": invite.json()["dev_invitation_token"], "full_name": prefix, "password": "strong-password"},
    )
    assert accepted.status_code == 200, accepted.text
    return {"Authorization": f"Bearer {accepted.json()['access_token']}", "X-Store-ID": store_id}, email


@pytest.mark.asyncio
async def test_sales_adjacent_routes_are_role_guarded() -> None:
    company_id = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Matrix Guard Store", "Main", plan="pro", email_prefix="matrix-guard")
            company_id = ctx["company_id"]
            emails.append(ctx["email"])
            owner = ctx["store_headers"]
            product = (
                await client.post(
                    "/api/v1/products",
                    headers=owner,
                    json={"name": "Matrix Item", "sku": f"MG-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 5},
                )
            ).json()
            order = await client.post(
                "/api/v1/orders",
                headers=owner,
                json={"items": [{"product_id": product["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text
            order_id = order.json()["id"]

            cashier, cashier_email = await _invite(client, owner, ctx["store_id"], "cashier", "matrix-cashier")
            inventory, inventory_email = await _invite(client, owner, ctx["store_id"], "inventory_manager", "matrix-inventory")
            emails.extend([cashier_email, inventory_email])

            # Supplier cost is purchasing data, not cashier data.
            assert (await client.get(f"/api/v1/products/{product['id']}/supplier-prices", headers=cashier)).status_code == 403
            assert (await client.get(f"/api/v1/products/{product['id']}/supplier-prices", headers=inventory)).status_code == 200

            # Consolidated reporting stays with owners and managers.
            assert (await client.get("/api/v1/reports/consolidated", headers=cashier)).status_code == 403
            assert (await client.get("/api/v1/reports/consolidated", headers=inventory)).status_code == 403
            assert (await client.get("/api/v1/reports/consolidated", headers=owner)).status_code == 200

            # A cashier may reschedule a pickup (sales surface); an inventory
            # manager may not touch a sale at all.
            pickup = {"pickup_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()}
            cashier_pickup = await client.patch(f"/api/v1/orders/{order_id}/pickup", headers=cashier, json=pickup)
            assert cashier_pickup.status_code != 403, cashier_pickup.text
            assert (await client.patch(f"/api/v1/orders/{order_id}/pickup", headers=inventory, json=pickup)).status_code == 403

            # Emailing a receipt is part of selling.
            assert (await client.post(f"/api/v1/orders/{order_id}/email-receipt", headers=inventory)).status_code == 403
            assert (await client.post(f"/api/v1/orders/{order_id}/email-receipt", headers=cashier)).status_code != 403

            # Custom roles are an owner/team-manager surface.
            assert (
                await client.post("/api/v1/roles", headers=cashier, json={"name": "Nope", "permissions": ["catalog.view"]})
            ).status_code == 403
    finally:
        if company_id:
            await cleanup_company(company_id, emails)
