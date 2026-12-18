"""Async Redis client factory, analogous to Spring RedisConnectionFactory.

密码按字面值传参而非拼 URL，避免 % 被当成百分号编码；.env 注释已说明该约定。
"""

from functools import lru_cache

from redis.asyncio import Redis

from app.core.config import settings


@lru_cache
def get_redis_client() -> Redis:
    """Return a cached async Redis client for the configured logical database."""
    return Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        db=settings.redis_db,
        password=settings.redis_password.get_secret_value(),
        decode_responses=True,
        # 服务端仅支持 RESP2，显式声明避免 HELLO 探测与自动回退告警
        protocol=2,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


async def ping_redis() -> bool:
    """Check Redis connectivity with PING, returning True on +PONG."""
    return bool(await get_redis_client().ping())
