"""Cohort activation funnel: one signup cohort, authoritative milestones.

The funnel is read forward from the *signups* created in the window, so the
question the product actually asks -- "how many verified users never create a
workspace?" -- has a denominator that can fail. An earlier revision cohorted
companies, which made every stage before ``workspace_created`` 100% by
construction: a merchant only entered the cohort after creating the workspace.

Two rules keep the counts honest:

- **Monotonic by construction.** A later stage implies every earlier one. Where
  an explanatory event is missing (an older client, a blocked request) the later
  timestamp is carried backwards. That makes timing conservative, and it is why
  a stage can never be greater than the one before it. Signing in requires a
  verified email (and a Google exchange verifies it), so a later sign-in is also
  valid proof of verification.
- **Observed vs inferred.** Carrying a timestamp backwards proves the merchant
  got past a screen; it does not prove we saw them do it. Each stage reports
  ``observed`` (backed by a row or an event) and ``inferred`` (carried forward),
  so the panel never presents a derived 100% as a measurement.

Staff are excluded once, here: platform-role users, internal email domains, and
invited teammates. The first two mirror the stage drilldowns (a session is
flagged internal at ingest). An invited teammate is excluded only from the
funnel: activation is counted per sign-up and an invited teammate is not a
sign-up, while their session is still a real visit to the route. They are
identified as a non-owner member of a company created before their own account
-- a self-serve merchant creates the company after -- without trusting a client.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.analytics import internal_domains

# A rate over a handful of merchants is a point estimate, not a finding. Below
# this many workspaces the panel says so instead of ranking noise.
MIN_COHORT = 50

# Activation is judged over a week. A sign-up younger than this has not had a
# fair chance, so the panel must not call it stalled yet.
MATURITY_DAYS = 7

_STAGES: tuple[tuple[str, str, bool], ...] = (
    ("account_created", "Account created", True),
    ("email_verified", "Email verified", True),
    ("first_login", "First sign-in", True),
    ("setup_opened", "Setup opened", False),
    ("setup_company", "Company details", False),
    ("setup_questions", "A few quick questions", False),
    ("setup_plan", "Choose a plan", False),
    ("workspace_created", "Workspace created", True),
    ("first_product", "Added first product", True),
    ("shift_opened", "Opened a shift", True),
    ("first_sale", "Made first sale", True),
    ("second_sale", "Made a second sale", True),
)

_SQL = """
WITH signups AS (
    SELECT u.id AS user_id,
           u.created_at AS signup_at,
           u.is_email_verified,
           u.email
    FROM users u
    WHERE u.created_at >= :since
      AND u.platform_role IS NULL
),
owned_companies AS (
    SELECT DISTINCT m.user_id, co.id AS company_id, co.created_at, co.vertical, co.country
    FROM memberships m
    JOIN companies co ON co.id = m.company_id
    JOIN signups s ON s.user_id = m.user_id
    WHERE m.role = 'owner' AND m.status = 'active'
),
invited AS (
    SELECT DISTINCT m.user_id
    FROM memberships m
    JOIN companies co ON co.id = m.company_id
    JOIN signups s ON s.user_id = m.user_id
    WHERE m.role <> 'owner'
      AND co.created_at < s.signup_at
      AND NOT EXISTS (
          SELECT 1 FROM owned_companies oc WHERE oc.user_id = m.user_id
      )
),
cohort AS (
    SELECT s.user_id,
           s.signup_at,
           s.is_email_verified,
           s.email,
           (
               SELECT min(oc.created_at)
               FROM owned_companies oc
               WHERE oc.user_id = s.user_id
           ) AS workspace_at,
           (
               SELECT oc.vertical
               FROM owned_companies oc
               WHERE oc.user_id = s.user_id
               ORDER BY oc.created_at ASC
               LIMIT 1
           ) AS vertical,
           (
               SELECT oc.country
               FROM owned_companies oc
               WHERE oc.user_id = s.user_id
               ORDER BY oc.created_at ASC
               LIMIT 1
           ) AS country
    FROM signups s
    WHERE s.user_id NOT IN (SELECT user_id FROM invited)
),
user_events AS (
    SELECT e.user_id,
           min(e.occurred_at) FILTER (WHERE e.name = 'user.email_verified') AS verified_at,
           min(e.occurred_at) FILTER (WHERE e.name = 'user.logged_in') AS login_at,
           min(e.occurred_at) FILTER (WHERE e.name = 'onboarding.step_viewed') AS setup_at,
           min(e.occurred_at) FILTER (
               WHERE e.name = 'onboarding.step_viewed' AND e.properties->>'step' = '1'
           ) AS setup_company_at,
           min(e.occurred_at) FILTER (
               WHERE e.name = 'onboarding.step_viewed' AND e.properties->>'step' = '2'
           ) AS setup_questions_at,
           min(e.occurred_at) FILTER (
               WHERE e.name = 'onboarding.step_viewed' AND e.properties->>'step' = '3'
           ) AS setup_plan_at
    FROM analytics_events e
    JOIN cohort c ON c.user_id = e.user_id
    GROUP BY e.user_id
),
company_events AS (
    SELECT c.user_id,
           min(e.occurred_at) FILTER (WHERE e.name = 'product.created') AS product_at,
           min(e.occurred_at) FILTER (WHERE e.name = 'shift.opened') AS shift_at
    FROM analytics_events e
    JOIN owned_companies oc ON oc.company_id = e.company_id
    JOIN cohort c ON c.user_id = oc.user_id
    GROUP BY c.user_id
),
sales AS (
    SELECT c.user_id,
           min(o.created_at) FILTER (WHERE o.status = 'paid') AS first_sale_at,
           (
               array_agg(o.created_at ORDER BY o.created_at)
               FILTER (WHERE o.status = 'paid')
           )[2] AS second_sale_at,
           count(o.id) FILTER (WHERE o.status = 'paid') AS paid_orders
    FROM cohort c
    JOIN owned_companies oc ON oc.user_id = c.user_id
    LEFT JOIN stores st ON st.company_id = oc.company_id
    LEFT JOIN orders o ON o.store_id = st.id
    GROUP BY c.user_id
)
SELECT c.user_id, c.signup_at, c.workspace_at, c.is_email_verified, c.email,
       c.vertical, c.country,
       ue.verified_at, ue.login_at, ue.setup_at,
       ue.setup_company_at, ue.setup_questions_at, ue.setup_plan_at,
       ce.product_at, ce.shift_at,
       s.first_sale_at, s.second_sale_at, coalesce(s.paid_orders, 0) AS paid_orders
