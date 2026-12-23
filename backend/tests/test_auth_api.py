"""API-level tests for authentication guards (no database required)."""

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import app
from app.models.user import User


def test_missing_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me")
    assert resp.status_code == 401
    assert resp.json()["detail"] == "缺少访问令牌"


def test_invalid_token_returns_401(client: TestClient) -> None:
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not-a-jwt"})
    assert resp.status_code == 401


def test_current_user_endpoint(client: TestClient) -> None:
    user = User(
        id=7,
        username="alice",
        email="alice@example.com",
        password_hash="x",
        full_name="",
        role="candidate",
        status="active",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 200
        assert resp.json()["username"] == "alice"
        assert "password_hash" not in resp.json()
    finally:
        app.dependency_overrides.clear()


def test_admin_guard_rejects_candidate(client: TestClient) -> None:
    user = User(
        id=7,
        username="alice",
        email="alice@example.com",
        password_hash="x",
        full_name="",
        role="candidate",
        status="active",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    app.dependency_overrides[get_current_user] = lambda: user
    try:
        resp = client.get("/api/v1/users")
        assert resp.status_code == 403
        assert resp.json()["detail"] == "需要管理员权限"
        bulk = client.post(
            "/api/v1/interview-questions/bulk",
            json={"items": [{"question_text": "新题"}]},
        )
        assert bulk.status_code == 403
    finally:
        app.dependency_overrides.clear()
