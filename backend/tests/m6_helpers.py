"""Shared M6 fixtures: an in-progress session with a plan and a structured resume."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_plan import InterviewPlan, InterviewPlanItem
from app.models.interview_session import InterviewSession
from app.models.resume_profile import ResumeProfile
from app.schemas.planning import ResumeProfileData
from app.services.interview_session_service import InterviewSessionService
from tests.m5_helpers import seed_m5_context


async def seed_m6_context(
    session: AsyncSession, *, item_count: int = 3
) -> tuple[InterviewSession, InterviewPlan, list[InterviewPlanItem]]:
    """Create the minimal graph required by dynamic questioning, without any LLM call."""
    _, _, entity = await seed_m5_context(session)
    await InterviewSessionService(session).transition(entity.id, 1, "in_progress")

    session.add(
        ResumeProfile(
            resume_id=entity.resume_id,
            profile_json=ResumeProfileData(
                summary="六年 Python 后端经验", years_of_experience=6, skills=["FastAPI"]
            ).model_dump(),
            provider="stub",
            model="stub-model",
            latency_ms=1,
            prompt_code="resume_extract",
            status="ready",
            error_message="",
        )
    )
    plan = InterviewPlan(
        session_id=entity.id,
        resume_id=entity.resume_id,
        catalog_id=entity.catalog_id,
        prompt_code="plan_generate",
        provider="stub",
        model="stub-model",
        summary="测试计划",
        status="active",
    )
    session.add(plan)
    await session.flush()
    items = [
        InterviewPlanItem(
            plan_id=plan.id,
            seq=index,
            dimension=f"维度{index}",
            target_question=f"第{index}个技术问题？",
            skill_tags=["Python"],
            status="pending",
        )
        for index in range(1, item_count + 1)
    ]
    session.add_all(items)
    await session.commit()
    return entity, plan, items
