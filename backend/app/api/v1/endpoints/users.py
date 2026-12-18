"""User management endpoints."""

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.user import UserRead, UserUpdate
from app.services.user_service import UserService

router = APIRouter(prefix="/users")


@router.patch("/me", response_model=UserRead, summary="修改当前用户资料")
async def update_me(payload: UserUpdate, user: CurrentUser, session: DbSession) -> UserRead:
    """Update the caller's display name."""
    updated = await UserService(session).update_profile(user, payload)
    return UserRead.model_validate(updated)


@router.get("", response_model=Page[UserRead], summary="分页查询用户（管理员）")
async def list_users(
    _: AdminUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[UserRead]:
    """List accounts; guarded by the admin role."""
    users, total = await UserService(session).list_users(page, page_size)
    return Page[UserRead](
        items=[UserRead.model_validate(item) for item in users],
        total=total,
        page=page,
        page_size=page_size,
    )
