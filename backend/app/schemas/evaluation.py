"""DTOs for the M7a interview evaluation module.

LLM 输出 schema 给全部字段默认值并容忍常见脏格式（"4/5"、"推荐"、list[dict]），
确定性约束（维度以计划为准、总分取均值、枚举校验）全部留在 service 层。
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import as_string_list

if TYPE_CHECKING:
    from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem

Recommendation = Literal["strong_hire", "hire", "hold", "no_hire"]

_RECOMMENDATION_ALIASES = {
    "强烈推荐": "strong_hire",
    "强烈录用": "strong_hire",
    "推荐": "hire",
    "录用": "hire",
    "待定": "hold",
    "观望": "hold",
    "不推荐": "no_hire",
    "不录用": "no_hire",
}


def _coerce_score(value: object) -> object:
    """Accept '4/5'、'4 分'、float and clamp into the 1-5 scale."""
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return min(max(value, 1), 5)
    if isinstance(value, float):
        return min(max(round(value), 1), 5)
    if isinstance(value, str):
        found = re.search(r"\d", value)
        if found:
            return min(max(int(found.group()), 1), 5)
    return value


def _coerce_recommendation(value: object) -> object:
    """Map common Chinese labels to the stable English enum."""
    if isinstance(value, str):
        return _RECOMMENDATION_ALIASES.get(value.strip(), value.strip())
    return value


class EvaluationItemDraft(BaseModel):
    """One scored dimension proposed by the LLM."""

    dimension: str = Field(default="", max_length=128)
    score: int = Field(default=3, ge=1, le=5)
    evidence: str = Field(default="", max_length=4000)
    comment: str = Field(default="", max_length=4000)

    @field_validator("score", mode="before")
    @classmethod
    def _normalize_score(cls, value: object) -> object:
        return _coerce_score(value)


class EvaluationDraft(BaseModel):
    """Complete LLM-generated evaluation payload."""

    summary: str = Field(default="", max_length=2000)
    recommendation: Recommendation = "hold"
    strengths: list[str] = Field(default_factory=list, max_length=10)
    risks: list[str] = Field(default_factory=list, max_length=10)
    items: list[EvaluationItemDraft] = Field(default_factory=list, max_length=30)

    @field_validator("recommendation", mode="before")
    @classmethod
    def _normalize_recommendation(cls, value: object) -> object:
        return _coerce_recommendation(value)

    @field_validator("strengths", "risks", mode="before")
    @classmethod
    def _normalize_lists(cls, value: object) -> object:
        return as_string_list(value)


class EvaluationItemRead(BaseModel):
    """One scored dimension with its evidence."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    evaluation_id: int
    seq: int
    dimension: str
    score: int
    evidence: str
    comment: str


class EvaluationRead(BaseModel):
    """Evaluation view including ordered dimension items."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    resume_id: int
    catalog_id: int
    prompt_code: str
    provider: str
    model: str
    latency_ms: int
    overall_score: float
    recommendation: Recommendation
    summary: str
    strengths: list[str]
    risks: list[str]
    status: str
    created_at: datetime
    items: list[EvaluationItemRead]


def evaluation_to_read(
    evaluation: InterviewEvaluation, items: list[InterviewEvaluationItem]
) -> EvaluationRead:
    """Assemble the evaluation DTO from ORM entities without coupling to API layers."""
    return EvaluationRead(
        id=evaluation.id,
        session_id=evaluation.session_id,
        resume_id=evaluation.resume_id,
        catalog_id=evaluation.catalog_id,
        prompt_code=evaluation.prompt_code,
        provider=evaluation.provider,
        model=evaluation.model,
        latency_ms=evaluation.latency_ms,
        overall_score=evaluation.overall_score,
        recommendation=evaluation.recommendation,  # type: ignore[arg-type]
        summary=evaluation.summary,
        strengths=evaluation.strengths,
        risks=evaluation.risks,
        status=evaluation.status,
        created_at=evaluation.created_at,
        items=[EvaluationItemRead.model_validate(item) for item in items],
    )
