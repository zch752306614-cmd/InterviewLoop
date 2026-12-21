"""Structured resume profile ORM entity (one per resume, re-extractable).

LLM 抽取结果以 JSON 落库，避免每次面试计划生成都重新调用 LLM。
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class ResumeProfile(Base):
    """Cached, validated structured view of a resume."""

    __tablename__ = "il_resume_profiles"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    resume_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_resumes.id"), nullable=False, unique=True, index=True
    )
    profile_json: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ready")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
