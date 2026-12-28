"""Incremental structured output on top of the tiered streaming LLM client.

流式场景需要尽早拿到「下一句提问」，但业务侧仍要求完整、类型安全的 TurnDraft。
这里让模型把 question 作为 JSON 首个字段输出，逐 chunk 增量解码该字段并推给
调用方；收齐后复用 parse_json_object + Pydantic 校验产出最终 DTO。

一旦已推出 question 文本，本层不再重试（避免前端出现两遍提问），直接抛错交给
上层回退非流式链路；尚未推出任何文本时允许独立采样重试。
"""

import json
import logging
import re
from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, ValidationError

from app.core.errors import ExternalServiceError
from app.core.llm.client import LLMResult, LLMUnavailableError, Message, stream
from app.core.llm.structured import LLMOutputError, parse_json_object

logger = logging.getLogger(__name__)

_PREFIX_LIMIT = 512
_UNICODE_ESCAPE_LIMIT = 6  # \\uXXXX

_STREAM_RETRY_HINT = (
    "上次输出不符合要求：{reason}。请重新完整输出一个合法 JSON 对象，"
    '且把 "{field}" 作为对象的第一个字段，字符串值放在其后；'
    "补齐逗号与引号、字符串内的引号要转义、不要截断，"
    "不要 markdown 围栏、不要解释文字。"
)


class _FieldStreamExtractor:
    """Incrementally decode one string field near the start of a JSON object."""

    def __init__(self, field: str, *, prefix_limit: int = _PREFIX_LIMIT) -> None:
        """Bind to one JSON field name and a prefix search budget."""
        self._pattern = re.compile(r'\{\s*"' + re.escape(field) + r'"\s*:\s*"')
        self._prefix_limit = prefix_limit
        self._prefix = ""
        self._state: Literal["prefix", "in_string", "done"] = "prefix"
        self._escape = ""

    def feed(self, chunk: str) -> str:
        """Return newly decoded text of the target field; empty when unavailable."""
        if self._state == "done" or not chunk:
            return ""
        if self._state == "prefix":
            self._prefix += chunk
            match = self._pattern.search(self._prefix)
            if match is None:
                if len(self._prefix) > self._prefix_limit:
                    self._state = "done"  # 字段没排在前面，放弃预览，仍由完整 JSON 校验
                return ""
            tail = self._prefix[match.end() :]
            self._prefix = ""
            self._state = "in_string"
            return self._decode(tail)

        return self._decode(chunk)

    def _decode(self, raw: str) -> str:
        """Decode string content, buffering incomplete escape sequences."""
        parts: list[str] = []
        for char in raw:
            if self._escape:
                candidate = self._escape + char
                if candidate.startswith("\\u") and len(candidate) <= _UNICODE_ESCAPE_LIMIT:
                    try:
                        parts.append(json.loads(f'"{candidate}"'))
                    except json.JSONDecodeError:
                        self._escape = candidate  # 等凑齐 4 位十六进制
                    else:
                        self._escape = ""
                    continue
                try:
                    decoded = json.loads(f'"{candidate}"')
                except json.JSONDecodeError:
                    self._escape = ""  # 非法转义交给最终 JSON 校验报错
                    continue
                parts.append(decoded)
                self._escape = ""
                continue
            if char == '"':
                self._state = "done"
                return "".join(parts)
            if char == "\\":
                self._escape = "\\"
                continue
            parts.append(char)
        return "".join(parts)


async def stream_structured[T: BaseModel](
    messages: list[Message],
    schema: type[T],
    *,
    on_field_delta: Callable[[str], Awaitable[None]] | None = None,
    first_field: str = "question",
    max_tokens: int = 1200,
    timeout_override: float = 25.0,
    attempts: int = 3,
) -> tuple[T, LLMResult]:
    """Stream one JSON field while validating the full response against a schema."""
    conversation = list(messages)
    last_reason = ""
    for attempt in range(1, attempts + 1):
        extractor = _FieldStreamExtractor(first_field)
        delivered = False

        async def on_delta(text: str, extractor: _FieldStreamExtractor = extractor) -> None:
            nonlocal delivered
            piece = extractor.feed(text)
            if piece:
                delivered = True
                if on_field_delta is not None:
                    await on_field_delta(piece)

        try:
            result = await stream(
                conversation,
                on_delta=on_delta,
                max_tokens=max_tokens,
                timeout_override=timeout_override,
            )
        except LLMUnavailableError as exc:
            logger.warning("LLM streaming structured call failed: %s", exc)
            raise LLMOutputError(str(exc)) from exc

        try:
            payload = parse_json_object(result.content)
            return schema.model_validate(payload), result
        except (LLMOutputError, ValidationError) as exc:
            last_reason = str(exc)[:300]
            logger.warning(
                "LLM streaming structured output attempt %d/%d failed for %s: %s",
                attempt,
                attempts,
                schema.__name__,
                last_reason,
            )
            if delivered:
                raise LLMOutputError(
                    f"LLM 流式输出已推出 {first_field} 但校验失败：{last_reason}"
                ) from exc
            hint = _STREAM_RETRY_HINT.format(reason=last_reason, field=first_field)
            conversation = [*messages, {"role": "user", "content": hint}]
    raise LLMOutputError(
        f"LLM 流式结构化输出连续 {attempts} 次不符合 {schema.__name__}：{last_reason}"
    )


async def stream_structured_business[T: BaseModel](
    messages: list[Message],
    schema: type[T],
    *,
    on_field_delta: Callable[[str], Awaitable[None]] | None = None,
    first_field: str = "question",
    max_tokens: int = 1200,
) -> tuple[T, LLMResult]:
    """Call the streaming structured layer and normalize failures to HTTP 502."""
    try:
        return await stream_structured(
            messages,
            schema,
            on_field_delta=on_field_delta,
            first_field=first_field,
            max_tokens=max_tokens,
        )
    except (LLMOutputError, LLMUnavailableError) as exc:
        raise ExternalServiceError(f"LLM 流式结构化输出失败：{exc}") from exc
