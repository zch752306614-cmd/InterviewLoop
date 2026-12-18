"""pytest 共享 fixtures：类比 Spring 的 @TestConfiguration 统一装配测试上下文。"""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.main import app


@pytest.fixture
def client() -> TestClient:
    """Return a TestClient bound to the application."""
    return TestClient(app)


@pytest.fixture(autouse=True)
def jwt_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide a deterministic signing key so CI needs no .env file."""
    monkeypatch.setattr(
        settings, "jwt_secret_key", SecretStr("ci-only-test-secret-key-with-at-least-32-bytes")
    )
