"""reunite the repair-order and shift cash-out heads

``20261219_repair_orders`` (#1184) chained onto ``20261218_merge_heads`` while
``20261218_merge_shift_heads`` (#1185) was merging the shift chain onto the same
parent. Both are reachable heads. This no-op merge keeps every applied revision
in place and restores the single-head invariant.

Revision ID: 20261219_merge_repair_heads
Revises: 20261219_repair_orders, 20261218_merge_shift_heads
Create Date: 2026-12-19
"""
from __future__ import annotations

from typing import Sequence, Union

revision: str = "20261219_merge_repair_heads"
down_revision: Union[str, Sequence[str], None] = ("20261219_repair_orders", "20261218_merge_shift_heads")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
