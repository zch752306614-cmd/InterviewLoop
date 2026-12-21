"""Resume profile endpoints: LLM-based structured extraction (cached, re-runnable)."""

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models.resume_profile import ResumeProfile
from app.schemas.planning import ResumeProfileData, ResumeProfileRead
from app.services.planning_service import ResumeProfileService

router = APIRouter(prefix="/resumes")


def _to_read(entity: ResumeProfile) -> ResumeProfileRead:
    """Map the ORM row (JSON column) to the structured response DTO."""
    return ResumeProfileRead(
        id=entity.id,
        resume_id=entity.resume_id,
        profile=ResumeProfileData.model_validate(entity.profile_json),
        provider=entity.provider,
        model=entity.model,
        latency_ms=entity.latency_ms,
        prompt_code=entity.prompt_code,
        status=entity.status,
        created_at=entity.created_at,
    )


@router.get("/{resume_id}/profile", response_model=ResumeProfileRead, summary="查询结构化简历")
async def get_profile(resume_id: int, user: CurrentUser, session: DbSession) -> ResumeProfileRead:
    """Return the cached structured profile or 404 when not extracted yet."""
    entity = await ResumeProfileService(session).get(resume_id, user.id)
    if entity is None:
        raise NotFoundError("该简历尚未做结构化抽取")
    return _to_read(entity)


@router.post(
    "/{resume_id}/profile",
    response_model=ResumeProfileRead,
    summary="抽取或重抽取结构化简历",
)
async def extract_profile(
    resume_id: int,
    user: CurrentUser,
    session: DbSession,
    force: bool = Query(default=False, description="true 时忽略缓存重新调用 LLM"),
) -> ResumeProfileRead:
    """Extract structured fields with the versioned prompt; reuse cache by default."""
    entity = await ResumeProfileService(session).extract(resume_id, user.id, force=force)
    return _to_read(entity)
