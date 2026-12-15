"""add expense categories and expenses

The profit-and-loss statement needs operating costs that are not stock: rent,
wages, utilities and the rest. Stock stays out on purpose - a purchase order
buys an asset, and its cost enters the statement as cost of goods sold when the
unit is sold, which the margin report already computes.

Existing workspaces receive the starter chart of accounts here; new ones are
seeded at registration.

Revision ID: 20261214_expenses
Revises: 20261208_refresh_guide_copy
Create Date: 2026-12-14
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261214_expenses"
down_revision: Union[str, None] = "20261208_refresh_guide_copy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "expense_categories",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "name", name="uq_expense_category_company_name"),
    )
    op.create_index("ix_expense_categories_company_id", "expense_categories", ["company_id"])

    op.create_table(
        "expenses",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", sa.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="SET NULL"), nullable=True),
        sa.Column("category_id", sa.UUID(as_uuid=True), sa.ForeignKey("expense_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("spent_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("payee", sa.String(180), nullable=True),
        sa.Column("payment_method", sa.String(20), nullable=False, server_default="cash"),
        sa.Column("reference", sa.String(80), nullable=True),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("receipt_url", sa.String(500), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="posted"),
        sa.Column("approval_request_id", sa.UUID(as_uuid=True), sa.ForeignKey("approval_requests.id", ondelete="SET NULL"), nullable=True),
        sa.Column("recurrence", sa.String(20), nullable=False, server_default="none"),
        sa.Column("next_due_on", sa.Date(), nullable=True),
        sa.Column("recurrence_end_on", sa.Date(), nullable=True),
        sa.Column("source_expense_id", sa.UUID(as_uuid=True), sa.ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approved_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount >= 0", name="ck_expense_amount_non_negative"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_expense_tax_non_negative"),
    )
    op.create_index("ix_expenses_company_id", "expenses", ["company_id"])
    op.create_index("ix_expenses_category_id", "expenses", ["category_id"])
    op.create_index("ix_expenses_spent_on", "expenses", ["spent_on"])
    op.create_index("ix_expenses_status", "expenses", ["status"])
    op.create_index("ix_expense_company_spent", "expenses", ["company_id", "spent_on"])
    op.create_index("ix_expense_store_status_spent", "expenses", ["store_id", "status", "spent_on"])
    op.create_index(
        "ix_expense_recurring_due",
        "expenses",
        ["next_due_on"],
        postgresql_where=sa.text("next_due_on IS NOT NULL"),
    )
    op.create_index(
        "uq_expense_recurring_occurrence",
        "expenses",
        ["source_expense_id", "spent_on"],
        unique=True,
        postgresql_where=sa.text("source_expense_id IS NOT NULL"),
    )

    op.execute(
        """
        INSERT INTO expense_categories (id, company_id, name, is_active, created_at)
        SELECT gen_random_uuid(), c.id, v.name, true, now()
        FROM companies c
        CROSS JOIN (VALUES
            ('Rent'),
            ('Salaries & wages'),
            ('Utilities'),
            ('Supplies'),
            ('Transport & fuel'),
            ('Marketing'),
            ('Repairs & maintenance'),
            ('Bank & payment fees'),
            ('Taxes & licences'),
            ('Other')
        ) AS v(name)
        WHERE NOT EXISTS (
            SELECT 1 FROM expense_categories ec
            WHERE ec.company_id = c.id AND ec.name = v.name
        )
        """
    )


def downgrade() -> None:
    op.drop_table("expenses")
    op.drop_table("expense_categories")
