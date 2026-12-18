"""Best-effort Redis cache for interview session status.

Java 类比：等价于 @Cacheable 的旁路缓存；缓存故障只告警、不阻断主流程，
数据库仍是唯一权威来源（source of truth）。
"""

import logging

from redis.exceptions import RedisError

from app.core.redis_client import get_redis_client

logger = logging.getLogger(__name__)


class SessionStateCache:
    """Short-lived status cache keyed by session id."""

    PREFIX: str = "il:session:"
    TTL_SECONDS: int = 3600

    @classmethod
    def _key(cls, session_id: int) -> str:
        """Build the namespaced Redis key."""
        return f"{cls.PREFIX}{session_id}:status"

    async def set_status(self, session_id: int, status: str) -> None:
        """Write the current status with a TTL."""
        try:
            await get_redis_client().set(self._key(session_id), status, ex=self.TTL_SECONDS)
        except RedisError as exc:
            logger.warning("会话状态缓存写入失败，session_id=%s: %s", session_id, exc)

    async def get_status(self, session_id: int) -> str | None:
        """Read the cached status, ignoring cache failures."""
        try:
            value = await get_redis_client().get(self._key(session_id))
            return str(value) if value is not None else None
        except RedisError as exc:
            logger.warning("会话状态缓存读取失败，session_id=%s: %s", session_id, exc)
            return None

    async def clear(self, session_id: int) -> None:
        """Invalidate the cached status."""
        try:
            await get_redis_client().delete(self._key(session_id))
        except RedisError as exc:
            logger.warning("会话状态缓存清理失败，session_id=%s: %s", session_id, exc)
