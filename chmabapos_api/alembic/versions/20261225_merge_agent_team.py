"""Merge the AI agent team and supplier-offer removal migration heads.

The AI agent team branch and the purchase-order edit branch both added a
migration on ``20261224_expense_allocations``. This empty merge revision
reunites them so ``alembic upgrade head`` has a single head again.

Revision ID: 20261225_merge_agent_team
Revises: 20261225_ai_agent_team, 20261225_drop_supplier_offers
Create Date: 2026-12-25
"""

from typing import Sequence, Union

revision: str = "20261225_merge_agent_team"
down_revision: Union[str, Sequence[str], None] = ("20261225_ai_agent_team", "20261225_drop_supplier_offers")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
