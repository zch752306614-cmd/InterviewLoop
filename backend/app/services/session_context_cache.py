"""Best-effort Redis snapshot of the assembled interview context.

Java 类比：@Cacheable 旁路快照，只用于可观测与中断恢复提示；
缓存故障只告警，上下文永远由数据库重新组装，不会出现「缓存与 DB 漂移」。
"""

import json
import logging

from redis.exceptions import RedisError

from app.core.redis_client import get_redis_client

logger = logging.getLogger(__name__)


class SessionContextCache:
    """Short-lived JSON snapshot keyed by session id."""

    PREFIX: str = "il:session:"
    TTL_SECONDS: int = 1800

    @classmethod
    def _key(cls, session_id: int) -> str:
        """Build the namespaced Redis key."""
        return f"{cls.PREFIX}{session_id}:context"

    async def set_snapshot(self, session_id: int, snapshot: dict[str, object]) -> None:
        """Write the latest context summary with a TTL."""
        try:
            await get_redis_client().set(
                self._key(session_id),
                json.dumps(snapshot, ensure_ascii=False),
                ex=self.TTL_SECONDS,
            )
        except RedisError as exc:
            logger.warning("面试上下文快照写入失败，session_id=%s: %s", session_id, exc)

    async def get_snapshot(self, session_id: int) -> dict[str, object] | None:
        """Read the cached context summary, ignoring cache failures."""
        try:
            value = await get_redis_client().get(self._key(session_id))
        except RedisError as exc:
            logger.warning("面试上下文快照读取失败，session_id=%s: %s", session_id, exc)
            return None
        if value is None:
            return None
        try:
            parsed: object = json.loads(str(value))
        except json.JSONDecodeError:
            return None
        return parsed if isinstance(parsed, dict) else None

    async def clear(self, session_id: int) -> None:
        """Invalidate the cached context summary."""
        try:
            await get_redis_client().delete(self._key(session_id))
        except RedisError as exc:
            logger.warning("面试上下文快照清理失败，session_id=%s: %s", session_id, exc)
