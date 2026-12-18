"""Password hashing and JWT issuing/verification.

Java 类比：bcrypt ≈ BCryptPasswordEncoder，PyJWT ≈ JJWT；JWT 无状态，
不需要 Spring Session + Redis 共享会话，横向扩容成本更低。
"""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
import jwt
from jwt import PyJWTError
from pydantic import ValidationError

from app.core.config import settings
from app.schemas.auth import TokenPayload

# bcrypt 只取前 72 字节，超长密码直接截断会制造等价密码，故在 DTO 层限制长度
BCRYPT_MAX_BYTES = 72


def hash_password(raw: str) -> str:
    """Hash a plaintext password with a per-password random salt."""
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("ascii")


def verify_password(raw: str, hashed: str) -> bool:
    """Constant-time verification; malformed hashes are treated as mismatches."""
    try:
        return bcrypt.checkpw(raw.encode("utf-8"), hashed.encode("ascii"))
    except (ValueError, TypeError):
        return False


async def hash_password_async(raw: str) -> str:
    """Offload the CPU-bound bcrypt work to a worker thread."""
    return await asyncio.to_thread(hash_password, raw)


async def verify_password_async(raw: str, hashed: str) -> bool:
    """Offload the CPU-bound bcrypt check to a worker thread."""
    return await asyncio.to_thread(verify_password, raw, hashed)


def _require_secret() -> str:
    """Return the signing key, failing fast when it is not configured."""
    secret = settings.jwt_secret_key.get_secret_value()
    if not secret:
        raise RuntimeError("JWT_SECRET_KEY 未配置，请在 .env 中设置随机密钥")
    return secret


def create_access_token(subject: int, role: str) -> tuple[str, int]:
    """Sign an access token and return it together with its lifetime in seconds."""
    expires_in = settings.access_token_expire_minutes * 60
    payload: dict[str, Any] = {
        "sub": str(subject),
        "role": role,
        "exp": datetime.now(UTC) + timedelta(seconds=expires_in),
    }
    token = jwt.encode(payload, _require_secret(), algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_access_token(token: str) -> TokenPayload | None:
    """Verify signature and expiry, returning None for any invalid token."""
    try:
        raw = jwt.decode(token, _require_secret(), algorithms=[settings.jwt_algorithm])
        return TokenPayload.model_validate(raw)
    except (PyJWTError, ValidationError):
        return None
