"""DTOs for the M9a single-session evaluation report and its exports."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.evaluation import EvaluationRead
from app.schemas.rag import ReferenceQuestionRead

ReportFormat = Literal["markdown", "json"]


class ReportRoundRead(BaseModel):
    """One interview round: transcript plus the deterministic decision audit."""

    round_no: int
    question: str = ""
    answer: str = ""
    decision: str | None = None
    question_type: str | None = None
    followup_depth: int = 0
    reason: str = ""
    answer_assessment: str = ""
    provider: str = ""
    latency_ms: int = 0


class EvaluationReportRead(BaseModel):
    """Everything needed to review and export one finished interview."""

    session_id: int
    candidate_key: str | None
    title: str
    status: str
    created_at: datetime
    ended_at: datetime | None
    position_name: str
    category_l1: str
    category_l2: str
    capability_domain: list[str]
    resume_title: str
    evaluation: EvaluationRead
    rounds: list[ReportRoundRead]
    reference_questions: list[ReferenceQuestionRead]
    reference_degraded: bool
    reference_reranked: bool


class CandidateEvaluationItemRead(BaseModel):
    """Candidate-facing dimension score without interviewer-only metadata."""

    seq: int
    dimension: str
    score: int
    evidence: str
    comment: str


class CandidateEvaluationRead(BaseModel):
    """Candidate-facing evaluation: feedback only, no hiring decision or model metadata."""

    overall_score: float
    summary: str
    strengths: list[str]
    risks: list[str]
    items: list[CandidateEvaluationItemRead]


class CandidateReportRoundRead(BaseModel):
    """Candidate-facing transcript round with optional answer feedback."""

    round_no: int
    question: str = ""
    answer: str = ""
    answer_assessment: str = ""


class CandidateReportRead(BaseModel):
    """Candidate-facing report: no recommendation, decision audit, references or provider logs."""

    session_id: int
    title: str
    status: str
    created_at: datetime
    ended_at: datetime | None
    position_name: str
    category_l1: str
    category_l2: str
    capability_domain: list[str]
    resume_title: str
    evaluation: CandidateEvaluationRead
    rounds: list[CandidateReportRoundRead]
