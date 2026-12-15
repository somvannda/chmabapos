"""add the warranty-claim and paid-repair guide

Adds one guide to the electronics path for databases that already exist. A fresh
database gets it from the original guides seed because that migration imports
the current corpus, so the insert here is a no-op there.

Revision ID: 20261217_repair_guide
Revises: 20261216_supplier_credit
Create Date: 2026-12-17
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261217_repair_guide"
down_revision: Union[str, None] = "20261216_supplier_credit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

GUIDE_NAMESPACE = uuid.UUID("6f1b7f40-3c1d-4f4e-9b0a-2d7e5c8a1f33")
SLUGS = ("warranty-claims-and-paid-repairs",)


def _guide_id(category: str, slug: str) -> uuid.UUID:
    return uuid.uuid5(GUIDE_NAMESPACE, f"guide:{category}:{slug}")


def upgrade() -> None:
    from app import guide_content

    conn = op.get_bind()
    category_id = conn.execute(sa.text("SELECT id FROM guide_categories WHERE slug = 'electronics'")).scalar()
    if category_id is None:
        return
    guides = [item for item in guide_content.GUIDES if item["slug"] in SLUGS]
    now = datetime.now(timezone.utc)

    guide_table = sa.table(
        "guides",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("category_id", postgresql.UUID(as_uuid=True)),
        sa.column("slug", sa.String),
        sa.column("title", sa.String),
        sa.column("summary", sa.String),
        sa.column("group_title", sa.String),
        sa.column("level", sa.String),
        sa.column("estimated_minutes", sa.Integer),
        sa.column("intro", sa.Text),
        sa.column("learning_points", sa.JSON),
        sa.column("requirements", sa.JSON),
        sa.column("sections", sa.JSON),
        sa.column("takeaways", sa.JSON),
        sa.column("seo_title", sa.String),
        sa.column("seo_description", sa.String),
        sa.column("status", sa.String),
        sa.column("is_featured", sa.Boolean),
        sa.column("position", sa.Integer),
        sa.column("view_count", sa.Integer),
        sa.column("published_at", sa.DateTime(timezone=True)),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    for guide in guides:
        op.execute(
            postgresql.insert(guide_table)
            .values(
                id=_guide_id(guide["category"], guide["slug"]),
                category_id=category_id,
                slug=guide["slug"],
                title=guide["title"],
                summary=guide["summary"],
                group_title=guide["group_title"],
                level=guide["level"],
                estimated_minutes=guide["estimated_minutes"],
                intro="\n\n".join(guide["intro"]),
                learning_points=guide["learning_points"],
                requirements=guide["requirements"],
                sections=guide["sections"],
                takeaways=guide["takeaways"],
                seo_title=guide.get("seo_title"),
                seo_description=guide.get("seo_description"),
                status="published",
                is_featured=guide.get("is_featured", False),
                position=guide["position"],
                view_count=0,
                published_at=now,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_nothing(constraint="uq_guide_category_slug")
        )


def downgrade() -> None:
    guide_table = sa.table("guides", sa.column("slug", sa.String))
    op.execute(guide_table.delete().where(guide_table.c.slug.in_(SLUGS)))
