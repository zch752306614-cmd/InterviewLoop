"""Reusable FastAPI dependencies, analogous to Spring's argument resolvers.

JWT 解析、用户装载、角色校验分层组合，Controller 只需声明所需依赖即可完成鉴权。
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.errors import AuthenticationError, ForbiddenError, NotFoundError
from app.core.security import decode_access_token
from app.models.interview_session import InterviewSession
from app.models.user import User
from app.services.user_service import UserService

bearer_scheme = HTTPBearer(auto_error=False)

DbSession = Annotated[AsyncSession, Depends(get_db_session)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    session: DbSession,
) -> User:
    """Resolve the bearer token to an active user entity."""
    if credentials is None:
        raise AuthenticationError("缺少访问令牌")
    payload = decode_access_token(credentials.credentials)
    if payload is None:
        raise AuthenticationError("令牌无效或已过期")
    user = await UserService(session).get_by_id(payload.sub)
    if user is None or user.status != "active":
        raise AuthenticationError("用户不存在或已停用")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> User:
    """Restrict an endpoint to the admin role."""
    if user.role != "admin":
        raise ForbiddenError("需要管理员权限")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


@dataclass(frozen=True, slots=True)
class AccessContext:
    """Caller identity plus whether the interviewer role may cross session owners."""

    user_id: int
    is_interviewer: bool


async def get_access_context(user: CurrentUser) -> AccessContext:
    """Resolve the session access scope for the current caller."""
    return AccessContext(user.id, user.role == "admin")


AccessContextDep = Annotated[AccessContext, Depends(get_access_context)]


async def get_accessible_session(
    session_id: int, access: AccessContextDep, session: DbSession
) -> InterviewSession:
    """Resolve one session: interviewers may cross owners, candidates may not."""
    entity = await session.get(InterviewSession, session_id)
    if entity is None:
        raise NotFoundError("面试会话不存在")
    if not access.is_interviewer and entity.user_id != access.user_id:
        raise ForbiddenError("无权访问该面试会话")
    return entity


AccessibleSession = Annotated[InterviewSession, Depends(get_accessible_session)]
