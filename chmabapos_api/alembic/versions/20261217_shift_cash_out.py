"""count cash expenses and cash buybacks in the shift drawer

A cash expense or a cash buyback leaves the drawer, but the Z-report only
subtracted cash refunds. The expected drawer was therefore short by exactly the
cash paid out, and a cashier could never reconcile a shift that recorded either.

Revision ID: 20261217_shift_cash_out
Revises: 20261217_merge_budget_guide
Create Date: 2026-12-17
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261217_shift_cash_out"
down_revision: Union[str, None] = "20261217_merge_budget_guide"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("shifts", sa.Column("cash_expenses", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("shifts", sa.Column("cash_buybacks", sa.Numeric(12, 2), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("shifts", "cash_buybacks")
    op.drop_column("shifts", "cash_expenses")
