"""Elasticsearch 7.17 question-vector index: create, upsert and cosine search.

ES 7.17 无 HNSW/ANN，用 dense_vector + script_score 暴力余弦检索；题库规模小
（演示阶段 30 道），性能足够。本模块只负责索引 IO，不碰题库业务数据，
也不决定检索失败如何处理——降级策略在 QuestionRetriever 层。
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from elasticsearch import Elasticsearch, NotFoundError

from app.core.config import settings

logger = logging.getLogger(__name__)

_EMBED_DIM = 1024
_SOURCE_FIELDS = ("question_id", "question_text", "category", "difficulty")


@dataclass(frozen=True, slots=True)
class ScoredQuestion:
    """One retrieved question with its cosine similarity score."""

    question_id: int
    question_text: str
    category: str
    difficulty: str
    score: float

    def as_prompt_line(self) -> str:
        """Render one compact reference line for prompt injection."""
        return f"- [{self.category}/{self.difficulty}] {self.question_text}"


def _index_body() -> dict[str, object]:
    """Return the index mapping: one dense_vector plus a few keyword fields."""
    return {
        "mappings": {
            "properties": {
                "question_id": {"type": "long"},
                "question_text": {"type": "text"},
                "category": {"type": "keyword"},
                "difficulty": {"type": "keyword"},
                "embedding": {"type": "dense_vector", "dims": _EMBED_DIM},
            }
        }
    }


def ensure_index(client: Elasticsearch, index: str | None = None) -> bool:
    """Create the index if missing; return True when it was created."""
    name = index or settings.rag_index_name
    if client.indices.exists(index=name):
        return False
    client.indices.create(index=name, body=_index_body())
    logger.info("RAG index created: %s", name)
    return True


def reset_index(client: Elasticsearch, index: str | None = None) -> None:
    """Drop and recreate the index for a full re-vectorization."""
    name = index or settings.rag_index_name
    if client.indices.exists(index=name):
        client.indices.delete(index=name)
    client.indices.create(index=name, body=_index_body())


def upsert_vectors(
    client: Elasticsearch,
    rows: list[tuple[int, str, str, str, list[float]]],
    index: str | None = None,
) -> int:
    """Bulk-index (question_id, text, category, difficulty, embedding) rows."""
    name = index or settings.rag_index_name
    if not rows:
        return 0
    actions: list[str] = []
    for question_id, text, category, difficulty, embedding in rows:
        actions.append(f'{{"index":{{"_id":"{question_id}"}}}}')
        actions.append(
            json.dumps(
                {
                    "question_id": question_id,
                    "question_text": text,
                    "category": category,
                    "difficulty": difficulty,
                    "embedding": embedding,
                },
                ensure_ascii=False,
            )
        )
    body = "\n".join(actions) + "\n"
    response = client.bulk(index=name, body=body, refresh=True)
    if response.get("errors"):
        failed = [item for item in response["items"] if item["index"].get("error")]
        raise RuntimeError(f"题库向量写入失败 {len(failed)} 条: {failed[0]}")
    return len(rows)


def count_docs(client: Elasticsearch, index: str | None = None) -> int:
    """Return the number of indexed question vectors (0 when the index is absent)."""
    name = index or settings.rag_index_name
    try:
        result = client.count(index=name)
    except NotFoundError:
        return 0
    return int(result.get("count", 0))


def search(
    client: Elasticsearch,
    query_vector: list[float],
    *,
    top_k: int,
    min_score: float,
    category: str | None = None,
    index: str | None = None,
) -> list[ScoredQuestion]:
    """Cosine search via script_score; optional category filter as a hard pre-filter."""
    name = index or settings.rag_index_name
    filter_clause: list[dict[str, object]] = []
    if category:
        filter_clause.append({"term": {"category": category}})
    query: dict[str, object] = {
        "script_score": {
            "query": {"bool": {"filter": filter_clause}} if filter_clause else {"match_all": {}},
            "script": {
                "source": "cosineSimilarity(params.query_vector, 'embedding') + 1.0",
                "params": {"query_vector": query_vector},
            },
        }
    }
    try:
        response = client.search(
            index=name,
            query=query,
            size=top_k,
            min_score=1.0 + min_score,
            _source=list(_SOURCE_FIELDS),
        )
    except NotFoundError:
        return []
    hits: list[ScoredQuestion] = []
    for hit in response["hits"]["hits"]:
        source = hit["_source"]
        hits.append(
            ScoredQuestion(
                question_id=int(source["question_id"]),
                question_text=str(source["question_text"]),
                category=str(source["category"]),
                difficulty=str(source["difficulty"]),
                score=float(hit["_score"]) - 1.0,
            )
        )
    return hits
