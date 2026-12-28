"""add session candidate key.

Revision ID: 909fb9881a2d
Revises: 4cbc3599b5b3
Create Date: 2026-12-28 09:40:11.926366

Backfill uses the same pure identity function as runtime writes.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.services.candidate_key import candidate_key_for_resume

# revision identifiers, used by Alembic.
revision: str = "909fb9881a2d"
down_revision: str | Sequence[str] | None = "4cbc3599b5b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add candidate_key column, index and backfill historical sessions."""
    op.add_column(
        "il_interview_sessions",
        sa.Column("candidate_key", sa.String(length=64), nullable=True),
    )
    bind = op.get_bind()
    rows = bind.execute(
        sa.text(
            "SELECT s.id, s.resume_id, r.raw_text "
            "FROM il_interview_sessions s JOIN il_resumes r ON r.id = s.resume_id"
        )
    ).all()
    for session_id, resume_id, raw_text in rows:
        bind.execute(
            sa.text("UPDATE il_interview_sessions SET candidate_key = :key WHERE id = :id"),
            {"key": candidate_key_for_resume(raw_text or "", resume_id), "id": session_id},
        )
    op.create_index(
        op.f("ix_il_interview_sessions_candidate_key"),
        "il_interview_sessions",
        ["candidate_key"],
    )


def downgrade() -> None:
    """Drop the candidate_key index and column."""
    op.drop_index(
        op.f("ix_il_interview_sessions_candidate_key"), table_name="il_interview_sessions"
    )
    op.drop_column("il_interview_sessions", "candidate_key")
