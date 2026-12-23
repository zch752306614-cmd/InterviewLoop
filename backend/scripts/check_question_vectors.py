"""Check consistency between active MySQL questions and ES vectors (M8b).

手动运行: uv run python -m scripts.check_question_vectors
输出启用题目数、ES 文档数、缺失与多余数量；不一致时用
uv run python -m scripts.seed_question_vectors 全量重建。
"""

import asyncio

from app.core.database import get_session_factory
from app.core.es_client import get_es_client
from app.core.logging import setup_logging
from app.rag.sync import check_index_consistency


async def main() -> None:
    """Print the DB/ES vector consistency report."""
    async with get_session_factory()() as session:
        stats = await check_index_consistency(session, get_es_client())
    print(
        f"题库向量一致性: 启用 {stats['db_active']} / ES {stats['es_docs']} "
        f"/ 缺失 {stats['missing']} / 多余 {stats['extra']}"
    )


if __name__ == "__main__":
    setup_logging()
    asyncio.run(main())
