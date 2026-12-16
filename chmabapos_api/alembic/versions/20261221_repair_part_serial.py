"""let a serialised part be quoted on a repair line

A part product that tracks serials needs the exact unit named on the quote line,
so collecting the job can sell that serial and freeze its own cost as COGS.
Additive and nullable.

Revision ID: 20261221_repair_part_serial
Revises: 20261220_repair_status
Create Date: 2026-12-21
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261221_repair_part_serial"
down_revision: Union[str, None] = "20261220_repair_status"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("repair_order_lines", sa.Column("serial_number", sa.String(length=120), nullable=True))


def downgrade() -> None:
    op.drop_column("repair_order_lines", "serial_number")