FROM cohort c
LEFT JOIN user_events ue ON ue.user_id = c.user_id
LEFT JOIN company_events ce ON ce.user_id = c.user_id
LEFT JOIN sales s ON s.user_id = c.user_id
"""


def _percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(int(quantile * (len(ordered) - 1)), len(ordered) - 1)
    return round(ordered[index], 2)


def _seconds_between(start: datetime, end: datetime) -> float:
    delta = (end - start).total_seconds()
    return round(max(delta, 0.0), 2)


def _wilson(count: int, total: int, z: float = 1.96) -> tuple[float | None, float | None]:
    """95% Wilson score interval for ``count / total``.

    A naive ``count / total`` on a tiny cohort reads as certainty. The interval
    makes the uncertainty explicit: 1 of 14 is about 7% but could be anywhere
    from ~1% to ~31%, which is the honest way to show it.
    """
    if total <= 0:
        return None, None
    p = count / total
    denominator = 1.0 + (z * z) / total
    centre = (p + (z * z) / (2 * total)) / denominator
    half = (z / denominator) * math.sqrt(p * (1 - p) / total + (z * z) / (4 * total * total))
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def _row_timestamps(row: Any) -> dict[str, datetime | None]:
    """First time the owner reached each stage, made monotonic.

    A later stage implies every earlier one. Carrying its timestamp backwards is
    the honest reading: we know the merchant got past the earlier screen, even
    when the explanatory event never arrived. ``second_sale`` is its own
    timestamp now -- reusing the first order would report time-to-first-sale
    under a repeat-purchase label.
    """
    workspace_at = row["workspace_at"]
    first_sale_at = row["first_sale_at"]
    # The wizard is three screens. A later screen (or a workspace) proves the
    # earlier ones were passed, so carry backwards to keep the count monotonic.
    plan = row["setup_plan_at"] or workspace_at
    questions = row["setup_questions_at"] or plan
    company = row["setup_company_at"] or questions
    setup = row["setup_at"] or company
    # Viewing the wizard proves a signed-in session even when the login event
    # was lost, and signing in proves the mailbox (login requires verification).
    login = row["login_at"] or setup or workspace_at
    verified = (
        row["verified_at"]
        or (row["signup_at"] if row["is_email_verified"] else None)
        or login
        or workspace_at
    )
    product = row["product_at"] or first_sale_at
    shift = row["shift_at"] or first_sale_at
    return {
        "account_created": row["signup_at"],
        "email_verified": verified,
        "first_login": login,
        "setup_opened": setup,
        "setup_company": company,
        "setup_questions": questions,
        "setup_plan": plan,
        "workspace_created": workspace_at,
        "first_product": product,
        "shift_opened": shift,
        "first_sale": first_sale_at,
        "second_sale": row["second_sale_at"],
    }


def _row_observations(row: Any) -> dict[str, bool]:
    """Which stages this row saw happen, rather than inferred from a later one.

    ``email_verified`` counts as observed when the user flag is set: the flag is
    a server row, not a client event. Everything not listed here (account,
    workspace, both sales) is observed by definition when it has a timestamp.
    """
    return {
        "email_verified": bool(row["is_email_verified"] or row["verified_at"]),
        "first_login": row["login_at"] is not None,
        "setup_opened": row["setup_at"] is not None,
        "setup_company": row["setup_company_at"] is not None,
        "setup_questions": row["setup_questions_at"] is not None,
        "setup_plan": row["setup_plan_at"] is not None,
        "first_product": row["product_at"] is not None,
        "shift_opened": row["shift_at"] is not None,
    }


def _aggregate_cohort(cohort: list[Any], *, days: int) -> dict[str, Any]:
    """Aggregate one cohort slice. Pure, so the breakdown reuses the same math."""
    now = datetime.now(timezone.utc)
    mature_cutoff = now - timedelta(days=MATURITY_DAYS)

    totals: dict[str, int] = {key: 0 for key, _, _ in _STAGES}
    observed: dict[str, int] = {key: 0 for key, _, _ in _STAGES}
    durations: dict[str, list[float]] = {key: [] for key, _, _ in _STAGES}
    mature_missing: dict[str, int] = {key: 0 for key, _, _ in _STAGES}
    mature_total = 0
    for row in cohort:
        signup_at = row["signup_at"]
        events = _row_observations(row)
        timestamps = _row_timestamps(row)
        for key, timestamp in timestamps.items():
            if timestamp is None:
                continue
            totals[key] += 1
            durations[key].append(_seconds_between(signup_at, timestamp))
            if events.get(key, True):
                observed[key] += 1
        if signup_at <= mature_cutoff:
            mature_total += 1
            for key, timestamp in timestamps.items():
                if timestamp is None:
                    mature_missing[key] += 1

    total = len(cohort)
    stages: list[dict[str, Any]] = []
    previous: int | None = None
    for key, label, authoritative in _STAGES:
        count = totals[key]
        # The interval describes the share of the whole cohort that reached the
        # stage. The previous-stage denominator decides whether even that share
        # is worth ranking.
        ci_low, ci_high = _wilson(count, total)
        denominator = previous if previous is not None else total
        stages.append(
            {
                "key": key,
                "label": label,
                "count": count,
                "authoritative": authoritative,
                "from_previous": (count / previous) if previous else None,
                "from_start": (count / total) if total else None,
                "median_seconds": _percentile(durations[key], 0.5),
                "p90_seconds": _percentile(durations[key], 0.9),
                # Stalled at *this* stage, so a null at second sale is not
                # reported as if the whole cohort stopped there.
                "stalled": max(previous - count, 0) if previous is not None else 0,
                "not_reached": max(total - count, 0),
                # Of the members old enough to judge, how many never got here.
                "not_reached_mature": mature_missing[key],
                "observed": observed[key],
                "inferred": max(count - observed[key], 0),
                "ci_low": ci_low,
                "ci_high": ci_high,
                "sample_too_small": denominator < MIN_COHORT,
            }
        )
        previous = count

    return {
        "window_days": days,
        "cohort": "signups",
        "total": total,
        "mature_total": mature_total,
        "maturity_days": MATURITY_DAYS,
        "sample_too_small": total < MIN_COHORT,
        "min_cohort": MIN_COHORT,
        "stages": stages,
    }


async def build_funnel(db: AsyncSession, *, days: int = 30) -> dict[str, Any]:
    """Signup funnel for accounts created in the last ``days`` days."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(text(_SQL), {"since": since})).mappings().all()
    excluded = internal_domains()
    cohort = [
        row
        for row in rows
        if (row["email"] or "").rsplit("@", 1)[-1].lower() not in excluded
    ]
    return _aggregate_cohort(cohort, days=days)


