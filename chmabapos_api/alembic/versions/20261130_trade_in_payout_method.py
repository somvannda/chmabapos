"""trade_in_payout_method

Record how a buyback was paid out (cash, KHQR, bank transfer) or that a
trade-in was settled as store credit. Nullable so existing rows and non-web
clients keep working; the receipt falls back to the kind-based default.

Revision ID: 20261130_trade_in_payout_method
Revises: 20261128_supplier_offers
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261130_trade_in_payout_method"
down_revision: Union[str, None] = "20261128_supplier_offers"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("trade_ins", sa.Column("payout_method", sa.String(length=30), nullable=True))


def downgrade() -> None:
    op.drop_column("trade_ins", "payout_method")
