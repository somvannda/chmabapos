"""reunite the expense-budget and repair-guide migration heads

Both revisions branched from ``20261216_supplier_credit`` and landed on main
separately. The graph needs one head before the shift cash-out migration can
chain onto it; this is an empty merge revision.

Revision ID: 20261217_merge_budget_guide
Revises: 20261216_expense_budgets, 20261217_repair_guide
Create Date: 2026-12-17
"""
from __future__ import annotations

from typing import Sequence, Union

revision: str = "20261217_merge_budget_guide"
down_revision: Union[str, Sequence[str], None] = ("20261216_expense_budgets", "20261217_repair_guide")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