BREAKDOWN_DIMENSIONS = ("vertical", "country")


async def build_funnel_breakdown(
    db: AsyncSession, *, by: str, days: int = 30
) -> dict[str, Any]:
    """The same funnel split by a company dimension.

    A group is counted with the same sample guard as the whole funnel: below
    ``MIN_COHORT`` it is a place to watch, not a finding to act on.
    """
    if by not in BREAKDOWN_DIMENSIONS:
        raise ValueError(
            f"Unknown breakdown '{by}'. Valid: {', '.join(BREAKDOWN_DIMENSIONS)}."
        )
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(text(_SQL), {"since": since})).mappings().all()
    excluded = internal_domains()
    grouped: dict[str, list[Any]] = {}
    for row in rows:
        if (row["email"] or "").rsplit("@", 1)[-1].lower() in excluded:
            continue
        key = str(row[by] or "unknown").strip() or "unknown"
        grouped.setdefault(key, []).append(row)

    groups: list[dict[str, Any]] = []
    for key in sorted(grouped, key=lambda value: (-len(grouped[value]), value)):
        funnel = _aggregate_cohort(grouped[key], days=days)
        groups.append(
            {
                "key": key,
                "total": funnel["total"],
                "sample_too_small": funnel["sample_too_small"],
                "stages": funnel["stages"],
            }
        )
    return {"by": by, "window_days": days, "min_cohort": MIN_COHORT, "groups": groups}


