"""cost basis for returned units and scrapped stock

A warranty-replaced unit comes back into the shop with its original cost already
expensed at the first sale, so its new basis is the repair cost only. Repair
tickets on units the shop owns capitalise into ``refurb_cost``; scrapping a unit
snapshots the written-off basis so the profit-and-loss can deduct it.

Additive and nullable: existing units and tickets keep their current meaning.

Revision ID: 20261215_warranty_cost_basis
Revises: 20261214_sale_recorded_at
Create Date: 2026-12-15
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261215_warranty_cost_basis"
down_revision: Union[str, None] = "20261214_sale_recorded_at"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("product_serials", sa.Column("refurb_cost", sa.Numeric(12, 2), nullable=True))
    op.add_column("product_serials", sa.Column("scrapped_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("product_serials", sa.Column("write_off_cost", sa.Numeric(12, 2), nullable=True))
    op.add_column("serial_service_tickets", sa.Column("capitalized_cost", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("serial_service_tickets", "capitalized_cost")
    op.drop_column("product_serials", "write_off_cost")
    op.drop_column("product_serials", "scrapped_at")
    op.drop_column("product_serials", "refurb_cost")
