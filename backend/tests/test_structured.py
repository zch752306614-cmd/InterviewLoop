"""Tests for the structured LLM output layer."""

import asyncio

import pytest
from pydantic import BaseModel

from app.core.llm import structured
from app.core.llm.client import LLMResult, LLMUnavailableError
from app.core.llm.provider import ProviderTier
from app.core.llm.structured import LLMOutputError, complete_structured, parse_json_object


class Sample(BaseModel):
    """Minimal schema used to validate extracted objects."""

    name: str = ""
    count: int = 0


def fake_result(content: str) -> LLMResult:
    """Build a deterministic LLMResult without touching the network."""
    return LLMResult(
        provider="fake",
        model="fake-model",
        tier=ProviderTier.FREE,
        content=content,
        latency_ms=12.0,
        prompt_tokens=10,
        completion_tokens=5,
    )


def test_parse_json_object_tolerates_fences_and_prose() -> None:
    assert parse_json_object('```json\n{"name":"a","count":2}\n```') == {
        "name": "a",
        "count": 2,
    }
    assert parse_json_object('结果如下：{"name":"b"} 以上') == {"name": "b"}


@pytest.mark.parametrize("text", ["没有 JSON", "```json\n{bad}\n```", "[1,2,3]"])
def test_parse_json_object_rejects_unusable_output(text: str) -> None:
    with pytest.raises(LLMOutputError):
        parse_json_object(text)


def test_complete_structured_retries_with_feedback(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[dict[str, str]]] = []

    async def fake_complete(messages: list[dict[str, str]], **_: object) -> LLMResult:
        calls.append(messages)
        content = '```json\n{"name":"ok","count":3}\n```' if len(calls) > 1 else "空响应"
        return fake_result(content)

    monkeypatch.setattr(structured, "complete", fake_complete)
    value, result = asyncio.run(complete_structured([{"role": "user", "content": "go"}], Sample))
    assert value.name == "ok" and value.count == 3 and result.provider == "fake"
    assert len(calls) == 2 and calls[1][-1]["content"].startswith("上次输出不符合要求")


def test_complete_structured_recovers_on_third_attempt(monkeypatch: pytest.MonkeyPatch) -> None:
    """跨行业长简历下免费档偶发坏 JSON，第三次自纠成功即可恢复。"""
    calls: list[list[dict[str, str]]] = []

    async def fake_complete(messages: list[dict[str, str]], **_: object) -> LLMResult:
        calls.append(messages)
        content = '{"name":"ok","count":3}' if len(calls) == 3 else '{"name": broken json'
        return fake_result(content)

    monkeypatch.setattr(structured, "complete", fake_complete)
    value, _ = asyncio.run(complete_structured([{"role": "user", "content": "go"}], Sample))
    assert (value.name, value.count) == ("ok", 3)
    assert len(calls) == 3
    assert calls[-1][1]["content"].startswith("上次输出不符合要求")
    # 坏输出不得回灌进对话，否则模型会照抄自己的语法错误
    assert all(msg["content"] != '{"name": broken json' for msg in calls[-1])


def test_complete_structured_gives_up_after_attempts(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_complete(_: list[dict[str, str]], **__: object) -> LLMResult:
        return fake_result("still no json")

    monkeypatch.setattr(structured, "complete", fake_complete)
    with pytest.raises(LLMOutputError, match="连续 3 次"):
        asyncio.run(complete_structured([{"role": "user", "content": "go"}], Sample))


def test_complete_structured_wraps_provider_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_complete(_: list[dict[str, str]], **__: object) -> LLMResult:
        raise LLMUnavailableError("所有 LLM 供应商均不可用")

    monkeypatch.setattr(structured, "complete", fake_complete)
    with pytest.raises(LLMOutputError, match="所有 LLM 供应商均不可用"):
        asyncio.run(complete_structured([{"role": "user", "content": "go"}], Sample))
