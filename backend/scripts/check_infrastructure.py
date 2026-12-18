"""One-shot connectivity check for third-stage infrastructure.

手动运行: uv run python -m scripts.check_infrastructure
不进入 CI（依赖内网资源与 .env 凭据），仅用于本地阶段验收。
"""

import asyncio

from app.core.database import ping_database
from app.core.es_client import ping_elasticsearch
from app.core.llm import complete, embed
from app.core.llm.provider import build_provider_chain
from app.core.logging import setup_logging
from app.core.redis_client import ping_redis

_PROBE_MESSAGE = [{"role": "user", "content": "用一句话说明什么是 FastAPI"}]


async def check_infrastructure() -> None:
    """Probe every configured resource and print a compact report."""
    print("=== Provider 链 ===")
    for provider in build_provider_chain():
        print(f"  {provider.name:22s} tier={provider.tier.value:5s} model={provider.model}")

    print("=== 基础设施 ===")
    print("  MySQL:", await ping_database())
    print("  Redis PING:", await ping_redis())
    print("  Elasticsearch:", ping_elasticsearch())

    print("=== LLM ===")
    free = await complete(_PROBE_MESSAGE, max_tokens=24)
    print(
        f"  免费链: {free.provider} {free.latency_ms:.0f}ms "
        f"tokens={free.prompt_tokens}/{free.completion_tokens}"
    )
    paid = await complete(_PROBE_MESSAGE, max_tokens=24, prefer_paid=True)
    print(
        f"  付费优先: {paid.provider} {paid.latency_ms:.0f}ms "
        f"tokens={paid.prompt_tokens}/{paid.completion_tokens}"
    )

    print("=== Embedding ===")
    vectors, model = await embed(["FastAPI 是异步 Web 框架", "MySQL 8.4 支持窗口函数"])
    print(f"  {model}: 向量数={len(vectors)} 维度={len(vectors[0])}")


def main() -> None:
    """Entry point for the manual check."""
    setup_logging()
    asyncio.run(check_infrastructure())


if __name__ == "__main__":
    main()
