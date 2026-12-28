"""Tests for incremental streaming structured output."""

import asyncio
import json

import pytest

from app.core.errors import ExternalServiceError
from app.core.llm import streaming_structured
from app.core.llm.client import LLMResult, LLMUnavailableError
from app.core.llm.provider import ProviderTier
from app.core.llm.streaming_structured import (
    _FieldStreamExtractor,
    stream_structured,
    stream_structured_business,
)
from app.core.llm.structured import LLMOutputError
from app.schemas.agent import TurnDraft

_MESSAGES = [{"role": "user", "content": "go"}]
_CONTENT = (
    '{"question":"请描述一次你处理客户投诉的经历","question_type":"main",'
    '"reason":"考察沟通能力","plan_item_status":"pending","answer_assessment":""}'
)
_EXPECTED_QUESTION = "请描述一次你处理客户投诉的经历"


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


def install_fake_stream(
    monkeypatch: pytest.MonkeyPatch,
    chunks_by_attempt: list[list[str]],
    contents: list[str],
) -> list[list[dict[str, str]]]:
    """Patch stream() to emit deterministic chunks per attempt and record calls."""
    calls: list[list[dict[str, str]]] = []

    async def fake_stream(messages: list[dict[str, str]], **_: object) -> LLMResult:
        idx = len(calls)
        calls.append(messages)
        on_delta = _.get("on_delta")
        if on_delta is not None:
            for chunk in chunks_by_attempt[idx]:
                await on_delta(chunk)
        return fake_result(contents[idx])

    monkeypatch.setattr(streaming_structured, "stream", fake_stream)
    return calls


def split_every(content: str, size: int) -> list[str]:
    return [content[pos : pos + size] for pos in range(0, len(content), size)]


def test_stream_structured_emits_question_incrementally(monkeypatch: pytest.MonkeyPatch) -> None:
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    install_fake_stream(monkeypatch, [split_every(_CONTENT, 3)], [_CONTENT])
    draft, result = asyncio.run(stream_structured(_MESSAGES, TurnDraft, on_field_delta=on_delta))
    assert draft.question == _EXPECTED_QUESTION
    assert draft.question_type == "main" and result.provider == "fake"
    assert "".join(deltas) == _EXPECTED_QUESTION
    assert len(deltas) > 3


def test_stream_structured_handles_escapes_across_chunks(monkeypatch: pytest.MonkeyPatch) -> None:
    content = (
        '{"question":"请说明 \\"双引号\\" 与\\n换行及\\u4e2d\\u6587",'
        '"question_type":"followup","reason":"追问细节"}'
    )
    expected = json.loads(content)["question"]
    chunks = [
        '{"ques',
        'tion":"请说明 \\',
        '"双引号\\',
        '" 与\\',
        "n换行及\\u4",
        'e2d\\u6587","question_type":"followup","reason":"追问细节"}',
    ]
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    install_fake_stream(monkeypatch, [chunks], [content])
    draft, _ = asyncio.run(stream_structured(_MESSAGES, TurnDraft, on_field_delta=on_delta))
    assert draft.question == expected
    assert "".join(deltas) == expected


def test_stream_structured_tolerates_fenced_json(monkeypatch: pytest.MonkeyPatch) -> None:
    content = f"```json\n{_CONTENT}\n```"
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    install_fake_stream(monkeypatch, [split_every(content, 5)], [content])
    draft, _ = asyncio.run(stream_structured(_MESSAGES, TurnDraft, on_field_delta=on_delta))
    assert draft.question == _EXPECTED_QUESTION
    assert "".join(deltas) == _EXPECTED_QUESTION


def test_stream_structured_skips_preview_when_field_not_first(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = '{"reason":"先给理由","question":"后给问题","question_type":"main"}'
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    install_fake_stream(monkeypatch, [split_every(content, 4)], [content])
    draft, _ = asyncio.run(stream_structured(_MESSAGES, TurnDraft, on_field_delta=on_delta))
    assert draft.question == "后给问题"
    assert deltas == []


def test_stream_structured_does_not_retry_after_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = '{"question":"已经推出的问题","question_type":"main" broken'
    calls = install_fake_stream(monkeypatch, [split_every(bad, 5)], [bad, _CONTENT])
    with pytest.raises(LLMOutputError, match="已推出 question"):
        asyncio.run(stream_structured(_MESSAGES, TurnDraft))
    assert len(calls) == 1


def test_stream_structured_retries_before_any_preview(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = "模型直接输出了一段解释文字，没有任何 JSON"
    calls = install_fake_stream(
        monkeypatch, [split_every(bad, 6), split_every(_CONTENT, 6)], [bad, _CONTENT]
    )
    deltas: list[str] = []

    async def on_delta(text: str) -> None:
        deltas.append(text)

    draft, _ = asyncio.run(stream_structured(_MESSAGES, TurnDraft, on_field_delta=on_delta))
    assert draft.question == _EXPECTED_QUESTION
    assert "".join(deltas) == _EXPECTED_QUESTION
    assert len(calls) == 2
    assert calls[1][-1]["content"].startswith("上次输出不符合要求")


def test_stream_structured_wraps_provider_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_stream(_: list[dict[str, str]], **__: object) -> LLMResult:
        raise LLMUnavailableError("所有 LLM 供应商均不可用")

    monkeypatch.setattr(streaming_structured, "stream", fake_stream)
    with pytest.raises(LLMOutputError, match="所有 LLM 供应商均不可用"):
        asyncio.run(stream_structured(_MESSAGES, TurnDraft))


def test_stream_structured_business_normalizes_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_stream(_: list[dict[str, str]], **__: object) -> LLMResult:
        raise LLMUnavailableError("所有 LLM 供应商均不可用")

    monkeypatch.setattr(streaming_structured, "stream", fake_stream)
    with pytest.raises(ExternalServiceError, match="LLM 流式结构化输出失败"):
        asyncio.run(stream_structured_business(_MESSAGES, TurnDraft))


def test_field_extractor_gives_up_after_prefix_budget() -> None:
    extractor = _FieldStreamExtractor("question", prefix_limit=16)
    assert extractor.feed('{"reason":"这是一个很长的理由"') == ""
    assert extractor.feed(',"question":"后续问题"}') == ""


def test_field_extractor_does_not_swallow_text_after_invalid_escape() -> None:
    extractor = _FieldStreamExtractor("question")
    assert extractor.feed('{"question":"abc\\xdef"}') == "abcdef"
