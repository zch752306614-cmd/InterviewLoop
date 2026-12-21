"""M7b RAG tests: query assembly, retrieval, soft-reference rendering and degradation."""

from __future__ import annotations

import asyncio

from app.core.config import settings
from app.rag import retriever as retriever_module
from app.rag.question_index import ScoredQuestion, search
from app.rag.retriever import QuestionRetriever, ReferenceResult, build_query_text


def test_build_query_text_includes_resume_signals() -> None:
    """The retrieval query must carry position, domain and resume skills."""
    query = build_query_text(
        "财务分析师",
        "财务分析、DCF 估值",
        {
            "skills": ["财务建模", "估值"],
            "projects": ["并购估值项目"],
            "summary": "六年财务分析经验",
            "risks": ["不应进入查询"],
        },
    )
    assert "财务分析师" in query
    assert "DCF 估值" in query
    assert "财务建模" in query and "并购估值项目" in query
    assert "六年财务分析经验" in query
    assert "不应进入查询" not in query


def test_reference_prompt_block_renders_and_degrades() -> None:
    """Reference lines render compactly; empty references give an explicit block."""
    hit = ScoredQuestion(
        question_id=1,
        question_text="如何做估值？",
        category="金融财会",
        difficulty="hard",
        score=0.62,
    )
    assert "[金融财会/hard] 如何做估值？" in ReferenceResult((hit,), False).prompt_block
    assert "无可用参考题" in ReferenceResult((), True).prompt_block


