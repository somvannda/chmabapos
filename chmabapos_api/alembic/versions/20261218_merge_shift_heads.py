"""reunite the shift cash-out chain with the main migration merge

``20261218_merge_heads`` (#1182) and ``20261217_shift_cash_out`` (#1183) both
became reachable heads: the shift branch was cut before #1182 landed and carried
its own merge of the same two parents. Re-chaining or deleting either applied
revision would break databases that already ran it, so a second no-op merge is
the safe reunion.

Revision ID: 20261218_merge_shift_heads
Revises: 20261217_shift_cash_out, 20261218_merge_heads
Create Date: 2026-12-18
"""
from __future__ import annotations

from typing import Sequence, Union

revision: str = "20261218_merge_shift_heads"
down_revision: Union[str, Sequence[str], None] = ("20261217_shift_cash_out", "20261218_merge_heads")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
