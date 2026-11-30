"""add_trade_in_serial_previous_status

Track the lifecycle status a serial had before it was re-stocked by a buyback,
so voiding the trade-in can revert the unit instead of deleting the permanent
serial record.

Revision ID: 20261130_buyback_restock
Revises: 20261130_trade_in_payout_method
Create Date: 2026-11-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261130_buyback_restock"
down_revision: Union[str, None] = "20261130_trade_in_payout_method"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "trade_ins",
        sa.Column("serial_previous_status", sa.String(length=20), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("trade_ins", "serial_previous_status")
