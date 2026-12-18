"""Test helpers: isolated async sessions backed by in-memory SQLite.

CI 不连接内网 MySQL，用同一套 ORM 模型在 SQLite 上跑真实业务 SQL，
保证「模型 / service / 迁移」三层定义一致。
"""

import asyncio
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models import Base


def run_with_session(body: Callable[[AsyncSession], Awaitable[None]]) -> None:
    """Run a coroutine with a fresh in-memory database in a single event loop."""

    async def scenario() -> None:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as session:
            await body(session)
        await engine.dispose()

    asyncio.run(scenario())
