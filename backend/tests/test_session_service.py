"""Integration tests for interview sessions and conversation history."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, InvalidStateError, NotFoundError
from app.schemas.config import InterviewTemplateCreate, JobPositionCreate
from app.schemas.session import MessageCreate, SessionCreate
from app.services.config_service import InterviewTemplateService, JobPositionService
from app.services.interview_session_service import InterviewSessionService
from tests.helpers import run_with_session
from tests.m4_helpers import seed_m4_context


def test_full_session_lifecycle() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, catalog = await seed_m4_context(session)
        service = InterviewSessionService(session)
        entity = await service.create(
            SessionCreate(title="Java 后端模拟面", resume_id=resume.id, catalog_id=catalog.id), 1
        )
        assert entity.status == "created"
        assert entity.current_round == 0
        assert entity.planned_question_count == 10

        entity = await service.transition(entity.id, 1, "in_progress")
        assert entity.status == "in_progress" and entity.started_at is not None
        entity = await service.transition(entity.id, 1, "paused")
        assert entity.paused_at is not None
        entity = await service.transition(entity.id, 1, "in_progress")
        assert entity.paused_at is None

        message = await service.append_message(
            entity.id, 1, MessageCreate(role="interviewer", content="请介绍 Spring IOC")
        )
        assert message.round_no == 1
        rows, total = await service.list_messages(entity.id, 1, 1, 50)
        assert (len(rows), total) == (1, 1)

        entity = await service.transition(entity.id, 1, "completed")
        assert entity.ended_at is not None
        assert entity.current_round == 1
        with pytest.raises(InvalidStateError, match="不允许流转"):
            await service.transition(entity.id, 1, "in_progress")
        with pytest.raises(InvalidStateError, match="仅进行中"):
            await service.append_message(
                entity.id, 1, MessageCreate(role="candidate", content="回答")
            )

    run_with_session(scenario)


def test_template_supplies_default_question_count() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, catalog = await seed_m4_context(session)
        job = await JobPositionService(session).create(
            JobPositionCreate(code="backend", name="后端"), 1
        )
        template = await InterviewTemplateService(session).create(
            InterviewTemplateCreate(name="快速面", question_count=6, job_id=job.id), 1
        )
        entity = await InterviewSessionService(session).create(
            SessionCreate(
                title="模板面",
                resume_id=resume.id,
                catalog_id=catalog.id,
                template_id=template.id,
            ),
            1,
        )
        assert entity.planned_question_count == 6
        with pytest.raises(NotFoundError, match="面试模板不存在"):
            await InterviewSessionService(session).create(
                SessionCreate(
                    title="坏模板",
                    resume_id=resume.id,
                    catalog_id=catalog.id,
                    template_id=999,
                ),
                1,
            )

    run_with_session(scenario)


def test_ownership_is_enforced() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, catalog = await seed_m4_context(session)
        service = InterviewSessionService(session)
        entity = await service.create(
            SessionCreate(title="私有会话", resume_id=resume.id, catalog_id=catalog.id), 1
        )
        with pytest.raises(ForbiddenError, match="无权访问"):
            await service.get_owned_or_404(entity.id, 2)
        with pytest.raises(NotFoundError, match="面试会话不存在"):
            await service.get_owned_or_404(999, 1)
        rows, total = await service.list_page(2, 1, 20)
        assert (len(rows), total) == (0, 0)

    run_with_session(scenario)
