"""correct guide and help copy against the shipped screens

Every step of the 38 public guides was checked in the running app. This copies
the corrected ``sections`` and ``requirements`` from ``app/guide_content.py`` into
the seeded guides, and swaps nine outdated sentences in the help articles.

A guide is only updated while it still holds the text this revision replaces
(compared by fingerprint), so wording edited by an admin is never overwritten.

Revision ID: 20261226_verify_guide_copy
Revises: 20261226_sales_bot
Create Date: 2026-12-26
"""
from __future__ import annotations

import hashlib
import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261226_verify_guide_copy"
down_revision: Union[str, None] = "20261226_sales_bot"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Fingerprint of the copy each guide held before this revision.
PREVIOUS = {
    "create-your-workspace": "fd88e46a4f87ab3f",
    "sizes-milk-and-extras": "d09d684e16ab5c58",
    "price-for-margin": "4ddc77b85ae3f0d7",
    "payments-receipts-and-display": "684e38ec45053c24",
    "ring-up-your-first-sale": "f95b912cb4cc93af",
    "holds-splits-and-refunds": "4ac2cc48fb164cbd",
    "keep-stock-honest": "b7d910b86e84bfca",
    "open-and-close-the-day": "edd548366ca49c4f",
    "train-your-team": "da3a9c673d01565a",
    "create-your-restaurant-workspace": "7bd74381e153fd0c",
    "set-up-tables-and-qr-ordering": "b22ed853a75f90ef",
    "take-a-dine-in-order": "50e2420e1325725a",
    "run-the-kitchen-and-deliveries": "979c8129050136d7",
    "close-the-day-and-read-reports": "ff60c3101ff963f6",
    "train-your-team-and-launch": "6f6e7d22346fdd18",
    "create-your-mart-workspace": "3cc15a57a98bb1c8",
    "receive-stock-and-track-expiry": "28717176136a58ad",
    "create-your-electronics-workspace": "1c8fadef259849cd",
    "build-a-serial-tracked-catalogue": "55a9996270e9de29",
    "sell-service-and-trade-in": "30e0699ab1497598",
    "warranty-claims-and-paid-repairs": "204782e120ef83fa",
    "create-your-retail-workspace": "86599f1a968dcec2",
    "sell-and-close-your-retail-shop": "fc5f120668cede62",
    "take-orders-online": "cc0daad075e63bc8",
    "set-up-staff-access": "ea94379be254dc40",
    "buy-stock-from-suppliers": "adefd00383c3e04d",
}

HELP_SENTENCES = [
    (
        "Choose Restock and enter the quantity received.",
        "Choose Receive stock and enter the quantity.",
    ),
    (
        "Add a reason such as Delivery or Stock count.",
        "Add the supplier and a reference if you have them.",
    ),
    (
        "Choose Adjust and enter the change; use a minus to remove stock.",
        "Choose Adjust stock and enter the new counted quantity.",
    ),
    (
        "Pick a reason such as Damage, Theft or Stock count.",
        "Type a reason such as Damage, Theft or Stock count.",
    ),
    (
        "Open the product and use Add serials to enter each unit's serial number.",
        "On the product row choose Manage serials, type one serial or IMEI per line, then choose Add serials.",
    ),
    (
        "Open Team access and choose Invite.",
        "Open Team access and choose Invite teammate.",
    ),
    (
        "With items in the cart, choose Hold and add an optional label such as a name or table.",
        "With items in the cart, choose Hold order and add an optional label such as a name or table.",
    ),
    (
        "Open Orders, find the sale and choose Refund.",
        "Open Orders, find the sale, open More actions and choose Refund.",
    ),
    (
        "Open Reports and choose the Margin report.",
        "Open Reports and scroll to Profit margin.",
    ),
]


def fingerprint(sections: list, requirements: list) -> str:
    canonical = [
        [[s["heading"], list(s.get("body") or []), list(s.get("steps") or []), s.get("tip") or None] for s in sections],
        list(requirements or []),
    ]
    return hashlib.sha256(json.dumps(canonical, ensure_ascii=True, separators=(",", ":")).encode()).hexdigest()[:16]


def _loaded(value):
    return json.loads(value) if isinstance(value, str) else (value or [])


def upgrade() -> None:
    from app import guide_content

    bind = op.get_bind()
    corrected = {guide["slug"]: guide for guide in guide_content.GUIDES}
    for row in bind.execute(sa.text("SELECT id, slug, sections, requirements FROM guides")).mappings().all():
        guide = corrected.get(row["slug"])
        if guide is None or PREVIOUS.get(row["slug"]) != fingerprint(_loaded(row["sections"]), _loaded(row["requirements"])):
            continue
        bind.execute(
            sa.text("UPDATE guides SET sections = CAST(:sections AS json), requirements = CAST(:requirements AS json), updated_at = now() WHERE id = :id"),
            {"sections": json.dumps(guide["sections"]), "requirements": json.dumps(guide["requirements"]), "id": row["id"]},
        )

    sentences = dict(HELP_SENTENCES)
    for row in bind.execute(sa.text("SELECT id, steps FROM help_articles")).mappings().all():
        steps = _loaded(row["steps"])
        updated = [sentences.get(step, step) if isinstance(step, str) else step for step in steps]
        if updated != steps:
            bind.execute(sa.text("UPDATE help_articles SET steps = CAST(:steps AS json) WHERE id = :id"), {"steps": json.dumps(updated, ensure_ascii=False), "id": row["id"]})


def downgrade() -> None:
    pass
