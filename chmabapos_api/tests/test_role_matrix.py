"""Every role against the same endpoints.

`test_sales_role_guard.py` and `test_permission_gaps.py` proved individual
findings. This keeps the whole decision table in one place: owner, manager,
cashier, inventory manager and a limited custom role all call the same routes,
so a guard that drifts for one role fails here.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup

ROLES = ("owner", "manager", "cashier", "inventory_manager", "custom")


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


def _matches(status: int, expected) -> bool:
    if expected == "not_403":
        return status != 403
    return status == expected


@pytest.mark.asyncio
async def test_every_role_against_the_same_endpoints() -> None:
    company_id = None
    emails: list[str] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Role Matrix", "Main", plan="pro", email_prefix="role-matrix")
            company_id = ctx["company_id"]
            emails.append(ctx["email"])
            owner = ctx["store_headers"]
            store_id = ctx["store_id"]

            product = await client.post(
                "/api/v1/products",
                headers=owner,
                json={"name": "Matrix Item", "sku": f"RM-{uuid.uuid4().hex[:8]}", "price": "10.00", "opening_stock": 100},
            )
            assert product.status_code == 201, product.text
            product_id = product.json()["id"]

            headers = {"owner": owner}
            for role in ("manager", "cashier", "inventory_manager"):
                headers[role], email = await _invite(client, owner, store_id, role, f"matrix-{role}")
                emails.append(email)

            auditor = await client.post(
                "/api/v1/roles",
                headers=owner,
                json={"name": "QA Auditor", "permissions": ["catalog.view", "inventory.view", "orders.view"]},
            )
            assert auditor.status_code == 201, auditor.text
            headers["custom"], email = await _invite(client, owner, store_id, auditor.json()["key"], "matrix-custom")
            emails.append(email)

            paid = await client.post(
                "/api/v1/orders",
                headers=owner,
                json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
            )
            assert paid.status_code == 201, paid.text
            paid_id = paid.json()["id"]
            paid_detail = (await client.get(f"/api/v1/orders/{paid_id}", headers=owner)).json()
            paid_item = paid_detail["items"][0]["id"]

            async def sale(role: str):
                return await client.post(
                    "/api/v1/orders",
                    headers=headers[role],
                    json={"items": [{"product_id": product_id, "quantity": 1}], "payment_method": "cash"},
                )

            async def create_product(role: str):
                return await client.post(
                    "/api/v1/products",
                    headers=headers[role],
                    json={"name": f"Matrix by {role}", "sku": f"RMP-{role}-{uuid.uuid4().hex[:6]}", "price": "1.00"},
                )

            async def adjust_inventory(role: str):
                return await client.patch(
                    f"/api/v1/inventory/{product_id}",
                    headers=headers[role],
                    json={"quantity": 50, "reason": "qa_role_matrix"},
                )

            async def supplier_prices(role: str):
                return await client.get(f"/api/v1/products/{product_id}/supplier-prices", headers=headers[role])

            async def margin(role: str):
                return await client.get("/api/v1/reports/margin", headers=headers[role])

            async def summary(role: str):
                return await client.get("/api/v1/reports/summary", headers=headers[role])

            async def consolidated(role: str):
                return await client.get("/api/v1/reports/consolidated", headers=headers[role])

            async def team(role: str):
                return await client.get("/api/v1/team", headers=headers[role])

            async def create_role(role: str):
                return await client.post(
                    "/api/v1/roles",
                    headers=headers[role],
                    json={"name": f"Role by {role}", "permissions": []},
                )

            async def refund(role: str):
                return await client.post(
                    f"/api/v1/orders/{paid_id}/refund",
                    headers=headers[role],
                    json={
                        "method": "cash",
                        "items": [{"product_id": product_id, "order_item_id": paid_item, "quantity": 1}],
                    },
                )

            cases = [
                ("sale", sale, {"owner": 201, "manager": 201, "cashier": 201, "inventory_manager": 403, "custom": 403}),
                ("create product", create_product, {"owner": 201, "manager": 201, "cashier": 403, "inventory_manager": 201, "custom": 403}),
                ("adjust inventory", adjust_inventory, {"owner": 200, "manager": 200, "cashier": 403, "inventory_manager": 200, "custom": 403}),
                ("supplier prices", supplier_prices, {"owner": 200, "manager": 200, "cashier": 403, "inventory_manager": 200, "custom": 403}),
                ("margin report", margin, {"owner": 200, "manager": 200, "cashier": 403, "inventory_manager": 200, "custom": 403}),
                ("summary", summary, {role: 200 for role in ROLES}),
                ("consolidated", consolidated, {"owner": 200, "manager": 200, "cashier": 403, "inventory_manager": 403, "custom": 403}),
                ("team", team, {"owner": 200, "manager": 403, "cashier": 403, "inventory_manager": 403, "custom": 403}),
                ("create role", create_role, {"owner": 201, "manager": 403, "cashier": 403, "inventory_manager": 403, "custom": 403}),
                ("refund", refund, {"owner": "not_403", "manager": "not_403", "cashier": 403, "inventory_manager": 403, "custom": 403}),
            ]

            mismatches = []
            for label, call, expected in cases:
                for role in ROLES:
                    response = await call(role)
                    if not _matches(response.status_code, expected[role]):
                        mismatches.append(
                            f"{label}: {role} expected {expected[role]}, got {response.status_code} {response.text[:120]}"
                        )
            assert not mismatches, "\n".join(mismatches)
    finally:
        if company_id:
            await cleanup_company(company_id, emails)
