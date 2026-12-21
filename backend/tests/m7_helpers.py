"""Shared M7 fixtures: a completed session with a plan and a short transcript."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_message import InterviewMessage
from app.models.interview_plan import InterviewPlan, InterviewPlanItem
from app.models.interview_session import InterviewSession
from app.services.interview_session_service import InterviewSessionService
from tests.m6_helpers import seed_m6_context

_TRANSCRIPT = (
    ("interviewer", "请介绍你在项目中的实际做法。"),
    ("candidate", "我负责过接口设计与性能优化，主要用 FastAPI 和 SQL 调优。"),
    ("interviewer", "遇到瓶颈时你怎么定位？"),
    ("candidate", "先看监控和慢查询，再做压测验证改动效果。"),
)


async def seed_m7_context(
    session: AsyncSession, *, item_count: int = 3, with_answers: bool = True
) -> tuple[InterviewSession, InterviewPlan, list[InterviewPlanItem]]:
    """Create a finished session graph required by evaluation, without any LLM call."""
    entity, plan, items = await seed_m6_context(session, item_count=item_count)
    if with_answers:
        for round_no, (role, content) in enumerate(_TRANSCRIPT, start=1):
            session.add(
                InterviewMessage(
                    session_id=entity.id, round_no=round_no, role=role, content=content
                )
            )
        await session.flush()
    await InterviewSessionService(session).transition(entity.id, 1, "completed")
    await session.commit()
    return entity, plan, items
