"""Authentication DTOs, analogous to Java LoginDTO / TokenVO."""

from pydantic import BaseModel, Field

from app.schemas.user import UserRead


class LoginRequest(BaseModel):
    """Credentials accepted by the login endpoint."""

    username: str = Field(min_length=1, max_length=64, description="用户名")
    password: str = Field(min_length=1, max_length=72, description="明文密码")


class TokenResponse(BaseModel):
    """Bearer token plus the authenticated user snapshot."""

    access_token: str = Field(description="JWT 访问令牌")
    token_type: str = Field(default="bearer", description="令牌类型")
    expires_in: int = Field(description="有效期（秒）")
    user: UserRead = Field(description="当前用户信息")


class TokenPayload(BaseModel):
    """Validated claims contained in a decoded access token."""

    sub: int = Field(description="用户 ID")
    role: str = Field(description="角色")
    exp: int = Field(description="过期时间（Unix 秒）")
