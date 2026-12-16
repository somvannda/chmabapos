"""reunite the supplier-bills and repair-part-hold heads

``20261222_repair_part_hold`` (#1198) chained onto ``20261221_repair_part_serial``
while the supplier-bills migration (#1196) was already the head, leaving two
reachable heads on main. Neither is re-chained; this no-op merge restores the
single-head invariant.

Revision ID: 20261222_merge_bills_hold
Revises: 20261220_supplier_bills, 20261222_repair_part_hold
Create Date: 2026-12-22
"""
from __future__ import annotations

from typing import Sequence, Union

revision: str = "20261222_merge_bills_hold"
down_revision: Union[str, Sequence[str], None] = ("20261220_supplier_bills", "20261222_repair_part_hold")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
