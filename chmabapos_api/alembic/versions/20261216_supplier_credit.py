"""record what the supplier reimburses for a warranty claim

A claim's cost stays the gross expense on the day it is resolved; a supplier
credit is recognised on the day it is received, so a late credit lands in the
period it belongs to instead of rewriting a closed month.

Additive and nullable.

Revision ID: 20261216_supplier_credit
Revises: 20261215_purchase_cost_help
Create Date: 2026-12-16
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_supplier_credit"
down_revision: Union[str, None] = "20261215_purchase_cost_help"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("warranty_claims", sa.Column("supplier_credit", sa.Numeric(12, 2), nullable=True))
    op.add_column("warranty_claims", sa.Column("supplier_credit_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("warranty_claims", "supplier_credit_at")
    op.drop_column("warranty_claims", "supplier_credit")
