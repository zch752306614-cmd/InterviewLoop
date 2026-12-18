"""Authentication endpoints: register, login and current-user lookup."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.core.errors import AuthenticationError
from app.core.security import create_access_token
from app.schemas.auth import LoginRequest, TokenResponse
from app.schemas.user import UserCreate, UserRead
from app.services.user_service import UserService

router = APIRouter(prefix="/auth")


@router.post("/register", response_model=UserRead, status_code=201, summary="用户注册")
async def register(payload: UserCreate, session: DbSession) -> UserRead:
    """Create an account; admin role is never accepted from the client."""
    user = await UserService(session).create(payload)
    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse, summary="用户登录")
async def login(payload: LoginRequest, session: DbSession) -> TokenResponse:
    """Issue a signed JWT after verifying the password."""
    user = await UserService(session).authenticate(payload.username, payload.password)
    if user is None:
        raise AuthenticationError("用户名或密码错误")
    token, expires_in = create_access_token(user.id, user.role)
    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserRead.model_validate(user),
    )


@router.get("/me", response_model=UserRead, summary="获取当前用户")
async def read_current_user(user: CurrentUser) -> UserRead:
    """Return the profile embedded in the access token's subject."""
    return UserRead.model_validate(user)
