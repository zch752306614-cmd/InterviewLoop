"""Full question-bank vectorization into Elasticsearch (M7b / M8b 兜底).

手动运行: uv run python -m scripts.seed_question_vectors
流程：从 MySQL 读启用题目 → 硅基 bge-m3 embed → 全量重建 ES 索引。
增量同步已由 CRUD 自动触发；本脚本用于初始化或故障回滚，依赖内网 ES，不进 CI。
"""

import asyncio

from sqlalchemy import select

from app.core.database import get_session_factory
from app.core.es_client import get_es_client
from app.core.llm.client import embed
from app.core.logging import setup_logging
from app.models.interview_question import InterviewQuestion
from app.rag.question_index import count_docs, reset_index, upsert_vectors

_BATCH_SIZE = 16


async def seed_question_vectors() -> None:
    """Vectorize the whole question bank and rebuild the ES index."""
    client = get_es_client()
    async with get_session_factory()() as session:
        questions = list(
            (
                await session.execute(
                    select(InterviewQuestion).where(InterviewQuestion.status == "active")
                )
            )
            .scalars()
            .all()
        )
    if not questions:
        raise SystemExit("题库为空，请先运行 uv run python -m scripts.seed_question_bank")

    reset_index(client)
    indexed = 0
    model = ""
    for start in range(0, len(questions), _BATCH_SIZE):
        batch = questions[start : start + _BATCH_SIZE]
        vectors, model = await embed([q.question_text for q in batch])
        rows = [
            (q.id, q.question_text, q.category_l1, q.difficulty, vector)
            for q, vector in zip(batch, vectors, strict=True)
        ]
        indexed += upsert_vectors(client, rows)
    print(f"题库向量就绪: {indexed} 道题 / 模型 {model} / ES 索引 {count_docs(client)} docs")


def main() -> None:
    """Entry point for the manual initialization."""
    setup_logging()
    asyncio.run(seed_question_vectors())


if __name__ == "__main__":
    main()
