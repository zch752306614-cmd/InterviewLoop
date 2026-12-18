"""Alembic async migration environment.

真实连接串由 app.core.database 从 backend/.env 注入，alembic.ini 不写凭据。
target_metadata 指向 app.models.Base，第四阶段定义实体后 autogenerate 即可生效。
"""

import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from alembic import context
from app.core.database import database_url
from app.models import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 目标库是共享业务库（已有 90+ 张其他系统表）：autogenerate 默认会为
# 「库里有但 metadata 里没有」的表生成 drop_table，必须显式过滤，只管理本项目前缀。
TABLE_PREFIX = "il_"
target_metadata = Base.metadata


def include_object(
    object: object,
    name: str | None,
    type_: str,
    reflected: bool,
    compare_to: object | None,
) -> bool:
    """Only track tables belonging to this project in the shared schema."""
    if type_ == "table":
        return bool(name and name.startswith(TABLE_PREFIX))
    return True


def configure_context(**kwargs: object) -> None:
    """Apply the shared-schema filter to both online and offline contexts."""
    context.configure(target_metadata=target_metadata, include_object=include_object, **kwargs)


def run_migrations_offline() -> None:
    """Emit migration SQL without a live DBAPI connection."""
    url = database_url()
    configure_context(
        url=url,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run migrations synchronously on an async engine's connection."""
    configure_context(connection=connection)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Create an async engine and associate a connection with the context."""
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = database_url()
    connectable = async_engine_from_config(
        section,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run migrations in online mode."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
