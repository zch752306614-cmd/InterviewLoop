"""Semantic question retrieval with graceful degradation (M7b soft reference).

查询串由「岗位名 + 能力域 + 简历技能/项目」拼成，embed 后在 ES 里余弦检索。
任何基础设施失败（ES 不可达、embedding 限流、索引缺失）都降级为空结果，
绝不阻断面试流程——参考题是「有则更好」的软注入，不是必答项。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from elasticsearch import Elasticsearch

from app.core.config import settings
from app.core.llm.client import embed
from app.rag.question_index import ScoredQuestion, search

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ReferenceResult:
    """Retrieved references plus whether retrieval actually succeeded."""

    questions: tuple[ScoredQuestion, ...]
    degraded: bool

    @property
    def prompt_block(self) -> str:
        """Render the soft-reference block injected into prompts."""
        if not self.questions:
            return "（无可用参考题）"
        return "\n".join(q.as_prompt_line() for q in self.questions)


def build_query_text(
    position_name: str, capability_domain: str, profile_json: dict[str, object]
) -> str:
    """Assemble one retrieval query from the position and structured resume."""
    parts: list[str] = [position_name, capability_domain]
    for key in ("skills", "projects", "highlights"):
        value = profile_json.get(key)
        if isinstance(value, list):
            parts.extend(str(item) for item in value[:8])
        elif isinstance(value, str) and value.strip():
            parts.append(value.strip())
    summary = profile_json.get("summary")
    if isinstance(summary, str) and summary.strip():
        parts.append(summary.strip()[:120])
    return " ".join(part for part in parts if part)


class QuestionRetriever:
    """Retrieve semantically similar bank questions; never raises to callers."""

    def __init__(self, client: Elasticsearch) -> None:
        """Bind to an ES client supplied by the caller (testable seam)."""
        self._client = client

    async def retrieve(
        self,
        position_name: str,
        capability_domain: str,
        profile_json: dict[str, object],
        *,
        category: str | None = None,
        top_k: int | None = None,
    ) -> ReferenceResult:
        """Return bounded reference questions, degrading to empty on any failure."""
        query_text = build_query_text(position_name, capability_domain, profile_json)
        if not query_text.strip():
            return ReferenceResult((), degraded=False)
        try:
            vectors, _ = await embed([query_text])
            limit = top_k or settings.rag_top_k
            hits = search(
                self._client,
                vectors[0],
                top_k=limit,
                min_score=settings.rag_min_score,
                category=category,
            )
            # 同行业命中不足时，回退全库补齐，避免题库缺某行业导致参考为空
            if category and len(hits) < limit:
                seen = {q.question_id for q in hits}
                for fallback in search(
                    self._client,
                    vectors[0],
                    top_k=limit,
                    min_score=settings.rag_min_score,
                ):
                    if fallback.question_id not in seen:
                        hits.append(fallback)
                        seen.add(fallback.question_id)
                    if len(hits) >= limit:
                        break
            return ReferenceResult(tuple(hits), degraded=False)
        except Exception as exc:
            # 软参考：任何基础设施失败都降级，不阻断面试
            logger.warning("RAG 检索降级为空参考: %s: %s", type(exc).__name__, exc)
            return ReferenceResult((), degraded=True)
