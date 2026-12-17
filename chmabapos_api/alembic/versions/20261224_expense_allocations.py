"""allocate a company-wide expense across stores

A null-store expense was counted in full in every store's P&L. An optional
JSON list of {store_id, percent} lets the merchant split a shared cost; each
store then sees only its share while the consolidated total still counts the
cost once. Existing rows keep allocations NULL and the previous behaviour.

Revision ID: 20261224_expense_allocations
Revises: 20261223_repair_shop_owned
Create Date: 2026-12-24
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261224_expense_allocations"
down_revision: Union[str, None] = "20261223_repair_shop_owned"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("expenses", sa.Column("allocations", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("expenses", "allocations")
