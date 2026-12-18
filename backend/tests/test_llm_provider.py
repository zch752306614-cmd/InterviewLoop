"""LLM provider 链的纯逻辑测试，不联网、不依赖 .env。"""

from app.core.config import settings
from app.core.llm.provider import ProviderTier, build_provider_chain

_TIER_RANK = {
    ProviderTier.FREE: 0,
    ProviderTier.LOCAL: 1,
    ProviderTier.PAID: 2,
}


def test_chain_is_ordered_by_cost_tier() -> None:
    """免费档必须排在 local 与 paid 之前。"""
    chain = build_provider_chain()
    ranks = [_TIER_RANK[provider.tier] for provider in chain]
    assert ranks == sorted(ranks)


def test_chain_has_no_unconfigured_keys() -> None:
    """未配置 Key 的供应商不应出现在链中。"""
    chain = build_provider_chain()
    assert all(provider.api_key for provider in chain)
    assert all(provider.model for provider in chain)
    assert all(provider.timeout > 0 for provider in chain)


def test_zhipu_thinking_policy_matches_settings() -> None:
    """智谱思考型的关闭策略与配置一致。"""
    chain = build_provider_chain()
    flash = next((p for p in chain if p.name == "zhipu-flash"), None)
    if flash is not None:
        assert flash.disable_thinking is settings.zhipu_disable_thinking
