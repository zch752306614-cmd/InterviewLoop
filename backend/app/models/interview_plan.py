"""Interview plan and plan item ORM entities.

计划以 session_id 唯一，不在会话表反向存 plan_id，避免循环外键；
逐项状态供 M6 动态提问与中断恢复使用。
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewPlan(Base):
    """One LLM-generated interview plan for a session (upsert on regeneration)."""

    __tablename__ = "il_interview_plans"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_sessions.id"), nullable=False, unique=True, index=True
    )
    resume_id: Mapped[int] = mapped_column(PKType, ForeignKey("il_resumes.id"), nullable=False)
    catalog_id: Mapped[int] = mapped_column(PKType, ForeignKey("il_job_catalog.id"), nullable=False)
    prompt_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InterviewPlanItem(Base):
    """One examination dimension with its target question and progress."""

    __tablename__ = "il_interview_plan_items"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_plans.id"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    dimension: Mapped[str] = mapped_column(String(128), nullable=False)
    target_question: Mapped[str] = mapped_column(Text, nullable=False)
    skill_tags: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
