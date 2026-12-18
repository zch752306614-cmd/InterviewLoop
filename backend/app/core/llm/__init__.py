"""LLM provider access layer (OpenAI-compatible endpoints only).

第三阶段仅接入供应商与路由；Prompt 模板、Agent 编排、RAG 属于第五阶段。
"""

from app.core.llm.client import LLMResult, LLMUnavailableError, complete, embed
from app.core.llm.provider import LLMProvider, ProviderTier, build_provider_chain

__all__ = [
    "LLMProvider",
    "LLMResult",
    "LLMUnavailableError",
    "ProviderTier",
    "build_provider_chain",
    "complete",
    "embed",
]
