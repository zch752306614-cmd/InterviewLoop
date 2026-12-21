"""Shared M5 fixtures: user, resume, catalog, templates and one session."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_session import InterviewSession
from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.schemas.session import SessionCreate
from app.services.interview_session_service import InterviewSessionService
from app.services.prompt_service import ensure_prompt_templates
from tests.m4_helpers import seed_m4_context


async def seed_m5_context(
    session: AsyncSession,
) -> tuple[Resume, JobCatalog, InterviewSession]:
    """Create the minimal graph required by plan generation."""
    resume, catalog = await seed_m4_context(session)
    await ensure_prompt_templates(session)
    entity = await InterviewSessionService(session).create(
        SessionCreate(
            title="M5 测试面试",
            resume_id=resume.id,
            catalog_id=catalog.id,
            planned_question_count=3,
        ),
        1,
    )
    return resume, catalog, entity
