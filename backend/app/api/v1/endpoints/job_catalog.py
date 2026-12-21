"""Standard job catalog endpoints (read-only for users)."""

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.models.job_catalog import JobCatalog
from app.schemas.resume import JobCatalogRead

router = APIRouter(prefix="/job-catalog")


@router.get("", response_model=list[JobCatalogRead], summary="查询标准岗位字典")
async def list_catalog(
    _: CurrentUser,
    session: DbSession,
    category_l1: str | None = Query(default=None, max_length=64),
) -> list[JobCatalogRead]:
    """Return active positions grouped-ready for a cascading selector."""
    stmt = select(JobCatalog).where(JobCatalog.status == "active")
    if category_l1 is not None:
        stmt = stmt.where(JobCatalog.category_l1 == category_l1)
    rows = (await session.execute(stmt.order_by(JobCatalog.sort_no))).scalars().all()
    return [JobCatalogRead.model_validate(row) for row in rows]
