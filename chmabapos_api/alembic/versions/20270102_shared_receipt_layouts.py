"""share receipt layout templates at the company level

Receipt layout templates used to live in each store's ``preferences``. They now
live in ``companies.settings`` so a template designed in one store is available
in every store of the workspace. This copies existing store templates into the
company settings bag, merging all stores of a company without overwriting a
company that already has shared templates.

Revision ID: 20270102_shared_receipt_layouts
Revises: 20261230_store_events
Create Date: 2027-01-02
"""
from __future__ import annotations

import json
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20270102_shared_receipt_layouts"
down_revision: Union[str, None] = "20261230_store_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _loaded(value: Any) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def upgrade() -> None:
    bind = op.get_bind()
    companies = {
        row["id"]: _loaded(row["settings"])
        for row in bind.execute(sa.text("SELECT id, settings FROM companies")).mappings().all()
    }
    sales: dict[Any, dict] = {}
    buybacks: dict[Any, dict] = {}

    rows = bind.execute(
        sa.text("SELECT company_id, preferences FROM stores WHERE preferences IS NOT NULL ORDER BY company_id, created_at, id")
    ).mappings().all()
    for row in rows:
        company_id = row["company_id"]
        prefs = _loaded(row["preferences"])
        legacy = prefs.get("receipt_templates")
        if isinstance(legacy, dict):
            for name, layout in legacy.items():
                if name == "buyback":
                    continue
                if isinstance(layout, list):
                    sales.setdefault(company_id, {}).setdefault(name, layout)
            legacy_buyback = legacy.get("buyback")
            if isinstance(legacy_buyback, list):
                buybacks.setdefault(company_id, {}).setdefault("Default", legacy_buyback)
        stored_buyback = prefs.get("buyback_receipt_templates")
        if isinstance(stored_buyback, dict):
            for name, layout in stored_buyback.items():
                if isinstance(layout, list):
                    buybacks.setdefault(company_id, {}).setdefault(name, layout)

    for company_id, settings in companies.items():
        changed = False
        if not isinstance(settings.get("receipt_templates"), dict) or not settings["receipt_templates"]:
            if sales.get(company_id):
                settings["receipt_templates"] = sales[company_id]
                changed = True
        if not isinstance(settings.get("buyback_receipt_templates"), dict) or not settings["buyback_receipt_templates"]:
            if buybacks.get(company_id):
                settings["buyback_receipt_templates"] = buybacks[company_id]
                changed = True
        if changed:
            bind.execute(
                sa.text("UPDATE companies SET settings = CAST(:settings AS json) WHERE id = :id"),
                {"settings": json.dumps(settings), "id": company_id},
            )


def downgrade() -> None:
    pass
