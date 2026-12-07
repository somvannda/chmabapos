"""Cohort activation funnel: one denominator, monotonic stages.

Also covers the stage drilldown: why a stage leaks (validation/network/click/
dwell friction and abandon-survey answers) and which sessions stopped there,
including the ordered timeline.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from app.db import SessionLocal
from app.main import app
from app.models import AnalyticsEvent
from app.services.activation import _row_timestamps, _wilson, build_funnel
from tests.test_admin_funnel import cleanup, create_free_workspace, login_headers, promote_to_admin
from tests.test_telemetry import _batch, _event

STAGE_KEYS = [
    "account_created",
    "email_verified",
    "first_login",
    "setup_opened",
    "setup_company",
    "setup_questions",
    "setup_plan",
    "workspace_created",
    "first_product",
    "shift_opened",
    "first_sale",
    "second_sale",
]


async def test_journey_funnel_requires_platform_admin() -> None:
    email = f"journey-denied-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, headers = await create_free_workspace(client, email)
            company_id = workspace["company"]["id"]
            denied = await client.get("/api/v1/admin/journeys/funnel", headers=headers)
        assert denied.status_code == 403
    finally:
        await cleanup(email, company_id)


async def test_journey_funnel_is_monotonic_and_uses_one_cohort() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, workspace, headers = await _new_workspace(client, "journey")
            merchant_company_id = workspace["company"]["id"]
            store_id = workspace["store"]["id"]
            product = await client.post(
                "/api/v1/products",
                headers={**headers, "X-Store-ID": store_id},
                json={
                    "name": "Journey Widget",
                    "sku": f"JW-{uuid.uuid4().hex[:8]}",
                    "price": "5.00",
                    "opening_stock": 2,
                },
            )
            assert product.status_code == 201
            for _ in range(2):
                order = await client.post(
                    "/api/v1/orders",
                    headers={**headers, "X-Store-ID": store_id},
                    json={
                        "items": [{"product_id": product.json()["id"], "quantity": 1}],
                        "payment_method": "cash",
                    },
                )
                assert order.status_code == 201

            # The operator is a separate account: platform staff must not enter
            # the cohort, so promoting the merchant itself would hide it.
            operator_email, operator_workspace, _ = await _new_workspace(client, "journey-operator")
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            response = await client.get(
                "/api/v1/admin/journeys/funnel", headers=admin_headers, params={"days": 30}
            )

        assert response.status_code == 200
        data = response.json()
        assert data["cohort"] == "signups"
        assert data["total"] >= 1
        assert isinstance(data["sample_too_small"], bool)
        assert isinstance(data["min_cohort"], int) and data["min_cohort"] > 0
        assert isinstance(data["mature_total"], int)
        assert 0 <= data["mature_total"] <= data["total"]
        assert data["maturity_days"] == 7
        assert [stage["key"] for stage in data["stages"]] == STAGE_KEYS

        counts = [stage["count"] for stage in data["stages"]]
        assert counts == sorted(counts, reverse=True), counts

        first = data["stages"][0]
        assert first["from_previous"] is None
        assert first["from_start"] == 1
        assert first["count"] == data["total"]

        by_key = {stage["key"]: stage for stage in data["stages"]}
        assert by_key["workspace_created"]["count"] >= 1
        assert by_key["first_product"]["count"] >= 1
        assert by_key["first_sale"]["count"] >= 1
        # Two paid orders is a second sale, timed by the second order.
        assert by_key["second_sale"]["count"] >= 1
        assert by_key["second_sale"]["median_seconds"] is not None
        # A browser-only stage explains the journey but is not a conversion.
        assert by_key["setup_opened"]["authoritative"] is False
        assert by_key["workspace_created"]["authoritative"] is True

        # A sale proves the shift even when no shift event arrived, and that
        # carried-forward count is reported as inferred, not measured.
        assert by_key["shift_opened"]["inferred"] >= 1

        previous: int | None = None
        for stage in data["stages"]:
            assert stage["observed"] + stage["inferred"] == stage["count"]
            assert stage["not_reached"] == data["total"] - stage["count"]
            assert 0 <= stage["not_reached_mature"] <= stage["not_reached"]
            assert isinstance(stage["sample_too_small"], bool)
            if stage["from_start"] is not None:
                assert stage["ci_low"] is not None and stage["ci_high"] is not None
                assert 0.0 <= stage["ci_low"] <= stage["from_start"] <= stage["ci_high"] <= 1.0
            expected = max(previous - stage["count"], 0) if previous is not None else 0
            assert stage["stalled"] == expected, (stage["key"], stage["stalled"], expected)
            assert stage["median_seconds"] is None or stage["median_seconds"] >= 0
            previous = stage["count"]
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await cleanup(email, company_id)


async def test_journey_funnel_counts_a_signup_without_a_workspace() -> None:
    """The top of the funnel must be able to fail.

    The old cohort was companies-with-an-owner, so account/verify/login/setup
    were 100% by construction. A verified, signed-in account that never creates a
    workspace has to enter the cohort and never reach ``workspace_created``.
    """
    email = f"journey-noshop-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with SessionLocal() as db:
            before = await build_funnel(db, days=2)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            register = await client.post(
                "/api/v1/auth/register",
                json={"email": email, "full_name": "No Shop", "password": "strong-password"},
            )
            assert register.status_code == 201
            verified = await client.post(
                "/api/v1/auth/verify-email",
                json={"token": register.json()["dev_verification_token"]},
            )
            assert verified.status_code == 200
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "strong-password"},
            )
            assert login.status_code == 200
        async with SessionLocal() as db:
            after = await build_funnel(db, days=2)

        before_by_key = {stage["key"]: stage for stage in before["stages"]}
        after_by_key = {stage["key"]: stage for stage in after["stages"]}
        assert after["total"] == before["total"] + 1
        assert after_by_key["account_created"]["count"] == before_by_key["account_created"]["count"] + 1
        assert after_by_key["email_verified"]["count"] == before_by_key["email_verified"]["count"] + 1
        assert after_by_key["first_login"]["count"] == before_by_key["first_login"]["count"] + 1
        assert after_by_key["workspace_created"]["count"] == before_by_key["workspace_created"]["count"]
        assert after_by_key["workspace_created"]["not_reached"] >= 1
    finally:
        await cleanup(email, None)


async def test_journey_funnel_does_not_call_a_fresh_signup_stalled() -> None:
    """A sign-up younger than the maturity window is not a failure yet."""
    email = f"journey-mature-{uuid.uuid4().hex[:10]}@example.com"
    try:
        async with SessionLocal() as db:
            before = await build_funnel(db, days=30)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            register = await client.post(
                "/api/v1/auth/register",
                json={"email": email, "full_name": "Young Shop", "password": "strong-password"},
            )
            assert register.status_code == 201
            verified = await client.post(
                "/api/v1/auth/verify-email",
                json={"token": register.json()["dev_verification_token"]},
            )
            assert verified.status_code == 200
            login = await client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "strong-password"},
            )
            assert login.status_code == 200
        async with SessionLocal() as db:
            young = await build_funnel(db, days=30)
            # Cross the maturity line; the same account becomes judgeable.
            await db.execute(
                text("UPDATE users SET created_at = now() - interval '8 days' WHERE email = :email"),
                {"email": email},
            )
            await db.commit()
            mature = await build_funnel(db, days=30)

        before_by_key = {stage["key"]: stage for stage in before["stages"]}
        young_by_key = {stage["key"]: stage for stage in young["stages"]}
        mature_by_key = {stage["key"]: stage for stage in mature["stages"]}
        # A new sign-up enters the cohort but not the mature count.
        assert young["total"] == before["total"] + 1
        assert young["mature_total"] == before["mature_total"]
        assert mature["mature_total"] == before["mature_total"] + 1
        assert mature["maturity_days"] == 7
        # Once mature, the account is a real "never reached a workspace".
        assert young_by_key["workspace_created"]["count"] == before_by_key["workspace_created"]["count"]
        assert (
            mature_by_key["workspace_created"]["not_reached_mature"]
            == before_by_key["workspace_created"]["not_reached_mature"] + 1
        )
    finally:
        await _purge_analytics(email, None)
        await cleanup(email, None)


async def test_journey_funnel_export_is_a_pii_free_csv() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, workspace, merchant_headers = await _new_workspace(
                client, "journey-export"
            )
            merchant_company_id = workspace["company"]["id"]
            denied = await client.get(
                "/api/v1/admin/journeys/funnel/export", headers=merchant_headers
            )
            assert denied.status_code == 403

            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-export-operator"
            )
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            response = await client.get(
                "/api/v1/admin/journeys/funnel/export",
                headers=admin_headers,
                params={"days": 30},
            )
        assert response.status_code == 200, response.text
        assert response.headers["content-type"].startswith("text/csv")
        assert "attachment" in response.headers["content-disposition"]
        assert ".csv" in response.headers["content-disposition"]

        lines = response.text.strip().splitlines()
        assert lines[0].startswith("stage,label,count,cohort_total,mature_total")
        assert any(line.startswith("account_created,") for line in lines)
        assert any(line.startswith("second_sale,") for line in lines)
        # Stage aggregates only: no emails, company ids or names.
        assert "@" not in response.text
        assert merchant_email not in response.text
        assert merchant_company_id not in response.text
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await cleanup(email, company_id)


async def test_journey_funnel_breakdown_splits_by_company_attribute() -> None:
    cafe_email = ""
    cafe_company = None
    operator_email = ""
    operator_company = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            cafe_email, cafe_workspace, cafe_headers = await _new_workspace(
                client, "journey-breakdown-cafe"
            )
            cafe_company = cafe_workspace["company"]["id"]
            async with SessionLocal() as db:
                await db.execute(
                    text("UPDATE companies SET vertical = 'cafe' WHERE id = :company_id"),
                    {"company_id": cafe_company},
                )
                await db.commit()

            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-breakdown-operator"
            )
            operator_company = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)

            denied = await client.get(
                "/api/v1/admin/journeys/funnel/breakdown", headers=cafe_headers
            )
            response = await client.get(
                "/api/v1/admin/journeys/funnel/breakdown",
                headers=admin_headers,
                params={"by": "vertical", "days": 30},
            )
            invalid = await client.get(
                "/api/v1/admin/journeys/funnel/breakdown",
                headers=admin_headers,
                params={"by": "nope", "days": 30},
            )
        assert denied.status_code == 403
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["by"] == "vertical"
        assert data["min_cohort"] == 50
        groups = {group["key"]: group for group in data["groups"]}
        assert "cafe" in groups
        assert groups["cafe"]["total"] >= 1
        # One workspace in a group is a place to watch, not a finding.
        assert groups["cafe"]["sample_too_small"] is True
        cafe_stages = {stage["key"]: stage for stage in groups["cafe"]["stages"]}
        assert cafe_stages["workspace_created"]["count"] >= 1
        # An unsupported dimension is rejected before the query runs.
        assert invalid.status_code == 422
    finally:
        for email, company_id in (
            (cafe_email, cafe_company),
            (operator_email, operator_company),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)


def test_wilson_interval_makes_a_small_cohort_honest() -> None:
    """1 of 14 is ~7%, but the interval runs from ~1% to ~31%."""
    low, high = _wilson(1, 14)
    assert low is not None and high is not None
    assert 0.0 <= low < (1 / 14) < high <= 1.0
    assert low < 0.05
    assert high > 0.25
    assert _wilson(0, 0) == (None, None)
    full_low, full_high = _wilson(5, 5)
    assert full_low is not None and full_high == 1.0


def test_setup_steps_carry_back_from_a_later_screen() -> None:
    """Reaching the plan screen proves the earlier wizard screens were passed."""
    moment = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
    row = {
        "workspace_at": None,
        "first_sale_at": None,
        "login_at": None,
        "verified_at": None,
        "signup_at": moment - timedelta(minutes=5),
        "is_email_verified": False,
        "setup_at": moment,
        "setup_company_at": None,
        "setup_questions_at": None,
        "setup_plan_at": moment,
        "product_at": None,
        "shift_at": None,
        "second_sale_at": None,
    }
    stamps = _row_timestamps(row)
    assert stamps["setup_plan"] == moment
    assert stamps["setup_questions"] == moment
    assert stamps["setup_company"] == moment
    assert stamps["setup_opened"] == moment
    # Reaching the wizard proves a signed-in session; there is no workspace yet.
    assert stamps["first_login"] == moment
    assert stamps["email_verified"] == moment
    assert stamps["workspace_created"] is None


async def test_paid_order_emits_an_authoritative_milestone() -> None:
    email = f"journey-sale-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, headers = await create_free_workspace(client, email)
            company_id = workspace["company"]["id"]
            store_id = workspace["store"]["id"]
            product = await client.post(
                "/api/v1/products",
                headers={**headers, "X-Store-ID": store_id},
                json={
                    "name": "Paid Milestone Widget",
                    "sku": f"PM-{uuid.uuid4().hex[:8]}",
                    "price": "5.00",
                    "opening_stock": 1,
                },
            )
            assert product.status_code == 201
            order = await client.post(
                "/api/v1/orders",
                headers={**headers, "X-Store-ID": store_id},
                json={
                    "items": [{"product_id": product.json()["id"], "quantity": 1}],
                    "payment_method": "cash",
                },
            )
            assert order.status_code == 201
            assert order.json()["status"] == "paid"

        async with SessionLocal() as db:
            rows = (
                await db.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.company_id == uuid.UUID(company_id),
                        AnalyticsEvent.name == "order.paid",
                    )
                )
            ).scalars().all()

        assert len(rows) == 1
        event = rows[0]
        assert event.source == "api"
        assert event.context == {"authoritative": True}
        assert str(event.store_id) == store_id
        assert event.properties["payment_method"] == "cash"
        assert event.properties["currency"] == "USD"
        assert event.properties["items"] == 1
        assert event.properties["total_bucket"] == "0-10"
        # The milestone describes the sale, never the buyer.
        assert "Paid Milestone" not in str(event.properties)
    finally:
        async with SessionLocal() as db:
            await db.execute(text("DELETE FROM analytics_events WHERE company_id = :company_id"), {"company_id": company_id})
            await db.commit()
        await cleanup(email, company_id)


async def test_journey_health_is_admin_only_and_reports_ingest() -> None:
    email = f"journey-health-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, headers = await create_free_workspace(client, email)
            company_id = workspace["company"]["id"]
            denied = await client.get("/api/v1/admin/journeys/health", headers=headers)
        assert denied.status_code == 403

        await promote_to_admin(email)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            admin_headers = await login_headers(client, email)
            response = await client.get("/api/v1/admin/journeys/health", headers=admin_headers, params={"hours": 24})
        assert response.status_code == 200
        data = response.json()
        assert set(data) >= {"window_hours", "events", "sessions", "users", "last_event_at", "lag_seconds", "partitions"}
        assert data["window_hours"] == 24
        assert data["events"] >= 1
        assert data["partitions"] >= 1
        assert data["lag_seconds"] is None or data["lag_seconds"] >= 0
    finally:
        await cleanup(email, company_id)

async def _purge_analytics(email: str, company_id: str | None) -> None:
    """Remove telemetry rows before the tenant rows they point at disappear."""
    async with SessionLocal() as db:
        if company_id:
            await db.execute(
                text("DELETE FROM analytics_events WHERE company_id = :company_id"),
                {"company_id": company_id},
            )
            await db.execute(
                text("DELETE FROM analytics_sessions WHERE company_id = :company_id"),
                {"company_id": company_id},
            )
        await db.execute(
            text("DELETE FROM analytics_events WHERE user_id IN (SELECT id FROM users WHERE email = :email)"),
            {"email": email},
        )
        await db.execute(
            text("DELETE FROM analytics_sessions WHERE user_id IN (SELECT id FROM users WHERE email = :email)"),
            {"email": email},
        )
        await db.commit()


async def _new_workspace(client: AsyncClient, prefix: str) -> tuple[str, dict, dict]:
    email = f"{prefix}-{uuid.uuid4().hex[:10]}@example.com"
    workspace, headers = await create_free_workspace(client, email)
    return email, workspace, headers


async def _seed_session(client: AsyncClient, headers: dict, events: list[dict]) -> str:
    session_id = str(uuid.uuid4())
    response = await client.post(
        "/api/v1/telemetry/events",
        headers=headers,
        json=_batch(session_id, events),
    )
    assert response.status_code == 202, response.text
    assert response.json()["accepted"] == len(events), response.text
    return session_id


async def test_journey_diagnostics_require_platform_admin() -> None:
    email = f"journey-diagnostics-denied-{uuid.uuid4().hex[:10]}@example.com"
    company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            workspace, headers = await create_free_workspace(client, email)
            company_id = workspace["company"]["id"]
            for url in (
                "/api/v1/admin/journeys/why?stage=account_created",
                "/api/v1/admin/journeys/sessions?stage=account_created",
                f"/api/v1/admin/journeys/sessions/{uuid.uuid4()}",
            ):
                denied = await client.get(url, headers=headers)
                assert denied.status_code == 403, (url, denied.text)
    finally:
        await _purge_analytics(email, company_id)
        await cleanup(email, company_id)


async def test_journey_why_explains_stage_friction() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, merchant_workspace, merchant_headers = await _new_workspace(client, "journey-why")
            merchant_company_id = merchant_workspace["company"]["id"]
            await _seed_session(
                client,
                merchant_headers,
                [
                    _event("ui.form_validation_failed", {"form": "signup", "field": "email", "rule": "required"}, route_key="signup"),
                    _event("ui.form_validation_failed", {"form": "signup", "field": "password", "rule": "min_length"}, route_key="signup"),
                    _event("error.network", {"endpoint_key": "auth.register", "status": 500, "error_code": "server"}, route_key="signup"),
                    _event("ui.dead_click", {"route_key": "signup"}, route_key="signup", element_key="signup.submit"),
                    _event("ui.rage_click", {"route_key": "signup", "clicks": 4}, route_key="signup", element_key="signup.submit"),
                    _event("page.left", {"dwell_ms": 4000, "scroll_pct": 40}, route_key="signup"),
                    _event("page.left", {"dwell_ms": 8000, "scroll_pct": 90}, route_key="signup"),
                ],
            )

            operator_email, operator_workspace, _ = await _new_workspace(client, "journey-why-operator")
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)

            response = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "account_created", "days": 30},
            )
            unknown = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "not_a_stage"},
            )

        assert response.status_code == 200, response.text
        data = response.json()
        assert data["stage"] == "account_created"
        assert data["window_days"] == 30
        assert data["route_keys"] == ["signup", "login"]
        assert set(data) >= {
            "validation_failures",
            "network_failures",
            "dead_clicks",
            "rage_clicks",
            "dwell",
            "sample_events",
            "sample_sessions",
        }

        validation = {(row["form"], row["field"], row["rule"]): row["count"] for row in data["validation_failures"]}
        assert validation[("signup", "email", "required")] >= 1
        assert validation[("signup", "password", "min_length")] >= 1

        network = {(row["route_key"], row["endpoint_key"], row["status"]) for row in data["network_failures"]}
        assert ("signup", "auth.register", "500") in network

        assert any(row["element_key"] == "signup.submit" and row["count"] >= 1 for row in data["dead_clicks"])
        assert any(row["element_key"] == "signup.submit" and row["count"] >= 1 for row in data["rage_clicks"])

        # Two page.left events: 4s and 8s. Median is exact; p90 interpolates.
        assert data["dwell"]["samples"] >= 2
        assert data["dwell"]["median_ms"] == 6000.0
        assert data["dwell"]["p90_ms"] > data["dwell"]["median_ms"]
        assert data["sample_events"] >= 7
        assert data["sample_sessions"] >= 1

        assert unknown.status_code == 400
        detail = unknown.json()["detail"]
        assert "Unknown stage" in detail
        assert "account_created" in detail
    finally:
        if merchant_email:
            await _purge_analytics(merchant_email, merchant_company_id)
            await cleanup(merchant_email, merchant_company_id)
        if operator_email:
            await _purge_analytics(operator_email, operator_company_id)
            await cleanup(operator_email, operator_company_id)


async def test_journey_why_does_not_measure_dwell_on_the_selling_routes() -> None:
    """A cashier leaves the register open; that is not friction."""
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, merchant_workspace, merchant_headers = await _new_workspace(
                client, "journey-dwell"
            )
            merchant_company_id = merchant_workspace["company"]["id"]
            await _seed_session(
                client,
                merchant_headers,
                [
                    _event("page.left", {"dwell_ms": 2841500}, route_key="pos"),
                    _event("page.left", {"dwell_ms": 4000}, route_key="signup"),
                ],
            )
            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-dwell-operator"
            )
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            selling = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "first_sale", "days": 30},
            )
            signup = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "account_created", "days": 30},
            )
        assert selling.status_code == 200, selling.text
        assert selling.json()["dwell"] == {"median_ms": None, "p90_ms": None, "samples": 0}
        # The event is still sampled; only the dwell interpretation is withheld.
        assert selling.json()["sample_events"] >= 1
        assert signup.status_code == 200, signup.text
        assert signup.json()["dwell"]["samples"] >= 1
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)


async def test_journey_why_groups_abandon_survey_answers() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, merchant_workspace, merchant_headers = await _new_workspace(
                client, "journey-survey"
            )
            merchant_company_id = merchant_workspace["company"]["id"]
            await _seed_session(
                client,
                merchant_headers,
                [
                    # The setup plan step is where "too expensive" is expected.
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "Choose your plan", "answer": "expensive"},
                        route_key="setup.plan",
                    ),
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "Choose your plan", "answer": "expensive"},
                        route_key="setup.plan",
                    ),
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "A few quick questions", "answer": "unclear"},
                        route_key="setup.questions",
                    ),
                    # "Other" arrives as the text the merchant chose to send.
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "A few quick questions", "answer": "Which numbers do you want?"},
                        route_key="setup.questions",
                    ),
                    # An empty answer is not an answer and must not become a bucket.
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "Company details", "answer": "   "},
                        route_key="setup.company",
                    ),
                    # Same event name, outside the stage's routes: out of scope.
                    _event(
                        "onboarding.abandon_survey",
                        {"step_key": "Choose your plan", "answer": "not this stage"},
                        route_key="pos",
                    ),
                ],
            )

            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-survey-operator"
            )
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)

            setup = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "setup_opened", "days": 30},
            )
            # The same event name on a route this stage does not own is excluded.
            products = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "first_product", "days": 30},
            )

        assert setup.status_code == 200, setup.text
        data = setup.json()
        assert data["survey_total"] >= 4
        counts = {row["answer"]: row["count"] for row in data["survey"]}
        assert counts["expensive"] >= 2
        assert counts["unclear"] >= 1
        assert counts["Which numbers do you want?"] >= 1
        assert "" not in counts
        assert "not this stage" not in counts
        # Ranked by count, and never more rows than the cap.
        assert len(data["survey"]) <= 10
        ordered = [row["count"] for row in data["survey"]]
        assert ordered == sorted(ordered, reverse=True)

        assert products.status_code == 200, products.text
        product_data = products.json()
        assert product_data["survey"] == []
        assert product_data["survey_total"] == 0
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)


async def test_second_sale_stage_has_diagnostics() -> None:
    """The repeat-purchase row must open, not 500 on a missing milestone."""
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, workspace, _ = await _new_workspace(client, "journey-second")
            merchant_company_id = workspace["company"]["id"]
            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-second-operator"
            )
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            why = await client.get(
                "/api/v1/admin/journeys/why",
                headers=admin_headers,
                params={"stage": "second_sale", "days": 30},
            )
            sessions = await client.get(
                "/api/v1/admin/journeys/sessions",
                headers=admin_headers,
                params={"stage": "second_sale", "days": 30},
            )
        assert why.status_code == 200, why.text
        assert why.json()["route_keys"] == ["pos", "dashboard", "orders"]
        assert sessions.status_code == 200, sessions.text
        assert sessions.json()["route_keys"] == ["pos", "dashboard", "orders"]
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)


async def _merchant_with_sales_and_pos_session(
    client: AsyncClient, prefix: str, sales: int
) -> tuple[str, str | None, str]:
    """A workspace with ``sales`` paid orders and a session that ends on POS."""
    email, workspace, headers = await _new_workspace(client, prefix)
    company_id = workspace["company"]["id"]
    store_id = workspace["store"]["id"]
    product = await client.post(
        "/api/v1/products",
        headers={**headers, "X-Store-ID": store_id},
        json={
            "name": f"{prefix} item",
            "sku": f"{prefix[:8]}-{uuid.uuid4().hex[:8]}",
            "price": "5.00",
            "opening_stock": sales + 1,
        },
    )
    assert product.status_code == 201, product.text
    for _ in range(sales):
        order = await client.post(
            "/api/v1/orders",
            headers={**headers, "X-Store-ID": store_id},
            json={
                "items": [{"product_id": product.json()["id"], "quantity": 1}],
                "payment_method": "cash",
            },
        )
        assert order.status_code == 201, order.text
    session_id = await _seed_session(
        client,
        headers,
        [_event("page.viewed", {"title_key": "pos.title"}, route_key="pos")],
    )
    return email, company_id, session_id


async def test_second_sale_sessions_exclude_companies_with_two_sales() -> None:
    """A company that already sold twice is not stalled at repeat purchase."""
    rich: tuple[str, str | None, str] = ("", None, "")
    stuck: tuple[str, str | None, str] = ("", None, "")
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            rich = await _merchant_with_sales_and_pos_session(client, "journey-2nd-rich", 2)
            stuck = await _merchant_with_sales_and_pos_session(client, "journey-2nd-stuck", 1)
            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-2nd-operator"
            )
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            response = await client.get(
                "/api/v1/admin/journeys/sessions",
                headers=admin_headers,
                params={"stage": "second_sale", "days": 30, "limit": 200},
            )
        assert response.status_code == 200, response.text
        ids = {row["id"] for row in response.json()["sessions"]}
        assert rich[2] not in ids
        assert stuck[2] in ids
    finally:
        for email, company_id, _ in (rich, stuck):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)
        if operator_email:
            await _purge_analytics(operator_email, operator_company_id)
            await cleanup(operator_email, operator_company_id)


async def test_stalled_merchants_lists_workspaces_without_a_paid_sale() -> None:
    """The rescue list is business rows: sample products do not count."""
    cleanup_targets: list[tuple[str, str | None]] = []
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            empty_email, empty_workspace, _ = await _new_workspace(client, "journey-stalled-empty")
            empty_company = empty_workspace["company"]["id"]
            cleanup_targets.append((empty_email, empty_company))

            product_email, product_workspace, product_headers = await _new_workspace(
                client, "journey-stalled-product"
            )
            product_company = product_workspace["company"]["id"]
            product_store = product_workspace["store"]["id"]
            cleanup_targets.append((product_email, product_company))
            created = await client.post(
                "/api/v1/products",
                headers={**product_headers, "X-Store-ID": product_store},
                json={
                    "name": "Stalled Item",
                    "sku": f"ST-{uuid.uuid4().hex[:8]}",
                    "price": "5.00",
                    "opening_stock": 1,
                },
            )
            assert created.status_code == 201, created.text

            sold_email, sold_workspace, sold_headers = await _new_workspace(
                client, "journey-stalled-sold"
            )
            sold_company = sold_workspace["company"]["id"]
            sold_store = sold_workspace["store"]["id"]
            cleanup_targets.append((sold_email, sold_company))
            sold_product = await client.post(
                "/api/v1/products",
                headers={**sold_headers, "X-Store-ID": sold_store},
                json={
                    "name": "Sold Item",
                    "sku": f"SO-{uuid.uuid4().hex[:8]}",
                    "price": "5.00",
                    "opening_stock": 1,
                },
            )
            assert sold_product.status_code == 201, sold_product.text
            order = await client.post(
                "/api/v1/orders",
                headers={**sold_headers, "X-Store-ID": sold_store},
                json={
                    "items": [{"product_id": sold_product.json()["id"], "quantity": 1}],
                    "payment_method": "cash",
                },
            )
            assert order.status_code == 201, order.text

            operator_email, operator_workspace, _ = await _new_workspace(
                client, "journey-stalled-operator"
            )
            operator_company = operator_workspace["company"]["id"]
            cleanup_targets.append((operator_email, operator_company))
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)
            response = await client.get(
                "/api/v1/admin/journeys/stalled",
                headers=admin_headers,
                params={"days": 1, "limit": 500},
            )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["window_days"] == 1
        rows = {row["company_id"]: row for row in data["merchants"]}
        assert empty_company in rows
        assert rows[empty_company]["stage_key"] == "workspace_created"
        assert rows[empty_company]["owner_email"] == empty_email
        assert product_company in rows
        assert rows[product_company]["stage_key"] == "first_product"
        assert sold_company not in rows
        # Platform staff are excluded from the rescue list as well.
        assert operator_company not in rows
    finally:
        for email, company_id in cleanup_targets:
            await cleanup(email, company_id)


async def test_journey_sessions_list_stalled_and_hide_internal() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    staff_email = ""
    staff_session_id = ""
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, merchant_workspace, merchant_headers = await _new_workspace(client, "journey-stop")
            merchant_company_id = merchant_workspace["company"]["id"]
            merchant_session_id = await _seed_session(
                client,
                merchant_headers,
                [
                    _event("page.viewed", {"title_key": "signup.title"}, route_key="signup"),
                    _event("page.left", {"dwell_ms": 30000}, route_key="signup"),
                ],
            )

            # A staff account is flagged internal at ingest, so it must never
            # appear in a stage's stalled list or open as a timeline.
            staff_email, _, staff_headers = await _new_workspace(client, "journey-stop-staff")
            await promote_to_admin(staff_email)
            staff_headers = await login_headers(client, staff_email)
            staff_session_id = await _seed_session(
                client,
                staff_headers,
                [_event("page.viewed", {"title_key": "signup.title"}, route_key="signup")],
            )

            operator_email, operator_workspace, _ = await _new_workspace(client, "journey-stop-operator")
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)

            response = await client.get(
                "/api/v1/admin/journeys/sessions",
                headers=admin_headers,
                params={"stage": "account_created", "days": 30, "limit": 50},
            )
            limited = await client.get(
                "/api/v1/admin/journeys/sessions",
                headers=admin_headers,
                params={"stage": "account_created", "days": 30, "limit": 1},
            )
            staff_timeline = await client.get(
                f"/api/v1/admin/journeys/sessions/{staff_session_id}",
                headers=admin_headers,
            )

        assert response.status_code == 200, response.text
        data = response.json()
        assert data["stage"] == "account_created"
        assert data["window_days"] == 30
        assert data["route_keys"] == ["signup", "login"]
        assert data["limit"] == 50

        rows = {row["id"]: row for row in data["sessions"]}
        assert merchant_session_id in rows
        assert staff_session_id not in rows

        row = rows[merchant_session_id]
        assert set(row) == {
            "id",
            "user_id",
            "company_id",
            "started_at",
            "last_seen_at",
            "exit_route",
            "device_type",
            "browser",
            "locale",
            "source",
            "events",
        }
        assert row["company_id"] == merchant_company_id
        assert row["source"] == "web"
        assert row["device_type"] == "desktop"
        assert row["browser"] == "Chrome"
        assert row["locale"] == "en"
        assert row["events"] >= 2
        # The listing never leaks a fingerprint.
        assert "anonymous_id" not in row

        assert limited.status_code == 200
        assert limited.json()["limit"] == 1
        assert len(limited.json()["sessions"]) <= 1

        assert staff_timeline.status_code == 404
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
            (staff_email, None),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)


async def test_journey_session_timeline_is_ordered_and_unknown_is_404() -> None:
    merchant_email = ""
    merchant_company_id = None
    operator_email = ""
    operator_company_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            merchant_email, merchant_workspace, merchant_headers = await _new_workspace(client, "journey-timeline")
            merchant_company_id = merchant_workspace["company"]["id"]
            base = datetime.now(timezone.utc) - timedelta(minutes=10)
            session_id = await _seed_session(
                client,
                merchant_headers,
                [
                    _event(
                        "page.viewed",
                        {"title_key": "signup.title"},
                        occurred_at=base.isoformat(),
                        route_key="signup",
                    ),
                    _event(
                        "ui.form_validation_failed",
                        {"form": "signup", "field": "email", "rule": "required"},
                        occurred_at=(base + timedelta(minutes=2)).isoformat(),
                        route_key="signup",
                    ),
                    _event(
                        "page.left",
                        {"dwell_ms": 12000, "scroll_pct": 55},
                        occurred_at=(base + timedelta(minutes=4)).isoformat(),
                        route_key="signup",
                        element_key="signup.form",
                    ),
                ],
            )

            operator_email, operator_workspace, _ = await _new_workspace(client, "journey-timeline-operator")
            operator_company_id = operator_workspace["company"]["id"]
            await promote_to_admin(operator_email)
            admin_headers = await login_headers(client, operator_email)

            response = await client.get(
                f"/api/v1/admin/journeys/sessions/{session_id}",
                headers=admin_headers,
            )
            missing = await client.get(
                f"/api/v1/admin/journeys/sessions/{uuid.uuid4()}",
                headers=admin_headers,
            )

        assert response.status_code == 200, response.text
        data = response.json()
        assert data["id"] == session_id
        assert data["company_id"] == merchant_company_id
        assert data["truncated"] is False
        assert [event["name"] for event in data["events"]] == [
            "page.viewed",
            "ui.form_validation_failed",
            "page.left",
        ]
        timestamps = [event["occurred_at"] for event in data["events"]]
        assert timestamps == sorted(timestamps)

        last = data["events"][-1]
        assert last["route_key"] == "signup"
        assert last["element_key"] == "signup.form"
        assert last["properties"]["dwell_ms"] == 12000
        assert "anonymous_id" not in data
        for event in data["events"]:
            assert set(event) == {"occurred_at", "name", "route_key", "element_key", "duration_ms", "properties"}

        assert missing.status_code == 404
    finally:
        for email, company_id in (
            (merchant_email, merchant_company_id),
            (operator_email, operator_company_id),
        ):
            if email:
                await _purge_analytics(email, company_id)
                await cleanup(email, company_id)