_STALLED_SQL = """
SELECT co.id AS company_id,
       co.name AS company_name,
       u.full_name AS owner_name,
       u.email AS owner_email,
       co.created_at AS workspace_at,
       (
           SELECT min(p.created_at)
           FROM products p
           WHERE p.company_id = co.id AND p.is_sample = false
       ) AS product_at,
       (
           SELECT min(sh.opened_at)
           FROM shifts sh
           JOIN stores st ON st.id = sh.store_id
           WHERE st.company_id = co.id
       ) AS shift_at
FROM companies co
JOIN memberships m ON m.company_id = co.id AND m.role = 'owner' AND m.status = 'active'
JOIN users u ON u.id = m.user_id
WHERE co.created_at >= :since
  AND u.platform_role IS NULL
  AND lower(split_part(u.email, '@', 2)) <> ALL(CAST(:domains AS text[]))
  AND NOT EXISTS (
      SELECT 1
      FROM orders o
      JOIN stores st ON st.id = o.store_id
      WHERE st.company_id = co.id AND o.status = 'paid'
  )
ORDER BY co.created_at ASC
LIMIT :limit
"""


async def build_stalled_merchants(
    db: AsyncSession, *, days: int = 30, limit: int = 100
) -> dict[str, Any]:
    """Workspaces that never recorded a paid sale, oldest first.

    This is the rescue list behind the funnel, read from business rows rather
    than telemetry so a merchant with no client events is still reachable.
    ``stage_key`` is the furthest step they reached, which is the nudge to send:
    no real product (sample items do not count), a product but no shift, or a
    shift but no sale.
    """
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (
        await db.execute(
            text(_STALLED_SQL),
            {"since": since, "domains": sorted(internal_domains()), "limit": limit},
        )
    ).mappings().all()
    now = datetime.now(timezone.utc)
    merchants: list[dict[str, Any]] = []
    for row in rows:
        if row["shift_at"] is not None:
            stage_key = "shift_opened"
        elif row["product_at"] is not None:
            stage_key = "first_product"
        else:
            stage_key = "workspace_created"
        merchants.append(
            {
                "company_id": row["company_id"],
                "company_name": row["company_name"],
                "owner_name": row["owner_name"],
                "owner_email": row["owner_email"],
                "workspace_at": row["workspace_at"],
                "product_at": row["product_at"],
                "shift_at": row["shift_at"],
                "stage_key": stage_key,
                "days_stalled": max(
                    int((now - row["workspace_at"]).total_seconds() // 86400), 0
                ),
            }
        )
    return {"window_days": days, "limit": limit, "merchants": merchants}


async def build_health(db: AsyncSession, *, hours: int = 24) -> dict[str, Any]:
    """Ingest health for the telemetry pipeline.

    A funnel nobody can trust is worse than no funnel, so the admin page shows
    volume, the age of the newest event, and how many partitions exist. Rejected
    events are not stored (by design); the collector's response is the signal
    for a client drifting from the registry.
    """
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    row = (
        await db.execute(
            text(
                """
                SELECT count(*) AS events,
                       count(DISTINCT session_id) AS sessions,
                       count(DISTINCT user_id) AS users,
                       max(received_at) AS last_event_at
                FROM analytics_events
                WHERE occurred_at >= :since
                """
            ),
            {"since": since},
        )
    ).mappings().one()
    partitions = await db.scalar(
        text(
            "SELECT count(*) FROM pg_inherits "
            "JOIN pg_class parent ON parent.oid = pg_inherits.inhparent "
            "WHERE parent.relname = 'analytics_events'"
        )
    )
    last_event_at = row["last_event_at"]
    lag = (datetime.now(timezone.utc) - last_event_at).total_seconds() if last_event_at else None
    return {
        "window_hours": hours,
        "events": int(row["events"] or 0),
        "sessions": int(row["sessions"] or 0),
        "users": int(row["users"] or 0),
        "last_event_at": last_event_at.isoformat() if last_event_at else None,
        "lag_seconds": round(max(lag, 0.0), 1) if lag is not None else None,
        "partitions": int(partitions or 0),
    }
