"""LLM-backed batch question generation for initialization (M8c).

生成即 active、无人工审核；质量由结构化 schema、行业/能力域约束与归一化去重兜底。
重复执行按题干哈希幂等跳过，不覆盖人工编辑。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm import structured as structured_module
from app.core.llm.client import Message
from app.models.interview_question import InterviewQuestion
from app.schemas.config import InterviewQuestionBulkCreate, InterviewQuestionCreate
from app.services.config_service import InterviewQuestionService
from app.services.question_hash import hash_question_text

Difficulty = Literal["easy", "medium", "hard"]
_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "job_catalog.json"


class GeneratedQuestion(BaseModel):
    """One question emitted by the LLM."""

    question_text: str = Field(min_length=15, max_length=4000)
    capability_domain: str = Field(default="", max_length=255)
    difficulty: Difficulty = Field(default="medium")
    reference_answer: str = Field(default="", max_length=8000)
    tags: list[str] = Field(default_factory=list)


class GeneratedBatch(BaseModel):
    """Structured response containing a batch of generated questions."""

    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=30)


def load_catalog_by_category() -> dict[str, list[dict[str, object]]]:
    """Group standard positions by their first-level industry category."""
    entries: list[dict[str, object]] = json.loads(_CATALOG_PATH.read_text(encoding="utf-8"))
    grouped: dict[str, list[dict[str, object]]] = {}
    for entry in entries:
        grouped.setdefault(str(entry["category_l1"]), []).append(entry)
    return grouped


def build_generation_messages(
    category: str,
    positions: list[dict[str, object]],
    existing_questions: list[str],
    count: int,
) -> list[Message]:
    """Build the industry-scoped generation prompt."""
    position_lines: list[str] = []
    for position in positions[:6]:
        stack = position.get("tech_stack")
        domains = "、".join(str(item) for item in stack) if isinstance(stack, list) else ""
        position_lines.append(
            f"- {position['name']}（{position['category_l2']}）：能力域 {domains}"
        )
    avoid_lines = [f"- {text}" for text in existing_questions[:20]]
    prompt = (
        f"你是面向全行业的资深面试命题专家。请为「{category}」行业生成恰好 {count} 道面试真题。\n"
        "要求：\n"
        "1. 基于下列标准岗位与能力域，覆盖不同岗位、不同能力域与 easy/medium/hard 三种难度；\n"
        "2. 题目必须是具体可追问的情景题/案例题/专业方法题，不要泛泛而谈的自我介绍题；\n"
        "3. 不要与已有题目重复或语义高度相似；\n"
        "4. 每题给出简短参考答案要点（150 字以内）与 2-4 个标签；\n"
        "5. 只输出一个合法 JSON 对象，格式："
        '{"questions":[{"question_text":"...","capability_domain":"...",'
        '"difficulty":"medium","reference_answer":"...","tags":["..."]}]}，'
        "不要 markdown 围栏，不要解释文字。\n\n"
        f"标准岗位：\n{chr(10).join(position_lines)}\n\n"
        f"已有题目（必须避开）：\n{chr(10).join(avoid_lines) if avoid_lines else '（无）'}"
    )
    return [
        {"role": "system", "content": "你是严谨的面试题库构建器，只输出合法 JSON。"},
        {"role": "user", "content": prompt},
    ]


async def active_question_count(session: AsyncSession, category: str) -> int:
    """Count active questions in one industry."""
    stmt = select(InterviewQuestion.id).where(
        InterviewQuestion.status == "active", InterviewQuestion.category_l1 == category
    )
    return len((await session.scalars(stmt)).all())


async def generate_category(
    session: AsyncSession,
    category: str,
    *,
    count: int,
    user_id: int,
    catalog: dict[str, list[dict[str, object]]] | None = None,
    service: InterviewQuestionService | None = None,
) -> tuple[int, int]:
    """Generate, dedupe and persist active questions; return (created, skipped)."""
    positions = (catalog or load_catalog_by_category()).get(category, [])
    if not positions or count <= 0:
        return (0, 0)
    existing = list(
        (
            await session.scalars(
                select(InterviewQuestion.question_text).where(
                    InterviewQuestion.category_l1 == category
                )
            )
        ).all()
    )
    existing_hashes = {hash_question_text(text) for text in existing}
    messages = build_generation_messages(category, positions, existing, count)
    batch, _ = await structured_module.complete_structured(
        messages, GeneratedBatch, max_tokens=6000, timeout_override=60.0
    )

    items: list[InterviewQuestionCreate] = []
    for question in batch.questions:
        qhash = hash_question_text(question.question_text)
        if qhash in existing_hashes:
            continue
        existing_hashes.add(qhash)
        items.append(
            InterviewQuestionCreate(
                question_text=question.question_text,
                category=category,
                category_l1=category,
                capability_domain=question.capability_domain,
                difficulty=question.difficulty,
                reference_answer=question.reference_answer,
                tags=question.tags,
                status="active",
                source="llm",
            )
        )
    pre_skipped = len(batch.questions) - len(items)
    if not items:
        return (0, pre_skipped)
    result = await (service or InterviewQuestionService(session)).bulk_create(
        InterviewQuestionBulkCreate(items=items, source="llm"), user_id
    )
    return (result.created, pre_skipped + result.skipped)
