"""Question bank CRUD endpoints."""

from fastapi import APIRouter, Query
from sqlalchemy.sql.elements import ColumnElement

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.models.interview_question import InterviewQuestion
from app.schemas.common import Page
from app.schemas.config import (
    InterviewQuestionCreate,
    InterviewQuestionRead,
    InterviewQuestionUpdate,
)
from app.services.config_service import InterviewQuestionService

router = APIRouter(prefix="/interview-questions")


@router.get("", response_model=Page[InterviewQuestionRead], summary="分页查询题目")
async def list_questions(
    _: CurrentUser,
    session: DbSession,
    job_id: int | None = Query(default=None),
    category: str | None = Query(default=None, max_length=64),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[InterviewQuestionRead]:
    """List questions, optionally filtered by job position or industry category."""
    conditions: list[ColumnElement[bool]] = []
    if job_id is not None:
        conditions.append(InterviewQuestion.job_id == job_id)
    if category is not None:
        conditions.append(InterviewQuestion.category == category)
    rows, total = await InterviewQuestionService(session).list_page(page, page_size, *conditions)
    return Page[InterviewQuestionRead](
        items=[InterviewQuestionRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{question_id}", response_model=InterviewQuestionRead, summary="查询题目详情")
async def get_question(
    question_id: int, _: CurrentUser, session: DbSession
) -> InterviewQuestionRead:
    """Return one question or 404."""
    entity = await InterviewQuestionService(session).get_or_404(question_id)
    return InterviewQuestionRead.model_validate(entity)


@router.post("", response_model=InterviewQuestionRead, status_code=201, summary="新增题目")
async def create_question(
    payload: InterviewQuestionCreate, user: CurrentUser, session: DbSession
) -> InterviewQuestionRead:
    """Add a question to the bank."""
    entity = await InterviewQuestionService(session).create(payload, user.id)
    return InterviewQuestionRead.model_validate(entity)


@router.patch("/{question_id}", response_model=InterviewQuestionRead, summary="修改题目")
async def update_question(
    question_id: int,
    payload: InterviewQuestionUpdate,
    _: CurrentUser,
    session: DbSession,
) -> InterviewQuestionRead:
    """Apply a partial update to a question."""
    service = InterviewQuestionService(session)
    entity = await service.get_or_404(question_id)
    return InterviewQuestionRead.model_validate(await service.apply_update(entity, payload))


@router.delete("/{question_id}", status_code=204, summary="删除题目（管理员）")
async def delete_question(question_id: int, _: AdminUser, session: DbSession) -> None:
    """Delete a question; restricted to admins."""
    service = InterviewQuestionService(session)
    await service.delete(await service.get_or_404(question_id))
