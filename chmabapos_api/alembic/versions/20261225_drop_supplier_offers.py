"""remove supplier offers

Supplier offers were a separate per-product quote book that only prefilled the
unit cost on a purchase order. Actual supplier, cost and quantity live on the
purchase order itself, so the offer table and its help article are removed.

Revision ID: 20261225_drop_supplier_offers
Revises: 20261224_expense_allocations
Create Date: 2026-12-25
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision: str = "20261225_drop_supplier_offers"
down_revision: Union[str, None] = "20261224_expense_allocations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table("supplier_product_prices")
    op.get_bind().execute(sa.text("DELETE FROM help_articles WHERE id = :id"), {"id": "products.supplier-prices"})


def downgrade() -> None:
    op.create_table(
        "supplier_product_prices",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("supplier_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("variant_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("unit_cost", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency_code", sa.String(length=3), nullable=True),
        sa.Column("supplier_sku", sa.String(length=80), nullable=True),
        sa.Column("lead_time_days", sa.Integer(), nullable=True),
        sa.Column("min_order_qty", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["company_id"], ["companies.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["variant_id"], ["product_variants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["currency_code"], ["currencies.code"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_supplier_price_company_product", "supplier_product_prices", ["company_id", "product_id"])
    op.create_index("ix_supplier_product_prices_company_id", "supplier_product_prices", ["company_id"])
    op.create_index("ix_supplier_product_prices_supplier_id", "supplier_product_prices", ["supplier_id"])
    op.create_index("ix_supplier_product_prices_product_id", "supplier_product_prices", ["product_id"])
    op.create_index("ix_supplier_product_prices_variant_id", "supplier_product_prices", ["variant_id"])
    op.create_index(
        "uq_supplier_price_product",
        "supplier_product_prices",
        ["supplier_id", "product_id"],
        unique=True,
        postgresql_where=sa.text("variant_id IS NULL"),
    )
    op.create_index(
        "uq_supplier_price_variant",
        "supplier_product_prices",
        ["supplier_id", "variant_id"],
        unique=True,
        postgresql_where=sa.text("variant_id IS NOT NULL"),
    )
