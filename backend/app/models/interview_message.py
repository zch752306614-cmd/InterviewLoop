"""Interview message ORM entity: persisted conversation history."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class InterviewMessage(Base):
    """A single interviewer/candidate utterance in a session."""

    __tablename__ = "il_interview_messages"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    session_id: Mapped[int] = mapped_column(
        PKType, ForeignKey("il_interview_sessions.id"), nullable=False, index=True
    )
    round_no: Mapped[int] = mapped_column(nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
