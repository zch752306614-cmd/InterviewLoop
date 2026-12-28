"""DTOs for M9b cross-session candidate comparison."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.evaluation import EvaluationItemRead, Recommendation

ReportFormat = Literal["markdown", "json"]


class ComparisonSessionRead(BaseModel):
    """One completed, evaluated session in the candidate's timeline."""

    session_id: int
    title: str
    status: str
    position_name: str
    category_l1: str
    resume_title: str
    overall_score: float
    recommendation: Recommendation
    summary: str
    strengths: list[str]
    risks: list[str]
    created_at: datetime
    ended_at: datetime | None
    items: list[EvaluationItemRead]


class DimensionTrendRead(BaseModel):
    """One dimension's score sequence aligned with the session timeline."""

    dimension: str
    scores: list[float | None]
    delta: float | None


class CandidateComparisonRead(BaseModel):
    """Aggregated comparison across all evaluated sessions of one identity."""

    candidate_key: str
    candidate_name: str
    candidate_email: str
    weak_match: bool
    session_count: int
    sessions: list[ComparisonSessionRead]
    dimensions: list[DimensionTrendRead]
    score_trend: list[float]
    recommendation_trend: list[Recommendation]
