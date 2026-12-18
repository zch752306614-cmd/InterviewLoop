"""Async SQLAlchemy engine and session factory.

Java 类比：DataSource + EntityManagerFactory，get_db_session 对应 @Transactional
绑定的会话生命周期。引擎与 session 工厂均懒加载，避免导入期产生连接副作用。
"""

from collections.abc import AsyncGenerator
from functools import lru_cache
from urllib.parse import quote_plus

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings


def database_url() -> str:
    """Build the async MySQL URL with a percent-encoded password."""
    password = quote_plus(settings.mysql_password.get_secret_value())
    return (
        f"mysql+asyncmy://{settings.mysql_user}:{password}"
        f"@{settings.mysql_host}:{settings.mysql_port}/{settings.mysql_db}"
    )


@lru_cache
def get_engine() -> AsyncEngine:
    """Build the async engine lazily on first use."""
    return create_async_engine(database_url(), pool_pre_ping=True, pool_recycle=3600, echo=False)


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """Return the cached session factory."""
    return async_sessionmaker(get_engine(), expire_on_commit=False)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a session for FastAPI dependency injection."""
    async with get_session_factory()() as session:
        yield session


async def ping_database() -> str:
    """Check connectivity and return the MySQL server version."""
    async with get_engine().connect() as conn:
        result = await conn.execute(text("SELECT VERSION()"))
        return str(result.scalar())
