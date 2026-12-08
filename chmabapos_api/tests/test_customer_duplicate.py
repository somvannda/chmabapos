"""Duplicate customer records are refused when both phone and email match."""
from __future__ import annotations

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from tests.test_lifecycle import cleanup_company, register_and_setup


@pytest.mark.asyncio
async def test_same_phone_and_email_is_a_conflict() -> None:
    company_id = None
    email = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            ctx = await register_and_setup(client, "Dup Customer Store", "Main", plan="starter", email_prefix="dup-cust")
            email, company_id = ctx["email"], ctx["company_id"]
            headers = ctx["store_headers"]
            first = await client.post("/api/v1/customers", headers=headers, json={"name": "Dara", "phone": "+855100000099", "email": "dara@example.com"})
            assert first.status_code == 201, first.text
            second = await client.post("/api/v1/customers", headers=headers, json={"name": "Dara Two", "phone": "+855100000099", "email": "DARA@example.com"})
            assert second.status_code == 409, second.text
    finally:
        if company_id:
            await cleanup_company(company_id, [email] if email else [])
