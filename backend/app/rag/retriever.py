"""Semantic question retrieval with graceful degradation (M7b soft reference).

查询串由「岗位名 + 能力域 + 简历技能/项目」拼成，embed 后在 ES 里余弦检索。
M7c 在 ES 召回候选后追加 cross-encoder 重排，重排只调整顺序与分数，不新增候选；
同行业候选与全库补位候选分组重排，行业优先级不会被重排打乱。
任何基础设施失败（ES 不可达、embedding 限流、索引缺失、rerank 超时）都降级为
可用的 best-effort 结果，绝不阻断面试流程——参考题是「有则更好」的软注入。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from elasticsearch import Elasticsearch

from app.core.config import settings
from app.core.llm.client import embed
from app.rag.question_index import ScoredQuestion, search
from app.rag.reranker import rerank_questions

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ReferenceResult:
    """Retrieved references plus whether retrieval/reranking actually succeeded."""

    questions: tuple[ScoredQuestion, ...]
    degraded: bool
    reranked: bool = False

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
        """Return bounded reference questions, degrading on infrastructure failure."""
        query_text = build_query_text(position_name, capability_domain, profile_json)
        if not query_text.strip():
            return ReferenceResult((), degraded=False)
        try:
            vectors, _ = await embed([query_text])
            limit = top_k or settings.rag_top_k
            candidate_limit = (
                limit * settings.rag_rerank_candidate_multiplier
                if settings.rag_rerank_enabled
                else limit
            )
            primary_hits = search(
                self._client,
                vectors[0],
                top_k=candidate_limit,
                min_score=settings.rag_category_min_score,
                category=category,
            )
            # 同行业命中不足时回退全库补齐；补位题永远排在同行业题之后
            fallback_hits: list[ScoredQuestion] = []
            if category and len(primary_hits) < candidate_limit:
                seen = {q.question_id for q in primary_hits}
                for fallback in search(
                    self._client,
                    vectors[0],
                    top_k=candidate_limit,
                    min_score=settings.rag_min_score,
                ):
                    if fallback.question_id not in seen:
                        fallback_hits.append(fallback)
                        seen.add(fallback.question_id)
                    if len(primary_hits) + len(fallback_hits) >= candidate_limit:
                        break

            reranked = False
            ordered_groups: list[list[ScoredQuestion]] = []
            for group in (primary_hits, fallback_hits):
                if settings.rag_rerank_enabled and len(group) > 1:
                    ordered = await rerank_questions(query_text, group)
                    if ordered is not None:
                        ordered_groups.append(ordered)
                        reranked = True
                        continue
                ordered_groups.append(group)
            candidates = [q for group in ordered_groups for q in group]
            return ReferenceResult(tuple(candidates[:limit]), degraded=False, reranked=reranked)
        except Exception as exc:
            # 软参考：任何基础设施失败都降级，不阻断面试
            logger.warning("RAG 检索降级为空参考: %s: %s", type(exc).__name__, exc)
            return ReferenceResult((), degraded=True)
