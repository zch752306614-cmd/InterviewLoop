"""One-shot built-in prompt template initialization.

手动运行: uv run python -m scripts.seed_prompt_templates
幂等：按 code upsert，不覆盖管理员改过的版本；不进 CI（依赖内网数据库）。
"""

import asyncio

from app.core.database import get_session_factory
from app.core.logging import setup_logging
from app.services.prompt_service import ensure_prompt_templates


async def seed_prompt_templates() -> None:
    """Reconcile the template table and print a compact report."""
    async with get_session_factory()() as session:
        total, changes = await ensure_prompt_templates(session)
    print(f"Prompt 模板就绪: {total} 条, 变更 {len(changes)} 项")
    if changes:
        print("  " + " ".join(changes))


def main() -> None:
    """Entry point for the manual initialization."""
    setup_logging()
    asyncio.run(seed_prompt_templates())


if __name__ == "__main__":
    main()
