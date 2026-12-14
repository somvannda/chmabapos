"""separate a sale's business date from when it was keyed in

``paid_at`` is the date the sale belongs to, and it can now be backdated. A shift
must reconcile against when the cash actually reached the drawer, otherwise a
backdated sale lands in no Z-report at all, so the moment it was recorded gets
its own column.

Additive and nullable: existing orders fall back to ``paid_at`` in the shift
query, and no row needs rewriting.

Revision ID: 20261214_sale_recorded_at
Revises: 20261214_expenses
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_sale_recorded_at"
down_revision: Union[str, None] = "20261214_expenses"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "recorded_at")
