"""extend question bank fields.

Revision ID: 4cbc3599b5b3
Revises: 4f6515518443
Create Date: 2026-12-23 18:01:01.154450

只管理 il_ 前缀表；question_hash 由归一化题干 SHA256 生成，用于幂等去重。
"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "4cbc3599b5b3"
down_revision: str | Sequence[str] | None = "4f6515518443"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _question_hash(text: str) -> str:
    """Return SHA256 of the normalized question text."""
    normalized = " ".join(text.split()).casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def upgrade() -> None:
    """Upgrade schema: add bank metadata columns and backfill question hashes."""
    op.add_column(
        "il_interview_questions",
        sa.Column("category_l1", sa.String(length=64), nullable=False, server_default="general"),
    )
    op.add_column(
        "il_interview_questions",
        sa.Column("capability_domain", sa.String(length=255), nullable=False, server_default=""),
    )
    op.add_column(
        "il_interview_questions",
        sa.Column("status", sa.String(length=16), nullable=False, server_default="active"),
    )
    op.add_column(
        "il_interview_questions",
        sa.Column("source", sa.String(length=32), nullable=False, server_default="manual"),
    )
    op.add_column(
        "il_interview_questions",
        sa.Column("question_hash", sa.String(length=64), nullable=False, server_default=""),
    )

    bind = op.get_bind()
    rows = bind.execute(
        sa.text("SELECT id, question_text, category FROM il_interview_questions")
    ).all()
    for row_id, text, category in rows:
        bind.execute(
            sa.text(
                "UPDATE il_interview_questions "
                "SET category_l1 = :category_l1, question_hash = :question_hash "
                "WHERE id = :id"
            ),
            {
                "category_l1": category or "general",
                "question_hash": _question_hash(text),
                "id": row_id,
            },
        )

    op.create_index(
        op.f("ix_il_interview_questions_category_l1"),
        "il_interview_questions",
        ["category_l1"],
    )
    op.create_index(op.f("ix_il_interview_questions_status"), "il_interview_questions", ["status"])
    op.create_index(
        op.f("ix_il_interview_questions_question_hash"),
        "il_interview_questions",
        ["question_hash"],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema: drop the added columns and their indexes."""
    op.drop_index(
        op.f("ix_il_interview_questions_question_hash"), table_name="il_interview_questions"
    )
    op.drop_index(op.f("ix_il_interview_questions_status"), table_name="il_interview_questions")
    op.drop_index(
        op.f("ix_il_interview_questions_category_l1"), table_name="il_interview_questions"
    )
    for name in ("question_hash", "source", "status", "capability_domain", "category_l1"):
        op.drop_column("il_interview_questions", name)
