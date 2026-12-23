"""Interview question bank ORM entity."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewQuestion(Base):
    """A reusable question, optionally bound to a job position."""

    __tablename__ = "il_interview_questions"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    job_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_job_positions.id"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    category_l1: Mapped[str] = mapped_column(
        String(64), nullable=False, default="general", index=True
    )
    capability_domain: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    question_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, default="", unique=True, index=True
    )
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", index=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False, default="manual")
    created_by: Mapped[int] = mapped_column(PKType, ForeignKey("il_users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
