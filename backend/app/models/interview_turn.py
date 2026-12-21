"""Interview turn audit entity: one row per LLM-driven questioning decision.

记录 LLM 原始决策与 service 最终决策、追问深度、供应商耗时，供后续评估与成本分析；
对话正文仍在 il_interview_messages，DB 始终是权威来源。
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewTurn(Base):
    """Audit metadata for one dynamic question or follow-up decision."""

    __tablename__ = "il_interview_turns"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_sessions.id"), nullable=False, index=True
    )
    message_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_interview_messages.id"), nullable=True
    )
    plan_item_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_interview_plan_items.id"), nullable=True
    )
    round_no: Mapped[int] = mapped_column(Integer, nullable=False)
    question_type: Mapped[str] = mapped_column(String(16), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    followup_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    answer_assessment: Mapped[str] = mapped_column(Text, nullable=False, default="")
    prompt_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    provider: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    model: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
