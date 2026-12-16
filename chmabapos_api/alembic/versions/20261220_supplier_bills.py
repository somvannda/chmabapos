"""add supplier bills

A supplier bill is a payable tracked by due date. It becomes an expense only when
paid, which creates one linked expense dated on the payment day; the partial
unique index on expense_id prevents a bill from producing two expenses.

Revision ID: 20261220_supplier_bills
Revises: 20261221_repair_part_serial
Create Date: 2026-12-20
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "20261220_supplier_bills"
down_revision: Union[str, None] = "20261221_repair_part_serial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "supplier_bills",
        sa.Column("id", sa.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", sa.UUID(as_uuid=True), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("store_id", sa.UUID(as_uuid=True), sa.ForeignKey("stores.id", ondelete="CASCADE"), nullable=False),
        sa.Column("supplier_id", sa.UUID(as_uuid=True), sa.ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("vendor_name", sa.String(180), nullable=False),
        sa.Column("category_id", sa.UUID(as_uuid=True), sa.ForeignKey("expense_categories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("invoice_number", sa.String(80), nullable=False),
        sa.Column("issued_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("tax_amount", sa.Numeric(14, 2), nullable=False, server_default="0"),
        sa.Column("currency_code", sa.String(3), sa.ForeignKey("currencies.code"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column("payment_method", sa.String(20), nullable=True),
        sa.Column("expense_id", sa.UUID(as_uuid=True), sa.ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("notes", sa.String(500), nullable=True),
        sa.Column("created_by", sa.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("amount >= 0", name="ck_supplier_bill_amount_non_negative"),
        sa.CheckConstraint("tax_amount >= 0", name="ck_supplier_bill_tax_non_negative"),
    )
    op.create_index("ix_supplier_bills_company_id", "supplier_bills", ["company_id"])
    op.create_index("ix_supplier_bills_store_id", "supplier_bills", ["store_id"])
    op.create_index("ix_supplier_bills_supplier_id", "supplier_bills", ["supplier_id"])
    op.create_index("ix_supplier_bills_category_id", "supplier_bills", ["category_id"])
    op.create_index("ix_supplier_bills_status", "supplier_bills", ["status"])
    op.create_index("ix_supplier_bill_company_due", "supplier_bills", ["company_id", "due_on"])
    op.create_index("ix_supplier_bill_store_status_due", "supplier_bills", ["store_id", "status", "due_on"])
    op.create_index(
        "uq_supplier_bill_expense",
        "supplier_bills",
        ["expense_id"],
        unique=True,
        postgresql_where=sa.text("expense_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("supplier_bills")
