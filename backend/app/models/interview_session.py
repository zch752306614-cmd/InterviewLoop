"""Interview session ORM entity."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewSession(Base):
    """One interview run, with explicit state-machine driven status."""

    __tablename__ = "il_interview_sessions"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_users.id"), nullable=False, index=True
    )
    job_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_job_positions.id"), nullable=True
    )
    template_id: Mapped[int | None] = mapped_column(
        PKType, ForeignKey("il_interview_templates.id"), nullable=True
    )
    # M4 起为必填：没有简历与标准岗位不允许创建面试
    resume_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_resumes.id"), nullable=False, index=True
    )
    catalog_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_job_catalog.id"), nullable=False, index=True
    )
    # M9b 跨会话对比身份：来自简历姓名+邮箱归一化哈希，缺失时按 resume_id 弱匹配
    candidate_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="created")
    planned_question_count: Mapped[int] = mapped_column(nullable=False, default=10)
    current_round: Mapped[int] = mapped_column(nullable=False, default=0)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paused_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
