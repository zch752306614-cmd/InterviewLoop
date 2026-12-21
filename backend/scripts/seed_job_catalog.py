"""One-shot built-in job catalog initialization.

手动运行: uv run python -m scripts.seed_job_catalog
幂等：可重复执行，按 code upsert，不会重复插入；不进 CI（依赖内网数据库）。
"""

import asyncio

from app.core.database import get_session_factory
from app.core.logging import setup_logging
from app.services.catalog_seeder import ensure_catalog


async def seed_job_catalog() -> None:
    """Reconcile the catalog table and print a compact report."""
    async with get_session_factory()() as session:
        total, changes = await ensure_catalog(session)
    print(f"岗位字典就绪: {total} 条, 变更 {len(changes)} 项")
    if changes:
        print("  " + " ".join(changes))


def main() -> None:
    """Entry point for the manual initialization."""
    setup_logging()
    asyncio.run(seed_job_catalog())


if __name__ == "__main__":
    main()
