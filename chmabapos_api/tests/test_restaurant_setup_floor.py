"""A new restaurant workspace starts with a usable floor."""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company


@pytest.mark.asyncio
async def test_restaurant_setup_seeds_an_area_and_table() -> None:
    email = f"rest-floor-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            reg = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Floor Owner", "password": "strong-password"})
            assert reg.status_code == 201, reg.text
            await client.post("/api/v1/auth/verify-email", json={"token": reg.json()["dev_verification_token"]})
            login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            setup = await client.post(
                "/api/v1/workspaces/setup",
                headers=headers,
                json={"company_name": "Floor Co", "store_name": "Main", "currency_code": "USD", "vertical": "restaurant", "plan_code": "starter"},
            )
            assert setup.status_code == 201, setup.text
            body = setup.json()
            company_id = body["company"]["id"]
            await client.post(f"/api/v1/mock/chamabapay/{body['billing_payment']['external_id']}/complete")
            store_headers = {**headers, "X-Store-ID": body["store"]["id"]}

            areas = (await client.get("/api/v1/dining/areas", headers=store_headers)).json()
            tables = (await client.get("/api/v1/dining/tables", headers=store_headers)).json()
            assert [area["name"] for area in areas] == ["Main floor"]
            assert [(table["name"], table["seats"]) for table in tables] == [("T1", 4)]

            # The journey points at the floor too, not only the onboarding seed.
            checklist = (await client.get("/api/v1/setup/checklist", headers=store_headers)).json()
            step = next((row for row in checklist["steps"] if row["id"] == "add-tables"), None)
            assert step is not None, checklist
            assert step["done"] is True
            assert step["href"] == "settings"
            assert step["anchor"] == "settings-tables"
    finally:
        if company_id:
            await cleanup_company(company_id, [email])


@pytest.mark.asyncio
async def test_a_retail_workspace_has_no_tables_step() -> None:
    email = f"shop-floor-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            reg = await client.post("/api/v1/auth/register", json={"email": email, "full_name": "Shop Owner", "password": "strong-password"})
            assert reg.status_code == 201, reg.text
            await client.post("/api/v1/auth/verify-email", json={"token": reg.json()["dev_verification_token"]})
            login = await client.post("/api/v1/auth/login", json={"email": email, "password": "strong-password"})
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            setup = await client.post(
                "/api/v1/workspaces/setup",
                headers=headers,
                json={"company_name": "Shop Co", "store_name": "Main", "currency_code": "USD", "vertical": "shop", "plan_code": "starter"},
            )
            assert setup.status_code == 201, setup.text
            body = setup.json()
            company_id = body["company"]["id"]
            await client.post(f"/api/v1/mock/chamabapay/{body['billing_payment']['external_id']}/complete")
            store_headers = {**headers, "X-Store-ID": body["store"]["id"]}

            checklist = (await client.get("/api/v1/setup/checklist", headers=store_headers)).json()
            assert all(row["id"] != "add-tables" for row in checklist["steps"]), checklist
    finally:
        if company_id:
            await cleanup_company(company_id, [email])
