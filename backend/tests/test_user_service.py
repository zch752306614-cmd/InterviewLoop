"""Integration tests for the user service on an isolated SQLite database."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError
from app.schemas.user import UserCreate, UserUpdate
from app.services.user_service import UserService
from tests.helpers import run_with_session


def test_register_authenticate_and_update() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        created = await service.create(
            UserCreate(username="alice", email="alice@example.com", password="Passw0rd!")
        )
        assert created.id > 0
        assert created.role == "candidate"
        assert created.password_hash.startswith("$2b$")

        assert await service.authenticate("alice", "Passw0rd!") is not None
        assert await service.authenticate("alice", "bad-password") is None
        assert await service.authenticate("missing", "Passw0rd!") is None

        updated = await service.update_profile(created, UserUpdate(full_name="张三"))
        assert updated.full_name == "张三"

    run_with_session(scenario)


def test_duplicate_registration_is_conflict() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        await service.create(
            UserCreate(username="bob", email="bob@example.com", password="Passw0rd!")
        )
        with pytest.raises(ConflictError, match="已被注册"):
            await service.create(
                UserCreate(username="bob", email="other@example.com", password="Passw0rd!")
            )

    run_with_session(scenario)


def test_disabled_user_cannot_authenticate() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        user = await service.create(
            UserCreate(username="carol", email="carol@example.com", password="Passw0rd!")
        )
        user.status = "disabled"
        await session.flush()
        assert await service.authenticate("carol", "Passw0rd!") is None

    run_with_session(scenario)


def test_list_users_pagination() -> None:
    async def scenario(session: AsyncSession) -> None:
        service = UserService(session)
        for index in range(3):
            await service.create(
                UserCreate(
                    username=f"user{index}",
                    email=f"user{index}@example.com",
                    password="Passw0rd!",
                )
            )
        rows, total = await service.list_users(1, 2)
        assert total == 3
        assert len(rows) == 2

    run_with_session(scenario)
