"""Keep the ES question-vector index in sync with MySQL (M8b).

增量同步走 QuestionIndexSync 接口注入：业务写库成功后同步向量，
ES/embedding 异常只记日志不回滚数据库，维持「软参考不阻断」语义。
全量重建与一致性自检供初始化和故障回滚使用。
"""

from __future__ import annotations

import logging
from typing import Protocol

from elasticsearch import Elasticsearch, NotFoundError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.llm.client import embed
from app.models.interview_question import InterviewQuestion
from app.rag.question_index import ensure_index, reset_index, upsert_vectors

logger = logging.getLogger(__name__)
_EMBED_BATCH_SIZE = 16


class QuestionIndexSync(Protocol):
    """Testable seam for indexing question writes."""

    async def upsert(self, questions: list[InterviewQuestion]) -> int:
        """Upsert active questions and return the number of indexed vectors."""
        ...

    async def delete(self, question_ids: list[int]) -> int:
        """Remove vectors by question ID and return the number of deletions."""
        ...


class EsQuestionIndexSync:
    """Best-effort Elasticsearch synchronizer; never raises to CRUD callers."""

    def __init__(self, client: Elasticsearch) -> None:
        """Bind to an ES client supplied by the caller."""
        self._client = client

    async def upsert(self, questions: list[InterviewQuestion]) -> int:
        """Embed active questions in batches; drop vectors for archived ones."""
        active = [q for q in questions if q.status == "active"]
        archived_ids = [q.id for q in questions if q.status != "active"]
        synced = 0
        if active:
            try:
                ensure_index(self._client)
                for start in range(0, len(active), _EMBED_BATCH_SIZE):
                    batch = active[start : start + _EMBED_BATCH_SIZE]
                    vectors, _ = await embed([q.question_text for q in batch])
                    rows = [
                        (q.id, q.question_text, q.category_l1, q.difficulty, vector)
                        for q, vector in zip(batch, vectors, strict=True)
                    ]
                    synced += upsert_vectors(self._client, rows)
            except Exception as exc:
                logger.warning("题库向量增量同步失败: %s: %s", type(exc).__name__, exc)
        if archived_ids:
            await self.delete(archived_ids)
        return synced

    async def delete(self, question_ids: list[int]) -> int:
        """Delete question vectors, tolerating absent documents."""
        if not question_ids:
            return 0
        deleted = 0
        try:
            for question_id in question_ids:
                try:
                    self._client.delete(
                        index=settings.rag_index_name, id=str(question_id), refresh=True
                    )
                    deleted += 1
                except NotFoundError:
                    continue
        except Exception as exc:
            logger.warning("题库向量删除失败: %s: %s", type(exc).__name__, exc)
        return deleted


async def rebuild_index_from_db(session: AsyncSession, client: Elasticsearch) -> int:
    """Full rebuild from active DB questions; used for initialization or rollback."""
    questions = list(
        (
            await session.scalars(
                select(InterviewQuestion).where(InterviewQuestion.status == "active")
            )
        ).all()
    )
    reset_index(client)
    return await EsQuestionIndexSync(client).upsert(questions)


async def check_index_consistency(session: AsyncSession, client: Elasticsearch) -> dict[str, int]:
    """Compare active DB question IDs against indexed ES document IDs."""
    db_ids = set(
        (
            await session.scalars(
                select(InterviewQuestion.id).where(InterviewQuestion.status == "active")
            )
        ).all()
    )
    try:
        response = client.search(index=settings.rag_index_name, size=10000, _source=False)
    except NotFoundError:
        es_ids: set[int] = set()
    else:
        es_ids = {int(hit["_id"]) for hit in response["hits"]["hits"]}
    return {
        "db_active": len(db_ids),
        "es_docs": len(es_ids),
        "missing": len(db_ids - es_ids),
        "extra": len(es_ids - db_ids),
    }
