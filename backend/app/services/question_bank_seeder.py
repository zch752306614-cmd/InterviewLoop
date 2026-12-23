"""Idempotent multi-industry demo question bank seeding.

测试数据随代码入库（app/data/question_bank_seed.json），用 demo- 前缀岗位承载，
覆盖多个行业便于验证跨行业出题与后续 RAG 参考池检索；不进 CI，手动执行。
Java 类比：等价于 Flyway 的 repeatable migration / 测试数据集导入脚本。
"""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_question import InterviewQuestion
from app.models.job_position import JobPosition
from app.services.question_hash import hash_question_text

_BANK_PATH = Path(__file__).resolve().parents[1] / "data" / "question_bank_seed.json"
Difficulty = Literal["easy", "medium", "hard"]


class SeedQuestion(BaseModel):
    """One question from the demo bank."""

    question_text: str = Field(min_length=1, max_length=4000)
    difficulty: Difficulty = "medium"
    reference_answer: str = Field(default="", max_length=8000)
    tags: list[str] = Field(default_factory=list)


class SeedPosition(BaseModel):
    """One demo position with its industry-scoped questions."""

    code: str = Field(min_length=2, max_length=64, pattern=r"^demo-[a-z0-9-]+$")
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=2000)
    tech_stack: list[str] = Field(default_factory=list)
    category: str = Field(min_length=1, max_length=64)
    questions: list[SeedQuestion] = Field(min_length=1)


def load_question_bank() -> list[SeedPosition]:
    """Read and validate the demo bank file."""
    entries = TypeAdapter(list[SeedPosition]).validate_json(_BANK_PATH.read_text(encoding="utf-8"))
    codes = [entry.code for entry in entries]
    texts = [q.question_text for entry in entries for q in entry.questions]
    if len(codes) != len(set(codes)):
        raise ValueError("演示题库存在重复岗位 code")
    if len(texts) != len(set(texts)):
        raise ValueError("演示题库存在重复题目")
    if len({entry.category for entry in entries}) != len(entries):
        raise ValueError("演示题库存在重复行业分类")
    return entries


async def ensure_question_bank(
    session: AsyncSession, created_by: int
) -> tuple[int, int, list[str]]:
    """Upsert demo positions and questions; return counts and applied changes."""
    entries = load_question_bank()
    positions = {
        row.code: row for row in (await session.execute(select(JobPosition))).scalars().all()
    }
    questions = {
        row.question_text for row in (await session.execute(select(InterviewQuestion))).scalars()
    }
    changes: list[str] = []

    for entry in entries:
        position = positions.get(entry.code)
        if position is None:
            position = JobPosition(
                code=entry.code,
                name=entry.name,
                description=entry.description,
                tech_stack=entry.tech_stack,
                difficulty="medium",
                status="active",
                created_by=created_by,
            )
            session.add(position)
            await session.flush()
            changes.append(f"+{entry.code}")
        for question in entry.questions:
            if question.question_text in questions:
                continue
            session.add(
                InterviewQuestion(
                    job_id=position.id,
                    category=entry.category,
                    category_l1=entry.category,
                    capability_domain="、".join(entry.tech_stack),
                    question_text=question.question_text,
                    question_hash=hash_question_text(question.question_text),
                    difficulty=question.difficulty,
                    reference_answer=question.reference_answer,
                    tags=question.tags,
                    status="active",
                    source="demo",
                    created_by=created_by,
                )
            )
            questions.add(question.question_text)
            changes.append(f"+q:{entry.category}")

    if changes:
        await session.flush()
        await session.commit()
    return len(entries), sum(len(entry.questions) for entry in entries), changes
