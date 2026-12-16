"""mark repair jobs for shop-owned units returned to stock

A repair job for a unit the shop owns (in stock, returned or defective) is
finished by returning the unit to stock and capitalising the parts into the
unit's ``refurb_cost`` instead of invoicing a customer.

Additive and backward compatible: existing jobs default to customer repairs.

Revision ID: 20261223_repair_shop_owned
Revises: 20261222_merge_bills_hold
Create Date: 2026-12-23
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261223_repair_shop_owned"
down_revision: Union[str, None] = "20261222_merge_bills_hold"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "repair_orders",
        sa.Column("shop_owned", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("repair_orders", "shop_owned")
