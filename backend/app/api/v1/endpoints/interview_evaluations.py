"""Interview evaluation endpoints: read and generate the finished-session report."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.schemas.evaluation import EvaluationItemRead, EvaluationRead
from app.services.evaluation_service import InterviewEvaluationService

router = APIRouter(prefix="/interview-sessions")


def _to_read(
    evaluation: InterviewEvaluation, items: list[InterviewEvaluationItem]
) -> EvaluationRead:
    """Assemble the evaluation DTO with ordered dimension items."""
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


@router.get("/{session_id}/evaluation", response_model=EvaluationRead, summary="查询评估报告")
async def get_evaluation(session_id: int, user: CurrentUser, session: DbSession) -> EvaluationRead:
    """Return the generated evaluation, or 404 when it does not exist yet."""
    evaluation, items = await InterviewEvaluationService(session).get(session_id, user.id)
    return _to_read(evaluation, items)


@router.post(
    "/{session_id}/evaluation", response_model=EvaluationRead, summary="生成或重新生成评估报告"
)
async def generate_evaluation(
    session_id: int, user: CurrentUser, session: DbSession
) -> EvaluationRead:
    """Score the finished transcript against the planned dimensions."""
    evaluation, items = await InterviewEvaluationService(session).generate(session_id, user.id)
    return _to_read(evaluation, items)
