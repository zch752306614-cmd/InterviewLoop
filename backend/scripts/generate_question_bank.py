"""LLM batch generation for the question bank (M8c).

手动运行: uv run python -m scripts.generate_question_bank
按标准岗位字典的 12 个行业大类补齐到目标题量，结构化校验 + 归一化去重后直接 active。
幂等：重复执行只补齐缺口；--rollback 删除全部 source=llm 题目并同步移除 ES 向量。
"""

import argparse
import asyncio

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_factory
from app.core.es_client import get_es_client
from app.core.logging import setup_logging
from app.models.interview_question import InterviewQuestion
from app.models.user import User
from app.rag.sync import EsQuestionIndexSync
from app.services.config_service import InterviewQuestionService
from app.services.question_generator import (
    active_question_count,
    generate_category,
    load_catalog_by_category,
)


async def _admin_id(session: AsyncSession) -> int:
    """Resolve the admin user required as question creator."""
    user_id = await session.scalar(select(User.id).where(User.role == "admin").limit(1))
    if user_id is None:
        raise SystemExit("未找到管理员用户，请先运行 uv run python -m scripts.seed_admin")
    return int(user_id)


async def run(
    *,
    target_per_category: int,
    categories: list[str] | None,
    dry_run: bool,
    rollback: bool,
) -> None:
    """Generate missing questions per industry or roll back generated ones."""
    catalog = load_catalog_by_category()
    selected = categories or sorted(catalog)
    unknown = [name for name in selected if name not in catalog]
    if unknown:
        raise SystemExit(f"未知行业分类: {', '.join(unknown)}")

    async with get_session_factory()() as session:
        admin_id = await _admin_id(session)
        service = InterviewQuestionService(session, EsQuestionIndexSync(get_es_client()))
        if rollback:
            rows = list(
                (
                    await session.scalars(
                        select(InterviewQuestion).where(InterviewQuestion.source == "llm")
                    )
                ).all()
            )
            for row in rows:
                await service.delete(row)
            print(f"已回滚 LLM 生成题目: {len(rows)} 道")
            return

        total_created = 0
        for category in selected:
            current = await active_question_count(session, category)
            missing = max(0, target_per_category - current)
            if missing == 0:
                print(f"{category}: 已有 {current} 道，跳过")
                continue
            if dry_run:
                print(f"{category}: 现有 {current} 道，待生成 {missing} 道")
                continue
            created, skipped = await generate_category(
                session,
                category,
                count=missing,
                user_id=admin_id,
                catalog=catalog,
                service=service,
            )
            total_created += created
            print(f"{category}: 新增 {created} 道，去重跳过 {skipped} 道")

        total = await session.scalar(
            select(func.count())
            .select_from(InterviewQuestion)
            .where(InterviewQuestion.status == "active")
        )
        print(f"完成：本轮新增 {total_created} 道，启用题库合计 {total} 道")


def main() -> None:
    """Parse CLI arguments and run the generator."""
    parser = argparse.ArgumentParser(description="LLM 批量生成多行业题库（M8c）")
    parser.add_argument("--target-per-category", type=int, default=15)
    parser.add_argument("--categories", help="逗号分隔的行业分类，默认全部 12 类")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--rollback", action="store_true", help="删除所有 source=llm 题目并同步移除 ES 向量"
    )
    args = parser.parse_args()
    setup_logging()
    asyncio.run(
        run(
            target_per_category=args.target_per_category,
            categories=(
                [name.strip() for name in args.categories.split(",") if name.strip()]
                if args.categories
                else None
            ),
            dry_run=args.dry_run,
            rollback=args.rollback,
        )
    )


if __name__ == "__main__":
    main()
