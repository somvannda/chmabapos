"""share receipt design settings across a company's stores

The templates and active/default layout were shared, but the remaining receipt
design fields (paper size, Classic/Professional template, language, logo, note,
labels, item detail toggles, tax label/toggles and buyback design) were still
per store. This copies them into the company settings bag from each company's
most recently updated store, and mirrors them onto every store so readers that
still use store preferences (order prefix and tax handling) stay in sync.

Revision ID: 20270104_shared_receipt_design
Revises: 20270103_shared_receipt_choice
Create Date: 2027-01-04
"""
from __future__ import annotations

import json
from collections import defaultdict
from typing import Any, Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20270104_shared_receipt_design"
down_revision: Union[str, None] = "20270103_shared_receipt_choice"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SALES_DESIGN_KEYS = (
    "receipt_prefix",
    "tax_label",
    "tax_inclusive",
    "charge_tax",
    "receipt_note",
    "receipt_size",
    "receipt_template",
    "receipt_logo",
    "receipt_language",
    "receipt_labels",
    "receipt_show_name",
    "receipt_show_sku",
    "receipt_show_variant",
    "receipt_show_attributes",
    "receipt_show_serial",
)
BUYBACK_DESIGN_KEYS = (
    "buyback_receipt_prefix",
    "buyback_receipt_size",
    "buyback_receipt_template",
    "buyback_receipt_logo",
    "buyback_receipt_declaration",
    "buyback_receipt_note",
)


def _loaded(value: Any) -> dict:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return {}
    return value if isinstance(value, dict) else {}


def _merged(existing: Any, store_prefs: list[dict], keys: tuple[str, ...]) -> dict:
    merged = dict(existing) if isinstance(existing, dict) else {}
    for prefs in store_prefs:
        for key in keys:
            if key not in merged and key in prefs:
                merged[key] = prefs[key]
    return merged


def upgrade() -> None:
    bind = op.get_bind()
    companies = {
        row["id"]: _loaded(row["settings"])
        for row in bind.execute(sa.text("SELECT id, settings FROM companies")).mappings().all()
    }
    stores_by_company: dict[Any, list[tuple[Any, dict]]] = defaultdict(list)
    rows = bind.execute(
        sa.text(
            "SELECT id, company_id, preferences FROM stores WHERE preferences IS NOT NULL "
            "ORDER BY company_id, updated_at DESC NULLS LAST, created_at DESC, id"
        )
    ).mappings().all()
    for row in rows:
        stores_by_company[row["company_id"]].append((row["id"], _loaded(row["preferences"])))

    for company_id, settings in companies.items():
        store_rows = stores_by_company.get(company_id, [])
        store_prefs = [prefs for _, prefs in store_rows]
        existing_sales = settings.get("receipt_preferences")
        existing_buyback = settings.get("buyback_receipt_preferences")
        merged_sales = _merged(existing_sales, store_prefs, SALES_DESIGN_KEYS)
        merged_buyback = _merged(existing_buyback, store_prefs, BUYBACK_DESIGN_KEYS)
        changed = False
        if merged_sales and merged_sales != existing_sales:
            settings["receipt_preferences"] = merged_sales
            changed = True
        if merged_buyback and merged_buyback != existing_buyback:
            settings["buyback_receipt_preferences"] = merged_buyback
            changed = True
        shared = {**merged_sales, **merged_buyback}
        if changed:
            bind.execute(
                sa.text("UPDATE companies SET settings = CAST(:settings AS json) WHERE id = :id"),
                {"settings": json.dumps(settings), "id": company_id},
            )
        if not shared:
            continue
        for store_id, prefs in store_rows:
            updated = dict(prefs)
            for key, value in shared.items():
                updated[key] = value
            if updated != prefs:
                bind.execute(
                    sa.text("UPDATE stores SET preferences = CAST(:prefs AS json) WHERE id = :id"),
                    {"prefs": json.dumps(updated), "id": store_id},
                )


def downgrade() -> None:
    pass
