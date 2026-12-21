"""Robust structured-output layer on top of the tiered LLM client.

免费模型常在 JSON 外包 ```json 围栏、补解释文字或漏字段；这里统一做
「剥围栏 → 截取 JSON 对象 → Pydantic 校验 → 带错误反馈重试」，
业务 service 只拿到类型安全的 DTO，不接触字符串解析。
"""

import json
import logging
import re

from pydantic import BaseModel, ValidationError

from app.core.errors import ExternalServiceError
from app.core.llm.client import LLMResult, LLMUnavailableError, Message, complete

logger = logging.getLogger(__name__)

_FENCE_OPEN = re.compile(r"^```[a-zA-Z]*\s*")
_FENCE_CLOSE = re.compile(r"\s*```$")

_RETRY_HINT = (
    "上次输出不符合要求：{reason}。请重新完整输出一个合法 JSON 对象："
    "补齐逗号与引号、字符串内的引号要转义、不要截断，"
    "不要 markdown 围栏、不要解释文字。"
)


class LLMOutputError(RuntimeError):
    """Raised when the model output cannot be turned into the requested schema."""


def parse_json_object(text: str) -> dict[str, object]:
    """Extract the first JSON object from a chat completion, tolerating fences."""
    snippet = text.strip()
    if snippet.startswith("```"):
        snippet = _FENCE_OPEN.sub("", snippet)
        snippet = _FENCE_CLOSE.sub("", snippet).strip()
    start, end = snippet.find("{"), snippet.rfind("}")
    if start < 0 or end <= start:
        raise LLMOutputError("LLM 输出中未找到 JSON 对象")
    try:
        parsed: object = json.loads(snippet[start : end + 1])
    except json.JSONDecodeError as exc:
        raise LLMOutputError(
            f"LLM 输出不是合法 JSON：{exc.msg}（第 {exc.lineno} 行第 {exc.colno} 列）"
        ) from exc
    if not isinstance(parsed, dict):
        raise LLMOutputError("LLM 输出顶层不是 JSON 对象")
    return parsed


async def complete_structured[T: BaseModel](
    messages: list[Message],
    schema: type[T],
    *,
    max_tokens: int = 1200,
    timeout_override: float = 25.0,
    attempts: int = 3,
) -> tuple[T, LLMResult]:
    """Call the LLM and validate the response against a Pydantic schema.

    解析失败时把坏输出与错误原因回灌对话再试；免费档在长简历/跨行业术语下
    偶发坏 JSON，给到三次机会。供应商全链失败直接抛，让上层转成 502。
    """
    conversation = list(messages)
    last_reason = ""
    for attempt in range(1, attempts + 1):
        try:
            result = await complete(
                conversation, max_tokens=max_tokens, timeout_override=timeout_override
            )
        except LLMUnavailableError as exc:
            raise LLMOutputError(str(exc)) from exc
        try:
            payload = parse_json_object(result.content)
            return schema.model_validate(payload), result
        except (LLMOutputError, ValidationError) as exc:
            last_reason = str(exc)[:300]
            logger.warning(
                "LLM structured output attempt %d/%d failed for %s: %s",
                attempt,
                attempts,
                schema.__name__,
                last_reason,
            )
            # 不把坏 JSON 作为 assistant 消息回灌：免费档容易照抄自己的坏样本，
            # 连续重试同一个语法错误。只保留原始输入 + 纠错提示，让每次独立采样。
            conversation = [
                *messages,
                {"role": "user", "content": _RETRY_HINT.format(reason=last_reason)},
            ]
    raise LLMOutputError(f"LLM 结构化输出连续 {attempts} 次不符合 {schema.__name__}：{last_reason}")


async def complete_structured_business[T: BaseModel](
    messages: list[Message],
    schema: type[T],
    *,
    max_tokens: int = 1200,
) -> tuple[T, LLMResult]:
    """Call the structured layer and normalize upstream failures to HTTP 502.

    供 service 层共用，避免每个编排服务各自复制「转 ExternalServiceError」的样板。
    """
    try:
        return await complete_structured(messages, schema, max_tokens=max_tokens)
    except (LLMOutputError, LLMUnavailableError) as exc:
        raise ExternalServiceError(f"LLM 结构化输出失败：{exc}") from exc
