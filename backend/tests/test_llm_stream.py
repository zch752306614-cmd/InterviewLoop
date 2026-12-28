"""M11a LLM 流式调用与降级契约测试，不联网。"""

import asyncio
from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.llm import client
from app.core.llm.client import LLMResult, LLMUnavailableError
from app.core.llm.provider import LLMProvider, ProviderTier

_MESSAGE = [{"role": "user", "content": "go"}]


def _provider(name: str, *, disable_thinking: bool = False) -> LLMProvider:
    return LLMProvider(
        name=name,
        base_url="http://test",
        api_key="key",
        model=f"model-{name}",
        tier=ProviderTier.FREE,
        timeout=1.0,
        disable_thinking=disable_thinking,
    )


def _result(provider: LLMProvider, content: str) -> LLMResult:
    return LLMResult(
        provider=provider.name,
        model=provider.model,
        tier=provider.tier,
        content=content,
        latency_ms=1.0,
        prompt_tokens=0,
        completion_tokens=0,
    )


def _collector(target: list[str]) -> Callable[[str], Awaitable[None]]:
    async def collect(text: str) -> None:
        target.append(text)

    return collect


def test_stream_forwards_deltas_and_returns_full_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """增量回调按序触发，返回与 complete() 同构的完整结果。"""
    p1 = _provider("p1")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1,))
    deltas: list[str] = []

    async def fake_once(
        provider: LLMProvider,
        _messages: list[dict[str, str]],
        _max_tokens: int,
        _timeout: float,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> LLMResult:
        await on_delta("你")
        await on_delta("好")
        return _result(provider, "你好")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    result = asyncio.run(client.stream(_MESSAGE, on_delta=_collector(deltas)))
    assert deltas == ["你", "好"]
    assert result.content == "你好" and result.provider == "p1"


def test_stream_falls_back_before_first_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    """首 token 前失败可安全降级，不能混入失败供应商的内容。"""
    p1, p2 = _provider("p1"), _provider("p2")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1, p2))
    calls: list[str] = []
    deltas: list[str] = []

    async def fake_once(
        provider: LLMProvider,
        _messages: list[dict[str, str]],
        _max_tokens: int,
        _timeout: float,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> LLMResult:
        calls.append(provider.name)
        if provider.name == "p1":
            raise RuntimeError("连接失败")
        await on_delta("ok")
        return _result(provider, "ok")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    result = asyncio.run(client.stream(_MESSAGE, on_delta=_collector(deltas)))
    assert calls == ["p1", "p2"]
    assert deltas == ["ok"] and result.provider == "p2"


def test_stream_does_not_fallback_after_delta(monkeypatch: pytest.MonkeyPatch) -> None:
    """已推送 delta 后中断必须抛错，禁止换供应商拼接两段文本。"""
    p1, p2 = _provider("p1"), _provider("p2")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1, p2))
    calls: list[str] = []
    deltas: list[str] = []

    async def fake_once(
        provider: LLMProvider,
        _messages: list[dict[str, str]],
        _max_tokens: int,
        _timeout: float,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> LLMResult:
        calls.append(provider.name)
        await on_delta("半句")
        raise RuntimeError("中途断流")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    with pytest.raises(RuntimeError, match="中途断流"):
        asyncio.run(client.stream(_MESSAGE, on_delta=_collector(deltas)))
    assert calls == ["p1"] and deltas == ["半句"]


def test_stream_does_not_swallow_callback_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """回调异常（如 SSE 客户端断开）不得触发降级。"""
    p1, p2 = _provider("p1"), _provider("p2")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1, p2))
    calls: list[str] = []

    async def fake_once(
        provider: LLMProvider,
        _messages: list[dict[str, str]],
        _max_tokens: int,
        _timeout: float,
        on_delta: Callable[[str], Awaitable[None]],
    ) -> LLMResult:
        calls.append(provider.name)
        await on_delta("x")
        return _result(provider, "x")

    async def broken_callback(_text: str) -> None:
        raise ConnectionError("客户端断开")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    with pytest.raises(ConnectionError, match="客户端断开"):
        asyncio.run(client.stream(_MESSAGE, on_delta=broken_callback))
    assert calls == ["p1"]


def test_stream_empty_content_triggers_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    """流式返回空文本按失败处理并降级。"""
    p1, p2 = _provider("p1"), _provider("p2")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1, p2))

    async def fake_once(
        provider: LLMProvider,
        _messages: list[dict[str, str]],
        _max_tokens: int,
        _timeout: float,
        _on_delta: Callable[[str], Awaitable[None]],
    ) -> LLMResult:
        if provider.name == "p1":
            raise LLMUnavailableError("p1 流式返回空 content")
        return _result(provider, "ok")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    result = asyncio.run(client.stream(_MESSAGE))
    assert result.provider == "p2" and result.content == "ok"


def test_stream_all_providers_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    """全链失败抛出包含各供应商摘要的 LLMUnavailableError。"""
    p1, p2 = _provider("p1"), _provider("p2")
    monkeypatch.setattr(client, "build_provider_chain", lambda: (p1, p2))

    async def fake_once(*_: Any) -> LLMResult:
        raise RuntimeError("boom")

    monkeypatch.setattr(client, "_stream_once", fake_once)
    with pytest.raises(LLMUnavailableError, match=r"p1: RuntimeError.*p2: RuntimeError"):
        asyncio.run(client.stream(_MESSAGE))


def test_stream_once_passes_stream_flag_and_extra_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """验证 OpenAI 兼容 SDK 的 stream 参数、思考开关与 usage 汇总。"""
    captured: dict[str, Any] = {}

    async def fake_chunks() -> Any:
        yield SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="你"))], usage=None
        )
        yield SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content="好"))],
            usage=SimpleNamespace(prompt_tokens=3, completion_tokens=2),
        )

    class FakeCompletions:
        async def create(self, **kwargs: Any) -> Any:
            captured.update(kwargs)
            return fake_chunks()

    class FakeOpenAI:
        def __init__(self, **kwargs: Any) -> None:
            captured.update(kwargs)
            self.chat = SimpleNamespace(completions=FakeCompletions())

        async def __aenter__(self) -> "FakeOpenAI":
            return self

        async def __aexit__(self, *_args: Any) -> None:
            return None

    monkeypatch.setattr(client, "AsyncOpenAI", FakeOpenAI)
    provider = _provider("p1", disable_thinking=True)
    deltas: list[str] = []
    result = asyncio.run(client._stream_once(provider, _MESSAGE, 128, 2.0, _collector(deltas)))
    assert captured["stream"] is True
    assert "stream_options" not in captured
    assert captured["extra_body"] == {"thinking": {"type": "disabled"}}
    assert deltas == ["你", "好"]
    assert result.content == "你好"
    assert (result.prompt_tokens, result.completion_tokens) == (3, 2)
