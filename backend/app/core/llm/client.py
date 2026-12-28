"""Unified OpenAI-compatible LLM client with tiered fallback.

Java 类比：类似多数据源路由 + 重试模板。降级触发条件：
429/5xx、整体请求超时（免费档 8s）、空 content、结构化输出失败；每次调用记录
provider / model / tier / latency / tokens，供后续成本与性能评估。
整体超时由 asyncio.wait_for 强制，而非 SDK 的 httpx 单次读超时。
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, cast

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletionMessageParam

from app.core.config import settings
from app.core.llm.provider import LLMProvider, ProviderTier, build_provider_chain

logger = logging.getLogger(__name__)

Message = dict[str, str]

# Ollama 的 OpenAI 兼容端点不校验 api_key，SDK 仅要求非空字符串
_OLLAMA_PLACEHOLDER = "ollama"


@dataclass(frozen=True, slots=True)
class LLMResult:
    """Result of one LLM call, including cost and observability metadata."""

    provider: str
    model: str
    tier: ProviderTier
    content: str
    latency_ms: float
    prompt_tokens: int
    completion_tokens: int


class LLMUnavailableError(RuntimeError):
    """Raised when every provider in the chain fails."""


def _provider_extra(provider: LLMProvider) -> dict[str, Any]:
    """Build provider-specific request options shared by complete and stream."""
    if provider.disable_thinking:
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


async def _complete_once(
    provider: LLMProvider,
    messages: list[Message],
    max_tokens: int,
    read_timeout: float,
) -> LLMResult:
    """Call a single provider and normalize the response into LLMResult."""
    extra = _provider_extra(provider)

    async with AsyncOpenAI(
        base_url=provider.base_url,
        api_key=provider.api_key,
        timeout=read_timeout,
        max_retries=0,
    ) as client:
        started = time.perf_counter()
        response = await client.chat.completions.create(
            model=provider.model,
            messages=cast("list[ChatCompletionMessageParam]", messages),
            max_tokens=max_tokens,
            **extra,
        )
        latency_ms = (time.perf_counter() - started) * 1000

    content = response.choices[0].message.content or ""
    if not content.strip():
        raise LLMUnavailableError(f"{provider.name} 返回空 content")
    usage = response.usage
    return LLMResult(
        provider=provider.name,
        model=provider.model,
        tier=provider.tier,
        content=content,
        latency_ms=latency_ms,
        prompt_tokens=usage.prompt_tokens if usage else 0,
        completion_tokens=usage.completion_tokens if usage else 0,
    )


async def complete(
    messages: list[Message],
    *,
    prefer_paid: bool = False,
    max_tokens: int = 512,
    timeout_override: float | None = None,
) -> LLMResult:
    """Call the first healthy provider in the tiered chain.

    prefer_paid=True 时倒序调用，让付费保底档优先，用于完整流程演示。
    timeout_override 用于结构化输出等长响应场景，同时覆盖 SDK 读超时与整体超时。
    """
    chain = build_provider_chain()
    if prefer_paid:
        chain = tuple(reversed(chain))
    failures: list[str] = []
    for provider in chain:
        timeout = timeout_override or provider.timeout
        try:
            result = await asyncio.wait_for(
                _complete_once(provider, messages, max_tokens, timeout),
                timeout=timeout,
            )
        except Exception as exc:
            logger.warning("LLM provider %s failed, falling back: %s", provider.name, exc)
            failures.append(f"{provider.name}: {type(exc).__name__}")
            continue
        logger.info(
            "LLM call provider=%s model=%s tier=%s latency_ms=%.0f tokens=%d/%d",
            result.provider,
            result.model,
            result.tier.value,
            result.latency_ms,
            result.prompt_tokens,
            result.completion_tokens,
        )
        return result
    raise LLMUnavailableError("所有 LLM 供应商均不可用: " + "; ".join(failures))


async def _stream_once(
    provider: LLMProvider,
    messages: list[Message],
    max_tokens: int,
    read_timeout: float,
    on_delta: Callable[[str], Awaitable[None]],
) -> LLMResult:
    """Stream one provider and forward every non-empty text delta."""
    started = time.perf_counter()
    parts: list[str] = []
    usage: Any = None
    extra = _provider_extra(provider)
    async with AsyncOpenAI(
        base_url=provider.base_url,
        api_key=provider.api_key,
        timeout=read_timeout,
        max_retries=0,
    ) as client:
        response = await client.chat.completions.create(
            model=provider.model,
            messages=cast("list[ChatCompletionMessageParam]", messages),
            max_tokens=max_tokens,
            stream=True,
            **extra,
        )
        async for chunk in response:
            chunk_usage = getattr(chunk, "usage", None)
            if chunk_usage is not None:
                usage = chunk_usage
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = getattr(choices[0], "delta", None)
            text = getattr(delta, "content", None) if delta is not None else None
            if text:
                parts.append(text)
                await on_delta(text)
    latency_ms = (time.perf_counter() - started) * 1000
    content = "".join(parts)
    if not content.strip():
        raise LLMUnavailableError(f"{provider.name} 流式返回空 content")
    return LLMResult(
        provider=provider.name,
        model=provider.model,
        tier=provider.tier,
        content=content,
        latency_ms=latency_ms,
        prompt_tokens=usage.prompt_tokens if usage else 0,
        completion_tokens=usage.completion_tokens if usage else 0,
    )


async def stream(
    messages: list[Message],
    *,
    on_delta: Callable[[str], Awaitable[None]] | None = None,
    prefer_paid: bool = False,
    max_tokens: int = 512,
    timeout_override: float | None = None,
) -> LLMResult:
    """Stream the first healthy provider while keeping the tiered fallback chain.

    仅在首 token 之前允许降级；一旦有 delta 推出，供应商中断或回调异常会直接
    向上抛，避免把不同模型的输出拼成一段文本。返回的 LLMResult 与 complete()
    同构，content 为完整文本，便于上层审计与落库。不传 stream_options，
    兼容 Ollama / 智谱等未实现 include_usage 的 OpenAI 兼容端点。
    """
    chain = build_provider_chain()
    if prefer_paid:
        chain = tuple(reversed(chain))
    failures: list[str] = []
    delivered = False

    async def forward(text: str) -> None:
        nonlocal delivered
        delivered = True
        if on_delta is not None:
            await on_delta(text)

    for provider in chain:
        timeout = timeout_override or provider.timeout
        try:
            result = await asyncio.wait_for(
                _stream_once(provider, messages, max_tokens, timeout, forward),
                timeout=timeout,
            )
        except Exception as exc:
            if delivered:
                raise
            logger.warning("LLM stream provider %s failed, falling back: %s", provider.name, exc)
            failures.append(f"{provider.name}: {type(exc).__name__}")
            continue
        logger.info(
            "LLM stream provider=%s model=%s tier=%s latency_ms=%.0f tokens=%d/%d",
            result.provider,
            result.model,
            result.tier.value,
            result.latency_ms,
            result.prompt_tokens,
            result.completion_tokens,
        )
        return result
    raise LLMUnavailableError("所有 LLM 供应商均不可用: " + "; ".join(failures))


def _embedding_target() -> tuple[str, str, str]:
    """Resolve the embedding endpoint from the configured provider."""
    if settings.embedding_provider == "siliconflow":
        return (
            settings.siliconflow_base_url,
            settings.siliconflow_api_key.get_secret_value(),
            settings.siliconflow_embed_model,
        )
    if settings.embedding_provider == "ollama":
        return (settings.ollama_base_url, _OLLAMA_PLACEHOLDER, settings.ollama_embed_model)
    raise ValueError(f"不支持的 EMBEDDING_PROVIDER: {settings.embedding_provider}")


async def embed(texts: list[str]) -> tuple[list[list[float]], str]:
    """Embed texts with the configured provider, returning vectors and model name."""
    base_url, api_key, model = _embedding_target()
    async with AsyncOpenAI(
        base_url=base_url, api_key=api_key, timeout=10.0, max_retries=0
    ) as client:
        response = await client.embeddings.create(model=model, input=texts)
    return [item.embedding for item in response.data], model