def test_retriever_degrades_to_empty_on_embedding_failure(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Any embedding failure must degrade to an empty reference, never raise."""

    async def boom(_texts: list[str]) -> tuple[list[list[float]], str]:
        raise RuntimeError("embedding quota exceeded")

    monkeypatch.setattr(retriever_module, "embed", boom)
    result = asyncio.run(
        QuestionRetriever(object()).retrieve("岗位", "能力域", {"skills": ["技能"]})  # type: ignore[arg-type]
    )
    assert result.degraded is True
    assert result.questions == ()
    assert result.prompt_block == "（无可用参考题）"


def test_retriever_filters_category_then_backfills(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Same-industry hits come first; short results are backfilled from the whole bank."""
    seen_categories: list[str | None] = []
    seen_min_scores: list[float] = []

    async def fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
        return [[0.1] * 1024 for _ in texts], "stub"

    def fake_search(config, query_vector, *, top_k, min_score, category=None, index=None):  # type: ignore[no-untyped-def]
        seen_categories.append(category)
        seen_min_scores.append(min_score)
        if category == "医疗健康":
            return [
                ScoredQuestion(1, "医疗题", "医疗健康", "medium", 0.5),
            ]
        return [
            ScoredQuestion(2, "全库题A", "金融财会", "medium", 0.48),
            ScoredQuestion(3, "全库题B", "技术研发", "medium", 0.46),
            ScoredQuestion(1, "医疗题", "医疗健康", "medium", 0.5),
        ]

    monkeypatch.setattr(retriever_module, "embed", fake_embed)
    monkeypatch.setattr(retriever_module, "search", fake_search)
    result = asyncio.run(
        QuestionRetriever(object()).retrieve(  # type: ignore[arg-type]
            "医疗器械注册专员", "GMP、注册", {"skills": ["质量体系"]}, category="医疗健康", top_k=3
        )
    )
    assert seen_categories == ["医疗健康", None]
    assert seen_min_scores == [settings.rag_category_min_score, settings.rag_min_score]
    assert [q.question_id for q in result.questions] == [1, 2, 3]
    assert result.degraded is False


def test_search_applies_cosine_script_and_min_score(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Verify script_score wiring and score normalization with a fake ES client."""
    captured: dict[str, object] = {}

    class FakeES:
        def search(self, **kwargs: object) -> dict[str, object]:
            captured.update(kwargs)
            return {
                "hits": {
                    "hits": [
                        {
                            "_score": 1.55,
                            "_source": {
                                "question_id": 7,
                                "question_text": "样本题",
                                "category": "金融财会",
                                "difficulty": "medium",
                            },
                        }
                    ]
                }
            }

    hits = search(
        FakeES(),  # type: ignore[arg-type]
        [0.1] * 1024,
        top_k=3,
        min_score=settings.rag_min_score,
        category="金融财会",
    )
    assert len(hits) == 1 and hits[0].score == 0.55 and hits[0].question_id == 7
    assert captured["size"] == 3
    assert abs(float(captured["min_score"]) - (1.0 + settings.rag_min_score)) < 1e-9
    query = captured["query"]
    assert isinstance(query, dict)
    script = query["script_score"]["script"]  # type: ignore[index]
    assert "cosineSimilarity" in script["source"]
    assert "金融财会" in str(query["script_score"]["query"])  # type: ignore[index]


def test_retriever_expands_candidates_applies_rerank_and_truncates(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Rerank sees an enlarged candidate pool but only top_k results are returned."""
    captured: dict[str, object] = {}

    async def fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
        return [[0.1] * 1024 for _ in texts], "stub"

    def fake_search(config, query_vector, *, top_k, min_score, category=None, index=None):  # type: ignore[no-untyped-def]
        captured["top_k"] = top_k
        return [
            ScoredQuestion(i, f"题{i}", "金融财会", "medium", 0.6 - i * 0.01) for i in range(1, 10)
        ]

    async def fake_rerank(query, questions):  # type: ignore[no-untyped-def]
        captured["query"] = query
        captured["candidate_ids"] = [q.question_id for q in questions]
        return list(reversed(questions))

    monkeypatch.setattr(settings, "rag_rerank_enabled", True)
    monkeypatch.setattr(settings, "rag_rerank_candidate_multiplier", 3)
    monkeypatch.setattr(retriever_module, "embed", fake_embed)
    monkeypatch.setattr(retriever_module, "search", fake_search)
    monkeypatch.setattr(retriever_module, "rerank_questions", fake_rerank)

    result = asyncio.run(
        QuestionRetriever(object()).retrieve(  # type: ignore[arg-type]
            "财务分析师", "估值、建模", {"skills": ["财务建模"]}, category="金融财会", top_k=2
        )
    )

    assert captured["top_k"] == 6
    assert captured["candidate_ids"] == list(range(1, 10))
    assert "财务建模" in str(captured["query"])
    assert [q.question_id for q in result.questions] == [9, 8]
    assert result.degraded is False and result.reranked is True


def test_retriever_keeps_es_order_when_rerank_fails(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """A failed rerank is a partial degradation: ES order survives, no empty result."""

    async def fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
        return [[0.1] * 1024 for _ in texts], "stub"

    def fake_search(config, query_vector, *, top_k, min_score, category=None, index=None):  # type: ignore[no-untyped-def]
        return [
            ScoredQuestion(1, "题1", "金融财会", "medium", 0.6),
            ScoredQuestion(2, "题2", "金融财会", "medium", 0.5),
        ]

    async def failed_rerank(query, questions):  # type: ignore[no-untyped-def]
        return None

    monkeypatch.setattr(settings, "rag_rerank_enabled", True)
    monkeypatch.setattr(retriever_module, "embed", fake_embed)
    monkeypatch.setattr(retriever_module, "search", fake_search)
    monkeypatch.setattr(retriever_module, "rerank_questions", failed_rerank)

    result = asyncio.run(
        QuestionRetriever(object()).retrieve(  # type: ignore[arg-type]
            "财务分析师", "估值", {"skills": ["建模"]}, top_k=2
        )
    )

    assert [q.question_id for q in result.questions] == [1, 2]
    assert result.degraded is False and result.reranked is False


def test_retriever_rerank_keeps_same_industry_ahead_of_backfill(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """Rerank runs per group so full-bank backfill never outranks industry hits."""

    async def fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
        return [[0.1] * 1024 for _ in texts], "stub"

    def fake_search(config, query_vector, *, top_k, min_score, category=None, index=None):  # type: ignore[no-untyped-def]
        if category == "医疗健康":
            return [ScoredQuestion(1, "医疗题", "医疗健康", "medium", 0.5)]
        return [
            ScoredQuestion(2, "全库题A", "金融财会", "medium", 0.9),
            ScoredQuestion(3, "全库题B", "技术研发", "medium", 0.8),
        ]

    async def fake_rerank(query, questions):  # type: ignore[no-untyped-def]
        return list(reversed(questions))

    monkeypatch.setattr(settings, "rag_rerank_enabled", True)
    monkeypatch.setattr(retriever_module, "embed", fake_embed)
    monkeypatch.setattr(retriever_module, "search", fake_search)
    monkeypatch.setattr(retriever_module, "rerank_questions", fake_rerank)

    result = asyncio.run(
        QuestionRetriever(object()).retrieve(  # type: ignore[arg-type]
            "医疗器械注册专员", "GMP、注册", {"skills": ["质量体系"]}, category="医疗健康", top_k=2
        )
    )

    assert [q.question_id for q in result.questions] == [1, 3]
    assert result.reranked is True and result.degraded is False
