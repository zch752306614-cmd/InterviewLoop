"""create interview evaluation tables.

Revision ID: 4f6515518443
Revises: a0eaa2d5d98c
Create Date: 2026-12-21 15:12:28.800314

只管理 il_ 前缀表；评估以 session_id 唯一，不在会话表反向存 evaluation_id。
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4f6515518443"
down_revision: str | Sequence[str] | None = "a0eaa2d5d98c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema: create evaluation and item tables."""
    pk = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
    op.create_table(
        "il_interview_evaluations",
        sa.Column("id", pk, autoincrement=True, nullable=False),
        sa.Column("session_id", pk, nullable=False),
        sa.Column("resume_id", pk, nullable=False),
        sa.Column("catalog_id", pk, nullable=False),
        sa.Column("prompt_code", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("model", sa.String(length=128), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("overall_score", sa.Float(), nullable=False),
        sa.Column("recommendation", sa.String(length=24), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("strengths", sa.JSON(), nullable=False),
        sa.Column("risks", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["catalog_id"], ["il_job_catalog.id"]),
        sa.ForeignKeyConstraint(["resume_id"], ["il_resumes.id"]),
        sa.ForeignKeyConstraint(["session_id"], ["il_interview_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_il_interview_evaluations_session_id"),
        "il_interview_evaluations",
        ["session_id"],
        unique=True,
    )
    op.create_table(
        "il_interview_evaluation_items",
        sa.Column("id", pk, autoincrement=True, nullable=False),
        sa.Column("evaluation_id", pk, nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("dimension", sa.String(length=128), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("evidence", sa.Text(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["evaluation_id"], ["il_interview_evaluations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_il_interview_evaluation_items_evaluation_id"),
        "il_interview_evaluation_items",
        ["evaluation_id"],
    )


def downgrade() -> None:
    """Downgrade schema: drop both evaluation tables."""
    op.drop_index(
        op.f("ix_il_interview_evaluation_items_evaluation_id"),
        table_name="il_interview_evaluation_items",
    )
    op.drop_table("il_interview_evaluation_items")
    op.drop_index(
        op.f("ix_il_interview_evaluations_session_id"), table_name="il_interview_evaluations"
    )
    op.drop_table("il_interview_evaluations")
