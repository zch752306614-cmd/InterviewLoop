"""M7c rerank tests: request wiring, score replacement and failure degradation."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import SecretStr

from app.core.config import settings
from app.rag import reranker as reranker_module
from app.rag.question_index import ScoredQuestion
from app.rag.reranker import rerank_questions


def _questions() -> list[ScoredQuestion]:
    return [
        ScoredQuestion(1, "如何做估值？", "金融财会", "medium", 0.51),
        ScoredQuestion(2, "如何做财务建模？", "金融财会", "hard", 0.48),
        ScoredQuestion(3, "如何做并购尽调？", "金融财会", "hard", 0.45),
    ]


class FakeResponse:
    """Minimal response object exposing only what the reranker consumes."""

    def __init__(self, body: object) -> None:
        self._body = body

    def raise_for_status(self) -> None:
        return None

    def json(self) -> object:
        return self._body


def test_rerank_questions_reorders_and_replaces_score(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SiliconFlow /rerank fields are honored and scores come from the reranker."""
    captured: dict[str, object] = {}

    class FakeAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            captured["timeout"] = timeout

        async def __aenter__(self) -> FakeAsyncClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def post(self, url: str, *, headers: dict[str, str], json: object) -> FakeResponse:
            captured.update(url=url, headers=headers, json=json)
            return FakeResponse(
                {
                    "results": [
                        {"index": 2, "relevance_score": 0.91},
                        {"index": 0, "relevance_score": 0.42},
                        {"index": 1, "relevance_score": 0.73},
                    ]
                }
            )

    monkeypatch.setattr(reranker_module, "AsyncClient", FakeAsyncClient)
    monkeypatch.setattr(settings, "siliconflow_api_key", SecretStr("test-key"))

    result = asyncio.run(rerank_questions("财务分析师 估值", _questions()))

    assert result is not None
    assert [q.question_id for q in result] == [3, 2, 1]
    assert [q.score for q in result] == [0.91, 0.73, 0.42]
    assert captured["url"] == f"{settings.siliconflow_base_url.rstrip('/')}/rerank"
    assert captured["headers"] == {"Authorization": "Bearer test-key"}
    payload = captured["json"]
    assert isinstance(payload, dict)
    assert payload["model"] == settings.siliconflow_rerank_model
    assert payload["query"] == "财务分析师 估值"
    assert payload["documents"] == ["如何做估值？", "如何做财务建模？", "如何做并购尽调？"]
    assert payload["top_n"] == 3
    assert payload["return_documents"] is False


def test_rerank_questions_falls_back_to_none_on_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Any rerank failure returns None so callers keep the ES order."""

    class BrokenAsyncClient:
        def __init__(self, *, timeout: float) -> None:
            return None

        async def __aenter__(self) -> BrokenAsyncClient:
            return self

        async def __aexit__(self, *_args: object) -> None:
            return None

        async def post(self, *_args: object, **_kwargs: object) -> FakeResponse:
            raise RuntimeError("rerank timeout")

    monkeypatch.setattr(reranker_module, "AsyncClient", BrokenAsyncClient)
    monkeypatch.setattr(settings, "siliconflow_api_key", SecretStr("test-key"))
    assert asyncio.run(rerank_questions("查询", _questions())) is None


def test_rerank_questions_skips_call_without_key_or_single_candidate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No key means no remote call; one candidate needs no reranking."""
    monkeypatch.setattr(settings, "siliconflow_api_key", SecretStr(""))
    assert asyncio.run(rerank_questions("查询", _questions())) is None

    monkeypatch.setattr(settings, "siliconflow_api_key", SecretStr("test-key"))
    only = _questions()[:1]
    assert asyncio.run(rerank_questions("查询", only)) is only
