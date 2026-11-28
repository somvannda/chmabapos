"""remove_supplier_price_preference

Supplier offers are selected by the buyer when creating a purchase order; no
supplier is designated as the preferred source for a product or variant. Refresh
the persisted help article when it still contains the removed Preferred workflow.

Revision ID: 20261128_remove_supplier_price_preference
Revises: c4f7a1e9b2d6
Create Date: 2026-11-28
"""
from typing import Sequence, Union
from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa


revision: str = "20261128_remove_supplier_price_preference"
down_revision: Union[str, None] = "c4f7a1e9b2d6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _supplier_help_copy() -> tuple[list[str] | None, list[str] | None]:
    from app import support_content

    article_id = "products.supplier-prices"
    for section in support_content.SUPPORT_SECTIONS:
        for article in section["articles"]:
            if article["id"] == article_id:
                translation = support_content.KH_TRANSLATIONS.get(article_id, {})
                return article.get("steps"), translation.get("steps")
    return None, None


def upgrade() -> None:
    op.drop_column("supplier_product_prices", "is_preferred")
    steps, steps_km = _supplier_help_copy()
    if steps is None:
        return

    help_articles = sa.table(
        "help_articles",
        sa.column("id", sa.String),
        sa.column("steps", sa.JSON),
        sa.column("steps_km", sa.JSON),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    connection = op.get_bind()
    saved_steps = connection.execute(
        sa.select(help_articles.c.steps).where(help_articles.c.id == "products.supplier-prices")
    ).scalar_one_or_none()
    if saved_steps and any("preferred" in str(step).casefold() for step in saved_steps):
        connection.execute(
            help_articles.update()
            .where(help_articles.c.id == "products.supplier-prices")
            .values(
                steps=steps,
                steps_km=steps_km,
                updated_at=datetime.now(timezone.utc),
            )
        )


def downgrade() -> None:
    op.add_column(
        "supplier_product_prices",
        sa.Column("is_preferred", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
