from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from app.db import SessionLocal
from app.main import app


@pytest.mark.asyncio
async def test_setup_checklist_reflects_vertical_and_progress() -> None:
    email = f"checklist-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            register = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Checklist Owner", "password": "strong-password"})
            assert register.status_code == 201
            await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
            login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

            setup = await client.post(
                "/api/v1/workspaces/setup",
                headers=headers,
                json={"company_name": "Checklist Electronics", "store_name": "Main", "currency_code": "USD", "plan_code": "free", "vertical": "electronics", "team_size_band": "2-10"},
            )
            assert setup.status_code == 201
            company_id = setup.json()["company"]["id"]

            res = await client.get("/api/v1/setup/checklist", headers=headers)
            assert res.status_code == 200
            body = res.json()
            # Free has no shifts or staff accounts, so neither may be asked for: a
            # step the API refuses would keep the shop below 100% forever.
            assert [step["id"] for step in body["steps"]] == ["first-sale", "add-product", "store-details", "payments"]
            assert body["completed"] == 0
            assert body["goal"] == "first_sale"
            assert body["next_step_id"] == "first-sale"
            # A first sale comes first so the owner sees the register work before
            # entering their own catalogue.
            first = body["steps"][0]
            assert first["id"] == "first-sale"
            assert first["done"] is False
            # Seeded sample products do not count as "added a product".
            add_product = next(step for step in body["steps"] if step["id"] == "add-product")
            # Wording adapts to the business type.
            assert add_product["title"] == "Add products with serial numbers"
            assert add_product["done"] is False
            assert add_product["article_id"] == "getting-started.add-products"

            # A brand-new workspace is seeded with sellable demo items, flagged
            # so they never count as the merchant's own catalogue.
            store_id = setup.json()["store"]["id"]
            products = await client.get("/api/v1/products", headers={**headers, "X-Store-ID": store_id}, params={"active_only": False})
            assert products.status_code == 200
            rows = products.json()
            assert rows, "a new workspace should be seeded with sample products"
            assert all(row["is_sample"] is True for row in rows)
            assert all(row["name"].startswith("Sample") for row in rows)

            # Removing the samples deletes untouched ones and empties the list.
            cleared = await client.post("/api/v1/workspace/sample-products/clear", headers=headers)
            assert cleared.status_code == 200
            cleared_body = cleared.json()
            assert cleared_body["deleted"] == len(rows)
            assert cleared_body["deactivated"] == 0
            after = await client.get("/api/v1/products", headers={**headers, "X-Store-ID": store_id}, params={"active_only": False})
            assert after.json() == []
    finally:
        async with SessionLocal() as db:
            if company_id:
                parameters = {"company_id": company_id}
                statements = [
                    "DELETE FROM membership_stores USING memberships WHERE membership_stores.membership_id=memberships.id AND memberships.company_id=:company_id",
                    "DELETE FROM memberships WHERE company_id=:company_id",
                    "DELETE FROM company_currencies WHERE company_id=:company_id",
                    "DELETE FROM categories WHERE company_id=:company_id",
                    "DELETE FROM stores WHERE company_id=:company_id",
                    "DELETE FROM subscriptions WHERE company_id=:company_id",
                    "DELETE FROM companies WHERE id=:company_id",
                ]
                for statement in statements:
                    await db.execute(text(statement), parameters)
            await db.execute(text("DELETE FROM email_verification_tokens WHERE user_id IN (SELECT id FROM users WHERE email=:email)"), {"email": email})
            await db.execute(text("DELETE FROM users WHERE email=:email"), {"email": email})
            await db.commit()


@pytest.mark.asyncio
async def test_clear_sample_products_deactivates_sold_samples() -> None:
    email = f"sample-clear-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            register = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Sample Owner", "password": "strong-password"})
            assert register.status_code == 201
            await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
            login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            setup = await client.post(
                "/api/v1/workspaces/setup",
                headers=headers,
                json={"company_name": "Sample Clear Store", "store_name": "Main", "currency_code": "USD", "plan_code": "free", "vertical": "shop"},
            )
            assert setup.status_code == 201
            company_id = setup.json()["company"]["id"]
            store_id = setup.json()["store"]["id"]
            store_headers = {**headers, "X-Store-ID": store_id}
            samples = (await client.get("/api/v1/products", headers=store_headers, params={"active_only": False})).json()
            assert len(samples) >= 2
            sold = samples[0]
            order = await client.post(
                "/api/v1/orders",
                headers=store_headers,
                json={"items": [{"product_id": sold["id"], "quantity": 1}], "payment_method": "cash"},
            )
            assert order.status_code == 201, order.text

            cleared = await client.post("/api/v1/workspace/sample-products/clear", headers=headers)
            assert cleared.status_code == 200
            body = cleared.json()
            # The sold sample is kept (deactivated); the rest are deleted.
            assert body["deactivated"] == 1
            assert body["deleted"] == len(samples) - 1

            remaining = (await client.get("/api/v1/products", headers=store_headers, params={"active_only": False})).json()
            sold_rows = [row for row in remaining if row["id"] == sold["id"]]
            assert len(sold_rows) == 1 and sold_rows[0]["is_active"] is False
    finally:
        async with SessionLocal() as db:
            if company_id:
                parameters = {"company_id": company_id}
                statements = [
                    "DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id))",
                    "DELETE FROM orders WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM notifications USING stores WHERE notifications.store_id = stores.id AND stores.company_id=:company_id",
                    "DELETE FROM stock_movements WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM inventory_balances WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM products WHERE company_id=:company_id",
                    "DELETE FROM membership_stores USING memberships WHERE membership_stores.membership_id=memberships.id AND memberships.company_id=:company_id",
                    "DELETE FROM memberships WHERE company_id=:company_id",
                    "DELETE FROM company_currencies WHERE company_id=:company_id",
                    "DELETE FROM categories WHERE company_id=:company_id",
                    "DELETE FROM stores WHERE company_id=:company_id",
                    "DELETE FROM subscriptions WHERE company_id=:company_id",
                    "DELETE FROM companies WHERE id=:company_id",
                ]
                for statement in statements:
                    await db.execute(text(statement), parameters)
            await db.execute(text("DELETE FROM email_verification_tokens WHERE user_id IN (SELECT id FROM users WHERE email=:email)"), {"email": email})
            await db.execute(text("DELETE FROM users WHERE email=:email"), {"email": email})
            await db.commit()


