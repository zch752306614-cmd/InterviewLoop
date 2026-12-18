"""One-shot admin account initialization.

手动运行: uv run python -m scripts.seed_admin
不进入 CI（依赖 .env 凭据与内网数据库），仅用于本地/部署首次初始化。
幂等：可重复执行，不会重复建号；凭据只从 .env 读取，绝不回显或提交。
"""

import asyncio

from pydantic import ValidationError

from app.core.database import get_session_factory
from app.core.logging import setup_logging
from app.services.admin_seeder import SeedAdminConfig, ensure_admin


async def seed_admin() -> None:
    """Reconcile the configured admin account and print a redacted report."""
    try:
        config = SeedAdminConfig.from_settings()
    except (ValidationError, ValueError) as exc:
        raise SystemExit("管理员配置无效，请检查 .env 中的 SEED_ADMIN_* 项") from exc

    async with get_session_factory()() as session:
        user, changes = await ensure_admin(session, config)

    detail = ",".join(changes) if changes else "无变更"
    print(f"管理员就绪: id={user.id} username={user.username} role={user.role} 变更={detail}")


def main() -> None:
    """Entry point for the manual initialization."""
    setup_logging()
    asyncio.run(seed_admin())


if __name__ == "__main__":
    main()
