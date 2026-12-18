"""Idempotent admin initialization, analogous to a Spring CommandLineRunner.

注册接口刻意不接受 admin 角色，管理员只能由本模块从受控配置创建。
核心逻辑放在 services 层而非脚本中，便于用 SQLite 集成测试覆盖幂等语义。
"""

from pydantic import BaseModel, EmailStr, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import (
    BCRYPT_MAX_BYTES,
    hash_password_async,
    verify_password_async,
)
from app.models.user import User


class SeedAdminConfig(BaseModel):
    """Validated seeder input, keeping credential checks out of the CLI layer."""

    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_]+$")
    email: EmailStr
    password: SecretStr

    @classmethod
    def from_settings(cls) -> "SeedAdminConfig":
        """Read the credentials configured in .env and validate them."""
        config = cls(
            username=settings.seed_admin_username,
            email=settings.seed_admin_email,
            password=settings.seed_admin_password,
        )
        raw = config.password.get_secret_value()
        if len(raw.encode("utf-8")) > BCRYPT_MAX_BYTES:
            raise ValueError("管理员密码超过 bcrypt 的 72 字节上限")
        if len(raw) < 8:
            raise ValueError("管理员密码至少 8 个字符")
        return config


async def ensure_admin(session: AsyncSession, config: SeedAdminConfig) -> tuple[User, list[str]]:
    """Create or reconcile the admin account; returns the entity and applied changes.

    重复执行且配置不变时返回空变更列表，不写库、不重复做 bcrypt 哈希。
    """
    username = config.username
    email = str(config.email)
    password = config.password.get_secret_value()

    by_name = (
        await session.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    by_email = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if by_email is not None and (by_name is None or by_email.id != by_name.id):
        raise ValueError("管理员邮箱已被其他账号占用")

    if by_name is None:
        user = User(
            username=username,
            email=email,
            password_hash=await hash_password_async(password),
            full_name="",
            role="admin",
            status="active",
        )
        session.add(user)
        await session.flush()
        await session.commit()
        await session.refresh(user)
        return user, ["created"]

    changes: list[str] = []
    if by_name.role != "admin":
        by_name.role = "admin"
        changes.append("role->admin")
    if by_name.status != "active":
        by_name.status = "active"
        changes.append("status->active")
    if by_name.email != email:
        by_name.email = email
        changes.append("email")
    if not await verify_password_async(password, by_name.password_hash):
        by_name.password_hash = await hash_password_async(password)
        changes.append("password")

    if changes:
        await session.flush()
        await session.commit()
        await session.refresh(by_name)
    return by_name, changes
