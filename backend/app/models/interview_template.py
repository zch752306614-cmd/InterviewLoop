"""Interview template ORM entity."""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewTemplate(Base):
    """Reusable blueprint controlling question count, duration and difficulty."""

    __tablename__ = "il_interview_templates"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    job_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_job_positions.id"), nullable=True, index=True
    )
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    question_count: Mapped[int] = mapped_column(nullable=False, default=10)
    duration_minutes: Mapped[int] = mapped_column(nullable=False, default=45)
    config: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    created_by: Mapped[int] = mapped_column(PKType, ForeignKey("il_users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
