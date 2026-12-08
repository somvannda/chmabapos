"""refresh guide copy after the QA audit

Corrects instructions that pointed at controls that do not exist or named the
wrong screen: the restaurant floor nav, coffee demo drinks, the adjust field,
discount approval wording, charging a table ticket, per-course firing, online
ticket location, and batch entry. Copies the corrected copy from
``app/guide_content.py`` into the seeded rows; admin edits after this revision
are preserved, and only known seed slugs are touched.

Revision ID: 20261208_refresh_guide_copy
Revises: 20261208_refund_breakdown
Create Date: 2026-12-08
"""
from __future__ import annotations

import json
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_refresh_guide_copy"
down_revision: Union[str, None] = "20261208_refund_breakdown"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    from app import guide_content

    for guide in guide_content.GUIDES:
        op.execute(
            sa.text(
                """
                UPDATE guides
                   SET title = :title,
                       summary = :summary,
                       group_title = :group_title,
                       level = :level,
                       estimated_minutes = :estimated_minutes,
                       intro = :intro,
                       learning_points = CAST(:learning_points AS json),
                       requirements = CAST(:requirements AS json),
                       sections = CAST(:sections AS json),
                       takeaways = CAST(:takeaways AS json),
                       seo_title = :seo_title,
                       seo_description = :seo_description,
                       updated_at = now()
                 WHERE slug = :slug
                """
            ).bindparams(
                title=guide["title"],
                summary=guide["summary"],
                group_title=guide["group_title"],
                level=guide["level"],
                estimated_minutes=guide["estimated_minutes"],
                intro="\n\n".join(guide["intro"]),
                learning_points=json.dumps(guide["learning_points"]),
                requirements=json.dumps(guide["requirements"]),
                sections=json.dumps(guide["sections"]),
                takeaways=json.dumps(guide["takeaways"]),
                seo_title=guide.get("seo_title"),
                seo_description=guide.get("seo_description"),
                slug=guide["slug"],
            )
        )


def downgrade() -> None:
    pass
