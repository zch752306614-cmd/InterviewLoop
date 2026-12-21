"""Cross-encoder reranking for candidate bank questions (M7c).

硅基流动 rerank 采用 OpenAI 兼容网关下的 Cohere 风格 /rerank 端点：
先由 ES 向量召回候选，再用 cross-encoder 按「岗位 + 能力域 + 简历」原文重排。
重排失败只回退原 ES 顺序，不抛异常给面试流程。
"""

from __future__ import annotations

import logging

from httpx2 import AsyncClient

from app.core.config import settings
from app.rag.question_index import ScoredQuestion

logger = logging.getLogger(__name__)


def _rerank_endpoint() -> str:
    """Return the configured SiliconFlow rerank endpoint."""
    return f"{settings.siliconflow_base_url.rstrip('/')}/rerank"


async def rerank_questions(
    query: str, questions: list[ScoredQuestion]
) -> list[ScoredQuestion] | None:
    """Return reranked questions, or None when reranking is unavailable.

    None 表示调用方应保留原检索顺序；这里刻意吞掉异常以维持软参考不阻断面试。
    """
    if len(questions) < 2:
        return questions
    api_key = settings.siliconflow_api_key.get_secret_value()
    if not api_key:
        return None

    payload: dict[str, object] = {
        "model": settings.siliconflow_rerank_model,
        "query": query,
        "documents": [q.question_text for q in questions],
        "top_n": len(questions),
        "return_documents": False,
    }
    try:
        async with AsyncClient(timeout=settings.rag_rerank_timeout_seconds) as client:
            response = await client.post(
                _rerank_endpoint(),
                headers={"Authorization": f"Bearer {api_key}"},
                json=payload,
            )
            response.raise_for_status()
            body: object = response.json()
        if not isinstance(body, dict):
            raise ValueError("rerank 响应不是对象")
        results = body.get("results")
        if not isinstance(results, list):
            raise ValueError("rerank 响应缺少 results 数组")

        ranked: list[ScoredQuestion] = []
        seen: set[int] = set()
        for item in results:
            if not isinstance(item, dict):
                continue
            index = item.get("index")
            score = item.get("relevance_score")
            if not isinstance(index, int) or not isinstance(score, (int, float)):
                continue
            if not 0 <= index < len(questions) or index in seen:
                continue
            seen.add(index)
            original = questions[index]
            ranked.append(
                ScoredQuestion(
                    question_id=original.question_id,
                    question_text=original.question_text,
                    category=original.category,
                    difficulty=original.difficulty,
                    score=float(score),
                )
            )
        if not ranked:
            raise ValueError("rerank 响应没有有效结果")
        ranked.sort(key=lambda q: q.score, reverse=True)
        return ranked
    except Exception as exc:
        logger.warning("RAG 重排降级为原检索顺序: %s: %s", type(exc).__name__, exc)
        return None
