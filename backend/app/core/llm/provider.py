"""LLM provider definitions and the cost/performance-tiered fallback chain.

Java 类比：每个 LLMProvider 相当于一个 JDBC DataSource（url + 账号 + 驱动参数），
build_provider_chain 相当于按优先级排列的多数据源路由表。
"""

from dataclasses import dataclass
from enum import StrEnum

from app.core.config import settings


class ProviderTier(StrEnum):
    """Cost tier of a provider, used for fallback ordering and cost tracking."""

    FREE = "free"
    LOCAL = "local"
    PAID = "paid"


@dataclass(frozen=True, slots=True)
class LLMProvider:
    """One OpenAI-compatible endpoint plus its model and call policy."""

    name: str
    base_url: str
    api_key: str
    model: str
    tier: ProviderTier
    # 整体请求超时秒数（由 asyncio.wait_for 强制），不是首 token 超时
    timeout: float
    disable_thinking: bool = False


def build_provider_chain() -> tuple[LLMProvider, ...]:
    """Build the ordered fallback chain from settings, skipping unconfigured keys."""
    sf_key = settings.siliconflow_api_key.get_secret_value()
    zp_key = settings.zhipu_api_key.get_secret_value()
    ds_key = settings.deepseek_api_key.get_secret_value()

    providers = (
        # 免费主力：实测中位 0.86s、3/3 正常返回
        LLMProvider(
            name="siliconflow-chat",
            base_url=settings.siliconflow_base_url,
            api_key=sf_key,
            model=settings.siliconflow_chat_model,
            tier=ProviderTier.FREE,
            timeout=8.0,
        ),
        # 免费备选：GLM-4.7-Flash 是思考型，需关闭 thinking 才有 content
        LLMProvider(
            name="zhipu-flash",
            base_url=settings.zhipu_base_url,
            api_key=zp_key,
            model=settings.zhipu_free_model,
            tier=ProviderTier.FREE,
            timeout=8.0,
            disable_thinking=settings.zhipu_disable_thinking,
        ),
        LLMProvider(
            name="zhipu-flash-legacy",
            base_url=settings.zhipu_base_url,
            api_key=zp_key,
            model=settings.zhipu_free_model_legacy,
            tier=ProviderTier.FREE,
            timeout=8.0,
        ),
        # 本地兜底：需先启动 ollama serve
        LLMProvider(
            name="ollama-local",
            base_url=settings.ollama_base_url,
            api_key="ollama",
            model=settings.ollama_llm_model,
            tier=ProviderTier.LOCAL,
            timeout=8.0,
        ),
        # 付费保底：实测中位 0.64s、最稳定，保证完整流程流畅
        LLMProvider(
            name="deepseek",
            base_url=settings.deepseek_base_url,
            api_key=ds_key,
            model=settings.deepseek_model,
            tier=ProviderTier.PAID,
            timeout=10.0,
        ),
    )
    return tuple(
        provider
        for provider in providers
        if provider.api_key or provider.tier is ProviderTier.LOCAL
    )
