"""Job, question and template DTOs for the configuration module."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Difficulty = Literal["easy", "medium", "hard"]
ResourceStatus = Literal["active", "archived"]
QuestionSource = Literal["manual", "demo", "llm"]


class JobPositionCreate(BaseModel):
    """Payload for creating a job position."""

    code: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    tech_stack: list[str] = Field(default_factory=list)
    difficulty: Difficulty = Field(default="medium")


class JobPositionUpdate(BaseModel):
    """Editable job position fields; omitted fields stay unchanged."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    description: str | None = Field(default=None, max_length=2000)
    tech_stack: list[str] | None = None
    difficulty: Difficulty | None = None
    status: ResourceStatus | None = None


class JobPositionRead(BaseModel):
    """Job position view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    description: str
    tech_stack: list[str]
    difficulty: Difficulty
    status: ResourceStatus
    created_by: int
    created_at: datetime


class InterviewQuestionCreate(BaseModel):
    """Payload for adding a question to the bank."""

    job_id: int | None = None
    category: str = Field(default="general", max_length=64)
    category_l1: str | None = Field(default=None, max_length=64)
    capability_domain: str = Field(default="", max_length=255)
    question_text: str = Field(min_length=1, max_length=4000)
    difficulty: Difficulty = Field(default="medium")
    reference_answer: str = Field(default="", max_length=8000)
    tags: list[str] = Field(default_factory=list)
    status: ResourceStatus = Field(default="active")
    source: QuestionSource = Field(default="manual")


class InterviewQuestionUpdate(BaseModel):
    """Editable question fields."""

    job_id: int | None = None
    category: str | None = Field(default=None, max_length=64)
    category_l1: str | None = Field(default=None, max_length=64)
    capability_domain: str | None = Field(default=None, max_length=255)
    question_text: str | None = Field(default=None, min_length=1, max_length=4000)
    difficulty: Difficulty | None = None
    reference_answer: str | None = Field(default=None, max_length=8000)
    tags: list[str] | None = None
    status: ResourceStatus | None = None
    source: QuestionSource | None = None


class InterviewQuestionRead(BaseModel):
    """Question bank view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: int | None
    category: str
    category_l1: str
    capability_domain: str
    question_text: str
    difficulty: Difficulty
    reference_answer: str
    tags: list[str]
    status: ResourceStatus
    source: QuestionSource
    created_by: int
    created_at: datetime


class InterviewQuestionBulkCreate(BaseModel):
    """Batch import payload for bulk-generated questions."""

    items: list[InterviewQuestionCreate] = Field(min_length=1, max_length=500)
    source: Literal["manual", "llm"] = Field(default="llm")


class InterviewQuestionBulkRead(BaseModel):
    """Result of an idempotent batch import."""

    created: int
    skipped: int
    synced: int = 0


class InterviewTemplateCreate(BaseModel):
    """Payload for creating an interview blueprint."""

    name: str = Field(min_length=1, max_length=128)
    job_id: int | None = None
    difficulty: Difficulty = Field(default="medium")
    question_count: int = Field(default=10, ge=1, le=100)
    duration_minutes: int = Field(default=45, ge=5, le=240)
    config: dict[str, object] = Field(default_factory=dict)


class InterviewTemplateUpdate(BaseModel):
    """Editable template fields."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    job_id: int | None = None
    difficulty: Difficulty | None = None
    question_count: int | None = Field(default=None, ge=1, le=100)
    duration_minutes: int | None = Field(default=None, ge=5, le=240)
    config: dict[str, object] | None = None


class InterviewTemplateRead(BaseModel):
    """Interview template view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    job_id: int | None
    difficulty: Difficulty
    question_count: int
    duration_minutes: int
    config: dict[str, object]
    created_by: int
    created_at: datetime
