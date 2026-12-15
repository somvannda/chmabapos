"""merge the two migration heads

``20261216_expense_budgets`` (#1179) and ``20261217_repair_guide`` (#1178) both
chain off ``20261216_supplier_credit``. Neither is re-chained: a merge revision
is safe whichever of the two was applied to a database first, and it restores
the single-head invariant CI checks.

Revision ID: 20261218_merge_heads
Revises: 20261216_expense_budgets, 20261217_repair_guide
Create Date: 2026-12-18
"""
from typing import Sequence, Union

revision: str = "20261218_merge_heads"
down_revision: Union[str, Sequence[str], None] = ("20261216_expense_budgets", "20261217_repair_guide")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
