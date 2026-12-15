"""give a repair order a public status link

The customer's status page is a signed-link surface: an unguessable token on the
job, sent when the repair is ready. Additive and nullable; the token is filled
for existing jobs the next time one becomes ready.

Revision ID: 20261220_repair_status
Revises: 20261219_merge_repair_heads
Create Date: 2026-12-20
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261220_repair_status"
down_revision: Union[str, None] = "20261219_merge_repair_heads"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("repair_orders", sa.Column("public_token", sa.String(length=64), nullable=True))
    op.create_index("ix_repair_orders_public_token", "repair_orders", ["public_token"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_repair_orders_public_token", table_name="repair_orders")
    op.drop_column("repair_orders", "public_token")
