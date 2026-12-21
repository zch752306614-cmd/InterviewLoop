"""M7b reference-preview service tests (offline, ES and embedding stubbed)."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError
from app.rag import retriever as retriever_module
from app.services import rag_service
from app.services.rag_service import RagPreviewService
from tests.helpers import run_with_session
from tests.m6_helpers import seed_m6_context


async def _fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
    return [[0.1] * 1024 for _ in texts], "stub-embed"


class FakeES:
    """Minimal ES stub returning one hard-coded hit."""

    def search(self, **_kwargs: object) -> dict[str, object]:
        return {
            "hits": {
                "hits": [
                    {
                        "_score": 1.72,
                        "_source": {
                            "question_id": 42,
                            "question_text": "如何设计缓存失效策略？",
                            "category": "技术研发",
                            "difficulty": "medium",
                        },
                    }
                ]
            }
        }


def test_preview_maps_hits_and_checks_ownership(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rag_service, "get_es_client", lambda: FakeES())
    monkeypatch.setattr(retriever_module, "embed", _fake_embed)

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        result = await RagPreviewService(session).preview(entity.id, 1)
        assert result.session_id == entity.id and result.degraded is False
        assert result.reranked is False
        assert len(result.questions) == 1
        q = result.questions[0]
        assert q.question_id == 42 and q.score == 0.72 and q.category == "技术研发"
        with pytest.raises(ForbiddenError):
            await RagPreviewService(session).preview(entity.id, 999)

    run_with_session(scenario)


def test_preview_degrades_on_es_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenES:
        def search(self, **_kwargs: object) -> dict[str, object]:
            raise RuntimeError("es down")

    monkeypatch.setattr(rag_service, "get_es_client", lambda: BrokenES())
    monkeypatch.setattr(retriever_module, "embed", _fake_embed)

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        result = await RagPreviewService(session).preview(entity.id, 1)
        assert result.degraded is True and result.questions == []

    run_with_session(scenario)
