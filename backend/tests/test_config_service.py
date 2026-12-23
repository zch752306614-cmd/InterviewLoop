"""Integration tests for the configuration services."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.schemas.config import (
    InterviewQuestionBulkCreate,
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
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
from app.services.question_hash import hash_question_text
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


def test_question_dedupe_and_bulk_import() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = InterviewQuestionService(session)
        created = await service.create(
            InterviewQuestionCreate(question_text="如何做估值？", category="金融财会"), 1
        )
        assert created.category_l1 == "金融财会"
        assert created.status == "active" and created.source == "manual"
        assert created.question_hash == hash_question_text("如何做估值？")

        with pytest.raises(ConflictError, match="题目已存在"):
            await service.create(
                InterviewQuestionCreate(question_text="  如何做估值？ ", category="金融财会"), 1
            )
        other = await service.create(
            InterviewQuestionCreate(question_text="如何做尽调？", category="金融财会"), 1
        )
        with pytest.raises(ConflictError, match="题目已存在"):
            await service.apply_update(
                created, InterviewQuestionUpdate(question_text=other.question_text)
            )

        result = await service.bulk_create(
            InterviewQuestionBulkCreate(
                source="llm",
                items=[
                    InterviewQuestionCreate(question_text="如何做估值？", category="金融财会"),
                    InterviewQuestionCreate(
                        question_text="如何做尽调？",
                        category="金融财会",
                        capability_domain="尽调、风控",
                    ),
                    InterviewQuestionCreate(question_text="如何做尽调？", category="金融财会"),
                    InterviewQuestionCreate(question_text="如何做临床核查？", category="医疗健康"),
                ],
            ),
            1,
        )
        assert (result.created, result.skipped) == (1, 3)
        rows, total = await service.list_page(1, 10)
        assert total == 3
        assert {row.source for row in rows} == {"manual", "llm"}
        medical, count = await service.list_page(1, 10, service.model.category_l1 == "医疗健康")
        assert (len(medical), count) == (1, 1)
        assert medical[0].source == "llm"

        keyword_rows, kw_total = await service.list_page(
            1, 10, service.model.question_text.contains("尽调")
        )
        assert (len(keyword_rows), kw_total) == (1, 1)

        archived = await service.apply_update(rows[0], InterviewQuestionUpdate(status="archived"))
        assert archived.status == "archived"
        active_rows, active_total = await service.list_page(1, 10, service.model.status == "active")
        assert active_total == 2 and len(active_rows) == 2

        with pytest.raises(NotFoundError, match="批量题目引用的岗位不存在"):
            await service.bulk_create(
                InterviewQuestionBulkCreate(
                    items=[InterviewQuestionCreate(question_text="新题", job_id=999)]
                ),
                1,
            )

    run_with_session(scenario)
