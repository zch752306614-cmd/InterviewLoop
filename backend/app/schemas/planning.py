"""DTOs for prompt templates, structured resumes and interview plans.

LLM 输出 schema 刻意给全部字段默认值并容忍常见脏格式（"6年"、list[dict]），
避免免费模型偶发格式漂移导致整次抽取失败；业务字段仍由 Pydantic 兜底校验。
"""

import re
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TemplateStatus = Literal["active", "archived"]
PlanItemStatus = Literal["pending", "done", "skipped"]


def _as_string_list(value: object) -> object:
    """Normalize LLM lists that may contain objects instead of plain strings."""
    if not isinstance(value, list):
        return value
    normalized: list[str] = []
    for item in value:
        if isinstance(item, str):
            normalized.append(item)
        elif isinstance(item, dict):
            picked = next(
                (
                    str(item[key])
                    for key in ("name", "title", "description", "skill", "text")
                    if key in item
                ),
                "",
            )
            if picked:
                normalized.append(picked)
    return normalized


class ResumeProfileData(BaseModel):
    """Structured resume fields extracted by the LLM."""

    summary: str = ""
    years_of_experience: int | None = None
    skills: list[str] = Field(default_factory=list, max_length=60)
    projects: list[str] = Field(default_factory=list, max_length=30)
    education: str = ""
    highlights: list[str] = Field(default_factory=list, max_length=30)
    risks: list[str] = Field(default_factory=list, max_length=30)

    @field_validator("skills", "projects", "highlights", "risks", mode="before")
    @classmethod
    def _normalize_lists(cls, value: object) -> object:
        return _as_string_list(value)

    @field_validator("years_of_experience", mode="before")
    @classmethod
    def _coerce_years(cls, value: object) -> object:
        if isinstance(value, str):
            found = re.search(r"\d+", value)
            return int(found.group()) if found else None
        return value


class PlanItemDraft(BaseModel):
    """One examination dimension proposed by the LLM."""

    dimension: str = Field(min_length=1, max_length=128)
    target_question: str = Field(min_length=1, max_length=1000)
    skill_tags: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("skill_tags", mode="before")
    @classmethod
    def _normalize_tags(cls, value: object) -> object:
        return _as_string_list(value)


class PlanDraft(BaseModel):
    """The complete LLM-generated plan payload."""

    summary: str = Field(default="", max_length=1000)
    items: list[PlanItemDraft] = Field(min_length=1, max_length=30)


class PromptTemplateRead(BaseModel):
    """Prompt template view exposed to admins."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    scene: str
    system_prompt: str
    user_template: str
    version: int
    status: TemplateStatus
    is_builtin: bool
    created_at: datetime
    updated_at: datetime


class PromptTemplateUpdate(BaseModel):
    """Admin-editable prompt fields; version is bumped by the service."""

    name: str | None = Field(default=None, min_length=1, max_length=128)
    system_prompt: str | None = Field(default=None, min_length=1)
    user_template: str | None = Field(default=None, min_length=1)
    status: TemplateStatus | None = None


class ResumeProfileRead(BaseModel):
    """Cached structured resume view."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    resume_id: int
    profile: ResumeProfileData
    provider: str
    model: str
    latency_ms: int
    prompt_code: str
    status: str
    created_at: datetime


class PlanItemRead(BaseModel):
    """One plan item with its progress state."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    seq: int
    dimension: str
    target_question: str
    skill_tags: list[str]
    status: PlanItemStatus


class PlanRead(BaseModel):
    """Interview plan view including ordered items."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    resume_id: int
    catalog_id: int
    prompt_code: str
    provider: str
    model: str
    summary: str
    status: str
    created_at: datetime
    items: list[PlanItemRead]


class PlanItemStatusUpdate(BaseModel):
    """Progress update for a single plan item."""

    status: PlanItemStatus
