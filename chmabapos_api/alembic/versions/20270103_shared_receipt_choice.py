"""share the active/default receipt template choice at company level

Templates are shared across stores, but the selected/default layout name still
lived only in each store's preferences, so another store could keep showing an
older layout. This copies the latest valid selection from each company's stores
into the company settings bag. Existing company-level selections are preserved.

Revision ID: 20270103_shared_receipt_choice
Revises: 20270102_shared_receipt_layouts
Create Date: 2027-01-03
"""
from __future__ import annotations

import json
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20270103_shared_receipt_choice"
down_revision: Union[str, None] = "20270102_shared_receipt_layouts"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _loaded(value: Any) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _valid(name: Any, templates: dict) -> str:
    return name if isinstance(name, str) and name in templates else ""


def _backfill(settings: dict, stores: list[dict], template_key: str, active_key: str, default_key: str) -> bool:
    templates = settings.get(template_key)
    if not isinstance(templates, dict) or not templates:
        return False
    active = _valid(settings.get(active_key), templates)
    default = _valid(settings.get(default_key), templates)
    if active and default:
        return False
    for prefs in stores:
        next_active = _valid(prefs.get(active_key), templates)
        next_default = _valid(prefs.get(default_key), templates)
        if not next_active and not next_default:
            continue
        if not active and next_active:
            settings[active_key] = active = next_active
        if not default and next_default:
            settings[default_key] = default = next_default
        if active and default:
            break
    if active and not default:
        settings[default_key] = active
    return bool(settings.get(active_key) or settings.get(default_key))


def upgrade() -> None:
    bind = op.get_bind()
    companies = bind.execute(sa.text("SELECT id, settings FROM companies")).mappings().all()
    for row in companies:
        company_id = row["id"]
        settings = _loaded(row["settings"])
        stores = [
            _loaded(store["preferences"])
            for store in bind.execute(
                sa.text(
                    "SELECT preferences FROM stores WHERE company_id = :company_id "
                    "ORDER BY updated_at DESC NULLS LAST, created_at DESC, id"
                ),
                {"company_id": company_id},
            ).mappings().all()
        ]
        changed = _backfill(settings, stores, "receipt_templates", "receipt_active_template", "receipt_default_template")
        changed = _backfill(
            settings,
            stores,
            "buyback_receipt_templates",
            "buyback_receipt_active_template",
            "buyback_receipt_default_template",
        ) or changed
        if changed:
            bind.execute(
                sa.text("UPDATE companies SET settings = CAST(:settings AS json) WHERE id = :id"),
                {"settings": json.dumps(settings), "id": company_id},
            )


def downgrade() -> None:
    pass
