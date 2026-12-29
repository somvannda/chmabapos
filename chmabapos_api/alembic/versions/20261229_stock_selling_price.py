"""selling price override on received stock

A purchase-order line can carry a selling price that is frozen onto the stock it
receives: per unit on ``product_serials`` and per received lot on
``product_batches``. The catalog variant/product price still applies when no
override is set.

Revision ID: 20261229_stock_selling_price
Revises: 20261226_verify_guide_copy
Create Date: 2026-12-29
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261229_stock_selling_price"
down_revision: Union[str, None] = "20261226_verify_guide_copy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("product_serials", sa.Column("selling_price", sa.Numeric(12, 2), nullable=True))
    op.add_column("product_batches", sa.Column("selling_price", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("product_batches", "selling_price")
    op.drop_column("product_serials", "selling_price")
