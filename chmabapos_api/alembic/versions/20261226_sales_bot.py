"""Telegram sales bot, lead email consent, and Google Maps leads

A lead can now hold a Telegram chat, a recorded yes to email, and a link to its
Mailing contact. Map coordinates go away: Google does not allow keeping them.

Revision ID: 20261226_sales_bot
Revises: 20261225_merge_agent_team
Create Date: 2026-12-26
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261226_sales_bot"
down_revision: Union[str, None] = "20261225_merge_agent_team"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
STAMP = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.add_column("users", sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True))
    op.create_unique_constraint("uq_users_telegram_chat_id", "users", ["telegram_chat_id"])

    op.drop_column("sales_leads", "latitude")
    op.drop_column("sales_leads", "longitude")
    op.alter_column("sales_leads", "source_ref", type_=sa.String(300), existing_type=sa.String(120), existing_nullable=True)
    for column in (
        sa.Column("telegram_chat_id", sa.BigInteger(), nullable=True),
        sa.Column("bot_state", sa.String(20), nullable=True),
        sa.Column("bot_language", sa.String(8), nullable=True),
        sa.Column("bot_awaiting_email", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("needs_person", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("came_from", sa.String(40), nullable=True),
        sa.Column("last_shop_message_at", STAMP, nullable=True),
        sa.Column("email_consent_at", STAMP, nullable=True),
        sa.Column("email_consent_source", sa.String(40), nullable=True),
        sa.Column("email_clicked_at", STAMP, nullable=True),
        sa.Column("contact_id", UUID, nullable=True),
    ):
        op.add_column("sales_leads", column)
    op.create_unique_constraint("uq_sales_lead_telegram_chat", "sales_leads", ["telegram_chat_id"])
    op.create_foreign_key("fk_sales_leads_contact", "sales_leads", "contacts", ["contact_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_sales_leads_contact_id", "sales_leads", ["contact_id"])

    op.add_column("agent_actions", sa.Column("telegram_message_id", sa.BigInteger(), nullable=True))
    op.add_column("agent_actions", sa.Column("telegram_status", sa.String(20), nullable=True))

    op.create_table(
        "lead_messages",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("lead_id", UUID, sa.ForeignKey("sales_leads.id", ondelete="CASCADE"), nullable=False),
        sa.Column("author", sa.String(10), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("author_user_id", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("created_at", STAMP, nullable=False),
    )
    op.create_index("ix_lead_messages_lead_created", "lead_messages", ["lead_id", "created_at"])
    op.create_table(
        "telegram_updates",
        sa.Column("update_id", sa.BigInteger(), primary_key=True, autoincrement=False),
        sa.Column("created_at", STAMP, nullable=False),
    )
    op.create_index("ix_telegram_updates_created_at", "telegram_updates", ["created_at"])


def downgrade() -> None:
    op.drop_table("telegram_updates")
    op.drop_table("lead_messages")
    op.drop_column("agent_actions", "telegram_status")
    op.drop_column("agent_actions", "telegram_message_id")
    op.drop_index("ix_sales_leads_contact_id", "sales_leads")
    op.drop_constraint("fk_sales_leads_contact", "sales_leads", type_="foreignkey")
    op.drop_constraint("uq_sales_lead_telegram_chat", "sales_leads", type_="unique")
    for name in (
        "contact_id", "email_clicked_at", "email_consent_source", "email_consent_at", "last_shop_message_at",
        "came_from", "needs_person", "bot_awaiting_email", "bot_language", "bot_state", "telegram_chat_id",
    ):
        op.drop_column("sales_leads", name)
    # source_ref stays at 300: shortening it could fail on real data.
    op.add_column("sales_leads", sa.Column("longitude", sa.Numeric(9, 6), nullable=True))
    op.add_column("sales_leads", sa.Column("latitude", sa.Numeric(9, 6), nullable=True))
    op.drop_constraint("uq_users_telegram_chat_id", "users", type_="unique")
    op.drop_column("users", "telegram_chat_id")
