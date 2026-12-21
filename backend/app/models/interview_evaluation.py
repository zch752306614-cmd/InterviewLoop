"""Interview evaluation ORM entities (M7a).

评估以 session_id 唯一，与计划一样不在会话表反向存 evaluation_id，避免循环外键。
总分与等级是生成时算出的快照，逐维度评分与证据单独成行，便于前端展示与复核。
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewEvaluation(Base):
    """One LLM-generated evaluation for a finished interview session."""

    __tablename__ = "il_interview_evaluations"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_sessions.id"), nullable=False, unique=True, index=True
    )
    resume_id: Mapped[int] = mapped_column(PKType, ForeignKey("il_resumes.id"), nullable=False)
    catalog_id: Mapped[int] = mapped_column(PKType, ForeignKey("il_job_catalog.id"), nullable=False)
    prompt_code: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recommendation: Mapped[str] = mapped_column(String(24), nullable=False, default="hold")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    strengths: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    risks: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )


class InterviewEvaluationItem(Base):
    """One scored dimension with evidence drawn from the transcript."""

    __tablename__ = "il_interview_evaluation_items"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_evaluations.id"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    dimension: Mapped[str] = mapped_column(String(128), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    comment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
