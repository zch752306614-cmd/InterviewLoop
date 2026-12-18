"""User business logic, analogous to a Spring @Service with a transaction boundary."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.core.security import hash_password_async, verify_password_async
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


class UserService:
    """Account registration, authentication and profile operations."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind the service to one request-scoped async session."""
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        """Look up an account by primary key."""
        result = await self._session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        """Look up an account by its unique username."""
        result = await self._session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def create(self, payload: UserCreate) -> User:
        """Register a new account after checking uniqueness."""
        existing = await self._session.execute(
            select(User).where(
                (User.username == payload.username) | (User.email == str(payload.email))
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise ConflictError("用户名或邮箱已被注册")

        user = User(
            username=payload.username,
            email=str(payload.email),
            password_hash=await hash_password_async(payload.password),
            full_name=payload.full_name,
            role=payload.role,
            status="active",
        )
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError as exc:
            # 并发注册下唯一索引兜底，避免把数据库异常直接抛给客户端
            raise ConflictError("用户名或邮箱已被注册") from exc
        await self._session.refresh(user)
        return user

    async def authenticate(self, username: str, password: str) -> User | None:
        """Verify credentials, returning None for any failure (uniform 401)."""
        user = await self.get_by_username(username)
        if user is None or user.status != "active":
            return None
        if not await verify_password_async(password, user.password_hash):
            return None
        return user

    async def update_profile(self, user: User, payload: UserUpdate) -> User:
        """Update editable profile fields on a managed entity."""
        user.full_name = payload.full_name
        await self._session.flush()
        await self._session.refresh(user)
        return user

    async def list_users(self, page: int, page_size: int) -> tuple[list[User], int]:
        """Return a page of accounts and the total count."""
        total = await self._session.scalar(select(func.count()).select_from(User))
        result = await self._session.execute(
            select(User).order_by(User.id).offset((page - 1) * page_size).limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)
