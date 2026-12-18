"""Integration tests for the configuration services."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.schemas.config import (
    InterviewQuestionCreate,
    InterviewTemplateCreate,
    InterviewTemplateUpdate,
    JobPositionCreate,
    JobPositionUpdate,
)
from app.services.config_service import (
    InterviewQuestionService,
    InterviewTemplateService,
    JobPositionService,
)
from tests.helpers import run_with_session


def test_job_position_crud() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = JobPositionService(session)
        job = await service.create(
            JobPositionCreate(code="java-backend", name="Java 后端", tech_stack=["Java", "MySQL"]),
            1,
        )
        assert job.id > 0
        assert job.tech_stack == ["Java", "MySQL"]
        assert job.created_by == 1

        with pytest.raises(ConflictError, match="岗位编码已存在"):
            await service.create(JobPositionCreate(code="java-backend", name="重复"), 1)

        updated = await service.update(job, JobPositionUpdate(difficulty="hard", status="archived"))
        assert updated.difficulty == "hard"
        assert updated.status == "archived"
        rows, total = await service.list_page(1, 10)
        assert (len(rows), total) == (1, 1)
        await service.delete(job)
        assert await service.get(job.id) is None

    run_with_session(scenario)


def test_question_validates_job_reference() -> None:
    async def scenario(session: AsyncSession) -> None:
        job = await JobPositionService(session).create(
            JobPositionCreate(code="python-backend", name="Python 后端"), 1
        )
        service = InterviewQuestionService(session)
        with pytest.raises(NotFoundError, match="岗位不存在"):
            await service.create(InterviewQuestionCreate(question_text="x", job_id=999), 1)
        question = await service.create(
            InterviewQuestionCreate(
                question_text="解释 GIL", job_id=job.id, tags=["Python", "并发"]
            ),
            1,
        )
        assert question.tags == ["Python", "并发"]
        rows, total = await service.list_page(1, 10, service.model.job_id == job.id)
        assert (len(rows), total) == (1, 1)

    run_with_session(scenario)


def test_template_crud_with_json_config() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = InterviewTemplateService(session)
        template = await service.create(
            InterviewTemplateCreate(name="标准技术面", question_count=8, config={"mode": "tech"}), 1
        )
        assert template.config == {"mode": "tech"}
        updated = await service.apply_update(
            template, InterviewTemplateUpdate(question_count=12, config={"mode": "mixed"})
        )
        assert updated.question_count == 12
        assert updated.config == {"mode": "mixed"}
        with pytest.raises(NotFoundError, match="面试模板不存在"):
            await service.get_or_404(999)

    run_with_session(scenario)
