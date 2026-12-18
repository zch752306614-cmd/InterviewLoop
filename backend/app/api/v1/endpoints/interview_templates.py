"""Interview template CRUD endpoints."""

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.config import (
    InterviewTemplateCreate,
    InterviewTemplateRead,
    InterviewTemplateUpdate,
)
from app.services.config_service import InterviewTemplateService

router = APIRouter(prefix="/interview-templates")


@router.get("", response_model=Page[InterviewTemplateRead], summary="分页查询面试模板")
async def list_templates(
    _: CurrentUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[InterviewTemplateRead]:
    """List interview templates."""
    rows, total = await InterviewTemplateService(session).list_page(page, page_size)
    return Page[InterviewTemplateRead](
        items=[InterviewTemplateRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{template_id}", response_model=InterviewTemplateRead, summary="查询模板详情")
async def get_template(
    template_id: int, _: CurrentUser, session: DbSession
) -> InterviewTemplateRead:
    """Return one template or 404."""
    entity = await InterviewTemplateService(session).get_or_404(template_id)
    return InterviewTemplateRead.model_validate(entity)


@router.post("", response_model=InterviewTemplateRead, status_code=201, summary="新增面试模板")
async def create_template(
    payload: InterviewTemplateCreate, user: CurrentUser, session: DbSession
) -> InterviewTemplateRead:
    """Create an interview blueprint."""
    entity = await InterviewTemplateService(session).create(payload, user.id)
    return InterviewTemplateRead.model_validate(entity)


@router.patch("/{template_id}", response_model=InterviewTemplateRead, summary="修改面试模板")
async def update_template(
    template_id: int,
    payload: InterviewTemplateUpdate,
    _: CurrentUser,
    session: DbSession,
) -> InterviewTemplateRead:
    """Apply a partial update to a template."""
    service = InterviewTemplateService(session)
    entity = await service.get_or_404(template_id)
    return InterviewTemplateRead.model_validate(await service.apply_update(entity, payload))


@router.delete("/{template_id}", status_code=204, summary="删除模板（管理员）")
async def delete_template(template_id: int, _: AdminUser, session: DbSession) -> None:
    """Delete a template; restricted to admins."""
    service = InterviewTemplateService(session)
    await service.delete(await service.get_or_404(template_id))
