"""add a tender breakdown to refunds

A refund of a split sale could only record one method, so the cash drawer and
shift totals could not tell how much of a trade-in + cash refund was actually
cash. This column stores the per-tender split.

Revision ID: 20261208_refund_breakdown
Revises: 20261130_buyback_restock
Create Date: 2026-12-08
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261208_refund_breakdown"
down_revision: Union[str, None] = "20261130_buyback_restock"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("refunds", sa.Column("breakdown", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("refunds", "breakdown")
