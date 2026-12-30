"""Interview plan endpoints: generation, read and item progress."""

from fastapi import APIRouter

from app.api.deps import AccessibleSession, AdminUser, DbSession
from app.models.interview_plan import InterviewPlan, InterviewPlanItem
from app.schemas.planning import PlanItemRead, PlanItemStatusUpdate, PlanRead
from app.services.planning_service import InterviewPlanService

router = APIRouter(prefix="/interview-sessions")


def _to_read(plan: InterviewPlan, items: list[InterviewPlanItem]) -> PlanRead:
    """Assemble the plan DTO with ordered items."""
    return PlanRead(
        id=plan.id,
        session_id=plan.session_id,
        resume_id=plan.resume_id,
        catalog_id=plan.catalog_id,
        prompt_code=plan.prompt_code,
        provider=plan.provider,
        model=plan.model,
        summary=plan.summary,
        status=plan.status,
        created_at=plan.created_at,
        items=[PlanItemRead.model_validate(item) for item in items],
    )


@router.get("/{session_id}/plan", response_model=PlanRead, summary="查询面试计划")
async def get_plan(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> PlanRead:
    """Return the generated plan, or 404 when it does not exist yet."""
    plan, items = await InterviewPlanService(session).get(session_id, accessible.user_id)
    return _to_read(plan, items)


@router.post("/{session_id}/plan", response_model=PlanRead, summary="生成或重新生成面试计划")
async def generate_plan(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> PlanRead:
    """Ground the plan in the structured resume and the standard catalog position."""
    plan, items = await InterviewPlanService(session).generate(session_id, accessible.user_id)
    return _to_read(plan, items)


@router.patch(
    "/{session_id}/plan/items/{item_id}",
    response_model=PlanItemRead,
    summary="更新面试计划项进度",
)
async def update_plan_item(
    session_id: int,
    item_id: int,
    payload: PlanItemStatusUpdate,
    _: AdminUser,
    accessible: AccessibleSession,
    session: DbSession,
) -> PlanItemRead:
    """Mark one dimension as pending/done/skipped."""
    item = await InterviewPlanService(session).update_item_status(
        session_id, item_id, payload.status, accessible.user_id
    )
    return PlanItemRead.model_validate(item)
