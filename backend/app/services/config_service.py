"""Business rules for job positions, questions and interview templates."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.errors import ConflictError, NotFoundError
from app.models.interview_question import InterviewQuestion
from app.models.interview_template import InterviewTemplate
from app.models.job_position import JobPosition
from app.schemas.config import (
    InterviewQuestionBulkCreate,
    InterviewQuestionBulkRead,
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
    InterviewTemplateCreate,
    InterviewTemplateUpdate,
    JobPositionCreate,
)
from app.services.question_hash import hash_question_text
from app.services.repository import Repository


class JobPositionService(Repository[JobPosition]):
    """Job position-specific rules on top of the generic repository."""

    model = JobPosition

    async def create(self, payload: JobPositionCreate, user_id: int) -> JobPosition:
        """Create a position with a unique code."""
        if await self.get_by(JobPosition.code == payload.code) is not None:
            raise ConflictError("岗位编码已存在")
        try:
            return await self.add(payload, created_by=user_id)
        except IntegrityError as exc:
            raise ConflictError("岗位编码已存在") from exc

    async def get_or_404(self, job_id: int) -> JobPosition:
        """Return the position or raise a 404 business error."""
        entity = await self.get(job_id)
        if entity is None:
            raise NotFoundError("岗位不存在")
        return entity


class InterviewQuestionService(Repository[InterviewQuestion]):
    """Question bank-specific rules: job reference, text dedupe and batch import."""

    model = InterviewQuestion

    @staticmethod
    def _resolve_category_l1(category: str, category_l1: str | None) -> str:
        """Default the industry bucket to the legacy category when omitted."""
        return category_l1 or category

    async def _ensure_job(self, job_id: int | None) -> None:
        """Validate the optional job position reference."""
        if job_id is not None:
            await JobPositionService(self._session).get_or_404(job_id)

    async def create(self, payload: InterviewQuestionCreate, user_id: int) -> InterviewQuestion:
        """Create a question, validating the job reference and normalized text uniqueness."""
        await self._ensure_job(payload.job_id)
        qhash = hash_question_text(payload.question_text)
        if await self.get_by(InterviewQuestion.question_hash == qhash) is not None:
            raise ConflictError("题目已存在")
        try:
            return await self.add(
                payload,
                created_by=user_id,
                question_hash=qhash,
                category_l1=self._resolve_category_l1(payload.category, payload.category_l1),
            )
        except IntegrityError as exc:
            raise ConflictError("题目已存在") from exc

    async def get_or_404(self, question_id: int) -> InterviewQuestion:
        """Return the question or raise a 404 business error."""
        entity = await self.get(question_id)
        if entity is None:
            raise NotFoundError("题目不存在")
        return entity

    async def apply_update(
        self, entity: InterviewQuestion, payload: InterviewQuestionUpdate
    ) -> InterviewQuestion:
        """Apply a partial update, validating job reference and text uniqueness."""
        if payload.job_id is not None:
            await self._ensure_job(payload.job_id)
        data = payload.model_dump(exclude_unset=True)
        extra: dict[str, object] = {}
        if "question_text" in data:
            qhash = hash_question_text(str(data["question_text"]))
            duplicate = await self.get_by(InterviewQuestion.question_hash == qhash)
            if duplicate is not None and duplicate.id != entity.id:
                raise ConflictError("题目已存在")
            extra["question_hash"] = qhash
        if "category_l1" in data and data["category_l1"] is None:
            extra["category_l1"] = str(data.get("category", entity.category))
        return await super().update(entity, payload, extra=extra)

    async def bulk_create(
        self, payload: InterviewQuestionBulkCreate, user_id: int
    ) -> InterviewQuestionBulkRead:
        """Insert a batch idempotently in one transaction, skipping duplicate questions."""
        job_ids = {item.job_id for item in payload.items if item.job_id is not None}
        if job_ids:
            valid_jobs = set(
                (
                    await self._session.scalars(
                        select(JobPosition.id).where(JobPosition.id.in_(job_ids))
                    )
                ).all()
            )
            if len(valid_jobs) != len(job_ids):
                raise NotFoundError("批量题目引用的岗位不存在")

        existing = set((await self._session.scalars(select(InterviewQuestion.question_hash))).all())
        created = 0
        skipped = 0
        for item in payload.items:
            qhash = hash_question_text(item.question_text)
            if qhash in existing:
                skipped += 1
                continue
            existing.add(qhash)
            self._session.add(
                InterviewQuestion(
                    job_id=item.job_id,
                    category=item.category,
                    category_l1=self._resolve_category_l1(item.category, item.category_l1),
                    capability_domain=item.capability_domain,
                    question_text=item.question_text,
                    question_hash=qhash,
                    difficulty=item.difficulty,
                    reference_answer=item.reference_answer,
                    tags=item.tags,
                    status=item.status,
                    source=payload.source,
                    created_by=user_id,
                )
            )
            created += 1
        if created:
            await self._session.flush()
            await self._session.commit()
        return InterviewQuestionBulkRead(created=created, skipped=skipped)


class InterviewTemplateService(Repository[InterviewTemplate]):
    """Interview template-specific rules."""

    model = InterviewTemplate

    async def create(self, payload: InterviewTemplateCreate, user_id: int) -> InterviewTemplate:
        """Create a template, validating the optional job reference."""
        if payload.job_id is not None:
            await JobPositionService(self._session).get_or_404(payload.job_id)
        return await self.add(payload, created_by=user_id)

    async def get_or_404(self, template_id: int) -> InterviewTemplate:
        """Return the template or raise a 404 business error."""
        entity = await self.get(template_id)
        if entity is None:
            raise NotFoundError("面试模板不存在")
        return entity

    async def apply_update(
        self, entity: InterviewTemplate, payload: InterviewTemplateUpdate
    ) -> InterviewTemplate:
        """Apply a partial update, validating the new job reference."""
        if payload.job_id is not None:
            await JobPositionService(self._session).get_or_404(payload.job_id)
        return await super().update(entity, payload)
