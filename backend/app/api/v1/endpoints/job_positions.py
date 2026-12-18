"""Job position CRUD endpoints."""

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.config import JobPositionCreate, JobPositionRead, JobPositionUpdate
from app.services.config_service import JobPositionService

router = APIRouter(prefix="/job-positions")


@router.get("", response_model=Page[JobPositionRead], summary="分页查询岗位")
async def list_positions(
    _: CurrentUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[JobPositionRead]:
    """List job positions ordered by id."""
    rows, total = await JobPositionService(session).list_page(page, page_size)
    return Page[JobPositionRead](
        items=[JobPositionRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{position_id}", response_model=JobPositionRead, summary="查询岗位详情")
async def get_position(position_id: int, _: CurrentUser, session: DbSession) -> JobPositionRead:
    """Return one position or 404."""
    entity = await JobPositionService(session).get_or_404(position_id)
    return JobPositionRead.model_validate(entity)


@router.post("", response_model=JobPositionRead, status_code=201, summary="新增岗位")
async def create_position(
    payload: JobPositionCreate, user: CurrentUser, session: DbSession
) -> JobPositionRead:
    """Create a position owned by the caller."""
    entity = await JobPositionService(session).create(payload, user.id)
    return JobPositionRead.model_validate(entity)


@router.patch("/{position_id}", response_model=JobPositionRead, summary="修改岗位")
async def update_position(
    position_id: int,
    payload: JobPositionUpdate,
    _: CurrentUser,
    session: DbSession,
) -> JobPositionRead:
    """Apply a partial update to a position."""
    service = JobPositionService(session)
    entity = await service.get_or_404(position_id)
    return JobPositionRead.model_validate(await service.update(entity, payload))


@router.delete("/{position_id}", status_code=204, summary="删除岗位（管理员）")
async def delete_position(position_id: int, _: AdminUser, session: DbSession) -> None:
    """Delete a position; restricted to admins."""
    service = JobPositionService(session)
    await service.delete(await service.get_or_404(position_id))
