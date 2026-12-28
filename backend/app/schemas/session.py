"""Interview session and message DTOs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SessionStatus = Literal["created", "in_progress", "paused", "completed", "cancelled"]
MessageRole = Literal["interviewer", "candidate", "system"]


class SessionCreate(BaseModel):
    """Payload for starting an interview task; resume and catalog are mandatory."""

    title: str = Field(min_length=1, max_length=128)
    resume_id: int = Field(gt=0)
    catalog_id: int = Field(gt=0)
    template_id: int | None = None
    planned_question_count: int | None = Field(default=None, ge=1, le=100)


class TransitionRequest(BaseModel):
    """Requested target status, validated by the state machine."""

    target: SessionStatus


class SessionRead(BaseModel):
    """Interview session view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    job_id: int | None
    template_id: int | None
    resume_id: int
    catalog_id: int
    candidate_key: str | None
    title: str
    status: SessionStatus
    planned_question_count: int
    current_round: int
    started_at: datetime | None
    paused_at: datetime | None
    ended_at: datetime | None
    created_at: datetime


class MessageCreate(BaseModel):
    """Payload for appending one utterance to the conversation history."""

    role: MessageRole
    content: str = Field(min_length=1, max_length=8000)


class MessageRead(BaseModel):
    """Message view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    round_no: int
    role: MessageRole
    content: str
    created_at: datetime
