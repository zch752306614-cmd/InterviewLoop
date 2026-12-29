"""DTOs for dynamic questioning, follow-up decisions and context observation.

LLM 只产出 TurnDraft；最终 decision、追问深度、计划进度等确定性字段由 service 裁决，
避免模型一句话就把面试推进到非法状态。
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.session import MessageRead

TurnType = Literal["main", "followup", "finish"]
PlanItemOutcome = Literal["pending", "done", "skipped"]


class TurnDraft(BaseModel):
    """One LLM questioning decision, validated before touching the database."""

    question_type: TurnType = "main"
    question: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=500)
    plan_item_status: PlanItemOutcome = "pending"
    answer_assessment: str = Field(default="", max_length=500)


class AnswerRequest(BaseModel):
    """Candidate utterance that triggers the next interviewer turn."""

    content: str = Field(min_length=1, max_length=8000)


class TurnStreamRequest(BaseModel):
    """Body of the SSE turn endpoint; start needs no content, answer does."""

    action: Literal["start", "answer"]
    content: str | None = Field(default=None, max_length=8000)

    @model_validator(mode="after")
    def validate_answer_content(self) -> "TurnStreamRequest":
        """Reject blank answers before opening an SSE stream."""
        if self.action == "answer" and (self.content is None or not self.content.strip()):
            raise ValueError("回答内容不能为空")
        return self


class ContextRead(BaseModel):
    """Observable context-window snapshot (database-authoritative)."""

    session_id: int
    position_name: str
    current_item_id: int | None
    current_dimension: str
    question_count: int
    done_count: int
    history_count: int
    history_total: int
    followup_depth: int
    max_followup_depth: int
    plan_progress: str


class InterviewTurnRead(BaseModel):
    """Audit record of one questioning decision."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    message_id: int | None
    plan_item_id: int | None
    round_no: int
    question_type: TurnType
    decision: TurnType
    followup_depth: int
    reason: str
    answer_assessment: str
    prompt_code: str
    provider: str
    model: str
    latency_ms: int
    created_at: datetime


class TurnResponse(BaseModel):
    """Result of start/answer: the next question plus deterministic progress."""

    session_id: int
    round_no: int
    question_type: TurnType
    decision: TurnType
    question: str
    reason: str
    answer_assessment: str
    current_item_id: int | None
    current_dimension: str
    followup_depth: int
    done_count: int
    question_count: int
    finished: bool
    prompt_code: str
    provider: str
    model: str
    latency_ms: int
    message: MessageRead | None
