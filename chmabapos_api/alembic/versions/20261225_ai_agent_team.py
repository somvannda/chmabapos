"""AI agent team: sales leads, agent drafts awaiting approval, and run history

Agents only insert drafts. A platform admin approves each one, so the tables
record who decided and when.

Revision ID: 20261225_ai_agent_team
Revises: 20261224_expense_allocations
Create Date: 2026-12-25
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261225_ai_agent_team"
down_revision: Union[str, None] = "20261224_expense_allocations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

UUID = postgresql.UUID(as_uuid=True)
STAMP = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "sales_leads",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("vertical", sa.String(20), nullable=False),
        sa.Column("area", sa.String(80)),
        sa.Column("address", sa.String(300)),
        sa.Column("phone", sa.String(40)),
        sa.Column("telegram", sa.String(160)),
        sa.Column("facebook", sa.String(300)),
        sa.Column("website", sa.String(300)),
        sa.Column("email", sa.String(320)),
        sa.Column("latitude", sa.Numeric(9, 6)),
        sa.Column("longitude", sa.Numeric(9, 6)),
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("source_ref", sa.String(120)),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("score_reasons", postgresql.JSONB(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("contact_count", sa.Integer(), nullable=False),
        sa.Column("last_contacted_at", STAMP),
        sa.Column("next_follow_up_at", STAMP),
        sa.Column("created_at", STAMP, nullable=False),
        sa.Column("updated_at", STAMP, nullable=False),
        sa.UniqueConstraint("source_ref", name="uq_sales_lead_source_ref"),
    )
    op.create_index("ix_sales_leads_status_score", "sales_leads", ["status", "score"])
    op.create_index("ix_sales_leads_phone", "sales_leads", ["phone"])
    op.create_index("ix_sales_leads_follow_up", "sales_leads", ["next_follow_up_at"])

    op.create_table(
        "agent_actions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("agent", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("channel", sa.String(20), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("guard", postgresql.JSONB(), nullable=False),
        sa.Column("dedupe_key", sa.String(160), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("company_id", UUID, sa.ForeignKey("companies.id", ondelete="CASCADE")),
        sa.Column("user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE")),
        sa.Column("conversation_id", UUID, sa.ForeignKey("support_chat_conversations.id", ondelete="CASCADE")),
        sa.Column("lead_id", UUID, sa.ForeignKey("sales_leads.id", ondelete="CASCADE")),
        sa.Column("created_at", STAMP, nullable=False),
        sa.Column("decided_by", UUID, sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("decided_at", STAMP),
        sa.Column("sent_at", STAMP),
    )
    op.create_index("ix_agent_actions_status_created", "agent_actions", ["status", "created_at"])
    op.create_index("ix_agent_actions_agent_created", "agent_actions", ["agent", "created_at"])
    op.create_index("ix_agent_actions_company_id", "agent_actions", ["company_id"])
    op.create_index("ix_agent_actions_lead_id", "agent_actions", ["lead_id"])
    op.create_index(
        "uq_agent_actions_open_key",
        "agent_actions",
        ["dedupe_key"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'ready')"),
    )

    op.create_table(
        "agent_runs",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("agent", sa.String(20), nullable=False),
        sa.Column("trigger", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("summary", sa.Text()),
        sa.Column("stats", postgresql.JSONB(), nullable=False),
        sa.Column("started_at", STAMP, nullable=False),
        sa.Column("finished_at", STAMP),
    )
    op.create_index("ix_agent_runs_agent_started", "agent_runs", ["agent", "started_at"])


def downgrade() -> None:
    op.drop_table("agent_runs")
    op.drop_table("agent_actions")
    op.drop_table("sales_leads")