@pytest.mark.asyncio
async def test_setup_checklist_adapts_to_onboarding_answers() -> None:
    email = f"checklist-bands-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            register = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Bands Owner", "password": "strong-password"})
            assert register.status_code == 201
            await client.post("/api/v1/auth/verify-email", json={"token": register.json()["dev_verification_token"]})
            login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            setup = await client.post(
                "/api/v1/workspaces/setup",
                headers=headers,
                json={"company_name": "Bands Multi", "store_name": "Main", "currency_code": "USD", "plan_code": "free", "vertical": "general", "store_count_band": "2-5", "team_size_band": "1"},
            )
            assert setup.status_code == 201
            company_id = setup.json()["company"]["id"]

            body = (await client.get("/api/v1/setup/checklist", headers=headers)).json()
            ids = [step["id"] for step in body["steps"]]
            # Free is one store, so a second one is not a setup step until they
            # upgrade; a solo merchant is not nudged to invite a team.
            assert "add-store" not in ids
            assert "team" not in ids
            assert body["goal"] == "first_sale"
            assert body["next_step_id"] == "first-sale"
    finally:
        async with SessionLocal() as db:
            if company_id:
                parameters = {"company_id": company_id}
                statements = [
                    "DELETE FROM order_items WHERE order_id IN (SELECT id FROM orders WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id))",
                    "DELETE FROM orders WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM notifications USING stores WHERE notifications.store_id = stores.id AND stores.company_id=:company_id",
                    "DELETE FROM stock_movements WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM inventory_balances WHERE store_id IN (SELECT id FROM stores WHERE company_id=:company_id)",
                    "DELETE FROM products WHERE company_id=:company_id",
                    "DELETE FROM membership_stores USING memberships WHERE membership_stores.membership_id=memberships.id AND memberships.company_id=:company_id",
                    "DELETE FROM memberships WHERE company_id=:company_id",
                    "DELETE FROM company_currencies WHERE company_id=:company_id",
                    "DELETE FROM categories WHERE company_id=:company_id",
                    "DELETE FROM stores WHERE company_id=:company_id",
                    "DELETE FROM subscriptions WHERE company_id=:company_id",
                    "DELETE FROM companies WHERE id=:company_id",
                ]
                for statement in statements:
                    await db.execute(text(statement), parameters)
            await db.execute(text("DELETE FROM email_verification_tokens WHERE user_id IN (SELECT id FROM users WHERE email=:email)"), {"email": email})
            await db.execute(text("DELETE FROM users WHERE email=:email"), {"email": email})
            await db.commit()


@pytest.mark.asyncio
async def test_setup_steps_follow_the_plan_and_the_store_bands(monkeypatch) -> None:
    from types import SimpleNamespace

    from app.api import v1
    from app.billing import STORE_COUNT_BANDS

    async def steps_for(capabilities: dict, max_stores: int, store_band: str, address: str | None) -> dict[str, bool]:
        async def entitlement(_db, _company_id):
            return SimpleNamespace(plan=SimpleNamespace(capabilities=capabilities, max_stores=max_stores))

        monkeypatch.setattr(v1, "load_entitlement", entitlement)
        company = SimpleNamespace(id=uuid.uuid4(), vertical="shop", aba_payway_link=None)
        store = SimpleNamespace(
            id=uuid.uuid4(), address=address, aba_payway_link="https://link.payway.com.kh/x",
            preferences={"onboarding_profile": {"store_count_band": store_band, "team_size_band": "2-8"}},
        )
        async with SessionLocal() as db:
            return {step.id: step.done for step in await v1._build_setup_steps(db, company, store)}

    paid = {"shift_management": True, "roles_permissions": True}
    # Every band the signup form can send that means "more than one" shows the step.
    for band, stores in STORE_COUNT_BANDS.items():
        assert ("add-store" in await steps_for(paid, 10, band, None)) is (stores > 1), band
    full = await steps_for(paid, 2, "2", "12 Street 240")
    assert {"open-shift", "team", "add-store"} <= full.keys()
    assert full["store-details"] is True
    assert full["payments"] is True, "a store's own link counts too"
    free = await steps_for({}, 1, "3-5", "   ")
    assert list(free) == ["first-sale", "add-product", "store-details", "payments"]
    assert free["store-details"] is False
