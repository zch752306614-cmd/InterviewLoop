"""Prompt template endpoints: read-only for users, editable by admins."""

from fastapi import APIRouter

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.schemas.planning import PromptTemplateRead, PromptTemplateUpdate
from app.services.prompt_service import PromptTemplateService

router = APIRouter(prefix="/prompt-templates")


@router.get("", response_model=list[PromptTemplateRead], summary="查询 Prompt 模板列表")
async def list_templates(_: CurrentUser, session: DbSession) -> list[PromptTemplateRead]:
    """Return every versioned prompt template."""
    rows = await PromptTemplateService(session).list_all()
    return [PromptTemplateRead.model_validate(row) for row in rows]


@router.get("/{code}", response_model=PromptTemplateRead, summary="查询单个 Prompt 模板")
async def get_template(code: str, _: CurrentUser, session: DbSession) -> PromptTemplateRead:
    """Return one template by code."""
    result = await PromptTemplateService(session).list_all()
    entity = next((row for row in result if row.code == code), None)
    if entity is None:
        raise NotFoundError("Prompt 模板不存在")
    return PromptTemplateRead.model_validate(entity)


@router.patch("/{code}", response_model=PromptTemplateRead, summary="更新 Prompt 模板（管理员）")
async def update_template(
    code: str, payload: PromptTemplateUpdate, _: AdminUser, session: DbSession
) -> PromptTemplateRead:
    """Apply an admin edit; the service bumps the version on any real change."""
    entity = await PromptTemplateService(session).update(code, payload)
    return PromptTemplateRead.model_validate(entity)
