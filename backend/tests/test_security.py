"""Unit tests for password hashing and JWT helpers."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("Str0ngPassw0rd")
    assert hashed != "Str0ngPassw0rd"
    assert verify_password("Str0ngPassw0rd", hashed)
    assert not verify_password("wrong", hashed)


def test_password_hash_is_salted() -> None:
    assert hash_password("same-password") != hash_password("same-password")


def test_malformed_hash_is_treated_as_mismatch() -> None:
    assert not verify_password("whatever", "not-a-bcrypt-hash")


def test_token_roundtrip() -> None:
    token, expires_in = create_access_token(42, "candidate")
    assert expires_in == settings.access_token_expire_minutes * 60
    payload = decode_access_token(token)
    assert payload is not None
    assert payload.sub == 42
    assert payload.role == "candidate"


def test_tampered_token_is_rejected() -> None:
    token, _ = create_access_token(42, "candidate")
    assert decode_access_token(token + "x") is None


def test_expired_token_is_rejected() -> None:
    expired = jwt.encode(
        {"sub": "42", "role": "candidate", "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    assert decode_access_token(expired) is None


def test_login_requires_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr(""))
    with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
        create_access_token(1, "candidate")
