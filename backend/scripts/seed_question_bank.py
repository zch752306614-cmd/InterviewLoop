"""One-shot multi-industry demo question bank initialization.

手动运行: uv run python -m scripts.seed_question_bank
幂等：按岗位 code 与题目文本去重，不覆盖已有编辑；不进 CI（依赖内网数据库）。
仅用于测试阶段验证跨行业出题与后续 RAG 参考池；演示岗位统一 demo- 前缀。
"""

import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.core.database import get_session_factory
from app.core.logging import setup_logging
from app.models.user import User
from app.services.question_bank_seeder import ensure_question_bank


async def seed_question_bank() -> None:
    """Import the demo bank as the configured admin and print a compact report."""
    async with get_session_factory()() as session:
        admin = (
            await session.execute(select(User).where(User.username == settings.seed_admin_username))
        ).scalar_one_or_none()
        if admin is None:
            raise SystemExit("管理员不存在，请先运行 uv run python -m scripts.seed_admin")
        positions, questions, changes = await ensure_question_bank(session, admin.id)

    print(f"演示题库就绪: {positions} 个行业岗位, {questions} 道题, 变更 {len(changes)} 项")
    if changes:
        print("  " + " ".join(changes))


def main() -> None:
    """Entry point for the manual initialization."""
    setup_logging()
    asyncio.run(seed_question_bank())


if __name__ == "__main__":
    main()
