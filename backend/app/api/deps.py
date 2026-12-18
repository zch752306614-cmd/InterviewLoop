"""Reusable FastAPI dependencies, analogous to Spring's argument resolvers.

JWT 解析、用户装载、角色校验分层组合，Controller 只需声明所需依赖即可完成鉴权。
"""

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db_session
from app.core.errors import AuthenticationError, ForbiddenError
from app.core.security import decode_access_token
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
