"""store change events for live refresh stream

A successful mutating request against store data appends one row here. The
``seq`` identity is the cursor clients resume from, mirroring how the chat
streams use their message sequence.

Revision ID: 20261230_store_events
Revises: 20261229_stock_selling_price
Create Date: 2026-12-30
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261230_store_events"
down_revision: Union[str, None] = "20261229_stock_selling_price"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "store_events",
        sa.Column("seq", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("store_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("path", sa.String(length=200), nullable=False),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("seq"),
    )
    op.create_index("ix_store_events_store_id", "store_events", ["store_id"])
    op.create_index("ix_store_events_store_seq", "store_events", ["store_id", "seq"])


def downgrade() -> None:
    op.drop_index("ix_store_events_store_seq", table_name="store_events")
    op.drop_index("ix_store_events_store_id", table_name="store_events")
    op.drop_table("store_events")
