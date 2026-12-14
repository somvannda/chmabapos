"""record a warranty exchange as an exchange, not a sale

A replacement unit used to be inserted as a brand-new serial sold on the day the
claim was resolved, which moved the warranty anchor and hid the swap date. The
claim now carries the exchange facts and the replacement unit records which date
anchors its customer warranty.

Additive only: every new column is nullable, so existing claims and serials keep
their current meaning.

Revision ID: 20261214_warranty_exchange
Revises: 20261208_refresh_guide_copy
Create Date: 2026-12-14
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_warranty_exchange"
down_revision: Union[str, None] = "20261208_refresh_guide_copy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("warranty_claims", sa.Column("exchanged_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("warranty_claims", sa.Column("warranty_policy", sa.String(length=20), nullable=True))
    op.add_column("warranty_claims", sa.Column("warranty_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("product_serials", sa.Column("warranty_anchor_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("product_serials", "warranty_anchor_at")
    op.drop_column("warranty_claims", "warranty_until")
    op.drop_column("warranty_claims", "warranty_policy")
    op.drop_column("warranty_claims", "exchanged_at")
