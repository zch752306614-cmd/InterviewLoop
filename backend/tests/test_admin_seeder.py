"""Integration tests for idempotent admin initialization on SQLite."""

import pytest
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.user import UserCreate
from app.services.admin_seeder import SeedAdminConfig, ensure_admin
from app.services.user_service import UserService
from tests.helpers import run_with_session


def config(password: str = "AdminPassw0rd!") -> SeedAdminConfig:
    """Build a deterministic seeder configuration for one scenario."""
    return SeedAdminConfig(
        username="il_admin",
        email="il_admin@example.com",
        password=SecretStr(password),
    )


def test_seed_creates_admin_and_is_idempotent() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        user, changes = await ensure_admin(session, config())
        assert changes == ["created"]
        assert user.role == "admin"
        assert user.status == "active"
        assert user.password_hash.startswith("$2b$")
        assert await service.authenticate("il_admin", "AdminPassw0rd!") is not None

        again, changes = await ensure_admin(session, config())
        assert again.id == user.id
        assert changes == []

        rows = (await session.execute(select(User))).scalars().all()
        assert len(rows) == 1

    run_with_session(scenario)


def test_seed_promotes_existing_candidate() -> None:
    async def scenario(session: AsyncSession) -> None:
        await UserService(session).create(
            UserCreate(
                username="il_admin",
                email="il_admin@example.com",
                password="OldPassw0rd!",
            )
        )
        user, changes = await ensure_admin(session, config())
        assert user.role == "admin"
        assert "role->admin" in changes
        assert "password" in changes
        assert await UserService(session).authenticate("il_admin", "AdminPassw0rd!") is not None
        assert await UserService(session).authenticate("il_admin", "OldPassw0rd!") is None

        rows = (await session.execute(select(User))).scalars().all()
        assert len(rows) == 1

    run_with_session(scenario)


def test_seed_rotates_password_when_config_changes() -> None:
    async def scenario(session: AsyncSession) -> None:
        await ensure_admin(session, config())
        _, changes = await ensure_admin(session, config("AnotherPassw0rd!"))
        assert changes == ["password"]
        service = UserService(session)
        assert await service.authenticate("il_admin", "AnotherPassw0rd!") is not None
        assert await service.authenticate("il_admin", "AdminPassw0rd!") is None

    run_with_session(scenario)


def test_seed_rejects_email_owned_by_another_account() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        await service.create(
            UserCreate(username="someone", email="il_admin@example.com", password="Passw0rd!")
        )
        with pytest.raises(ValueError, match="邮箱已被其他账号占用"):
            await ensure_admin(session, config())

    run_with_session(scenario)
