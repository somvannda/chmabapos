"""add monthly expense budgets

A budget is a merchant's own plan for one category at one store, compared with
the posted expense ledger. It is separate from the ledger so changing the plan
never rewrites a past actual, and a zero budget is stored as no row.

Revision ID: 20261216_expense_budgets
Revises: 20261216_supplier_credit
Create Date: 2026-12-16
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261216_expense_budgets"
down_revision: Union[str, None] = "20261216_supplier_credit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "expense_budgets",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", sa.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category_id", sa.UUID(as_uuid=True), sa.ForeignKey("expense_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency_code", sa.String(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("created_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("store_id", "category_id", "period_start", name="uq_expense_budget_target"),
        sa.CheckConstraint("amount >= 0", name="ck_expense_budget_amount_non_negative"),
    )
    op.create_index("ix_expense_budgets_company_id", "expense_budgets", ["company_id"])
    op.create_index("ix_expense_budgets_store_id", "expense_budgets", ["store_id"])
    op.create_index("ix_expense_budgets_category_id", "expense_budgets", ["category_id"])
    op.create_index("ix_expense_budget_company_period", "expense_budgets", ["company_id", "period_start"])


def downgrade() -> None:
    op.drop_table("expense_budgets")
