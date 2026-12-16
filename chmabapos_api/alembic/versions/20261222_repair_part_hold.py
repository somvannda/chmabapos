"""hold a repair job's parts from the moment work starts

A repair that is started keeps its quoted parts off the shelf until it is
collected or cancelled: non-serial stock is drawn with a repair_reservation
movement and serial units flip to reserved, both released before the invoice is
created (or on cancel) so the normal sale still makes the final movement.

Additive and nullable-compatible: existing lines default to not reserved.

Revision ID: 20261222_repair_part_hold
Revises: 20261221_repair_part_serial
Create Date: 2026-12-22
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261222_repair_part_hold"
down_revision: Union[str, None] = "20261221_repair_part_serial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "repair_order_lines",
        sa.Column("stock_reserved", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("repair_order_lines", "stock_reserved")
