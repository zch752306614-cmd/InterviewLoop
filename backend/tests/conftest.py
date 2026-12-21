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


@pytest.fixture(autouse=True)
def no_rag_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep unit tests offline: RAG references degrade to empty by default.

    M7b/M7c retriever tests exercise QuestionRetriever directly with a fake ES
    client, so patching these prompt-injection seams does not hide anything they
    assert. Rerank is off by default here; tests that need it opt in explicitly.
    """
    from app.services import interview_agent_service, planning_service

    async def empty(*_args: object, **_kwargs: object) -> str:
        return "（无可用参考题）"

    monkeypatch.setattr(settings, "rag_rerank_enabled", False)
    monkeypatch.setattr(planning_service, "retrieve_reference_block", empty)
    monkeypatch.setattr(interview_agent_service, "retrieve_reference_block", empty)
