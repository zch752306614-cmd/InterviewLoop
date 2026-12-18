"""Business rules for job positions, questions and interview templates."""

from sqlalchemy.exc import IntegrityError

from app.core.errors import ConflictError, NotFoundError
from app.models.interview_question import InterviewQuestion
from app.models.interview_template import InterviewTemplate
from app.models.job_position import JobPosition
from app.schemas.config import (
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
    InterviewTemplateCreate,
    InterviewTemplateUpdate,
    JobPositionCreate,
)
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
    """Question bank-specific rules."""

    model = InterviewQuestion

    async def create(self, payload: InterviewQuestionCreate, user_id: int) -> InterviewQuestion:
        """Create a question, validating the optional job reference."""
        if payload.job_id is not None:
            await JobPositionService(self._session).get_or_404(payload.job_id)
        return await self.add(payload, created_by=user_id)

    async def get_or_404(self, question_id: int) -> InterviewQuestion:
        """Return the question or raise a 404 business error."""
        entity = await self.get(question_id)
        if entity is None:
            raise NotFoundError("题目不存在")
        return entity

    async def apply_update(
        self, entity: InterviewQuestion, payload: InterviewQuestionUpdate
    ) -> InterviewQuestion:
        """Apply a partial update, validating the new job reference."""
        if payload.job_id is not None:
            await JobPositionService(self._session).get_or_404(payload.job_id)
        return await super().update(entity, payload)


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
