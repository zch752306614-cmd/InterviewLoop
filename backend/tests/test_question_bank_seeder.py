"""Tests for the multi-industry demo question bank seeder."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_question import InterviewQuestion
from app.models.job_position import JobPosition
from app.services.question_bank_seeder import ensure_question_bank, load_question_bank
from app.services.question_hash import hash_question_text
from tests.helpers import run_with_session


def test_demo_bank_covers_multiple_industries() -> None:
    """题库测试数据必须跨行业，不能只覆盖计算机方向。"""
    entries = load_question_bank()
    categories = {entry.category for entry in entries}
    assert len(entries) == 10
    assert len(categories) == 10
    assert {"金融财会", "医疗健康", "教育培训", "生产制造与供应链"} <= categories
    assert all(entry.code.startswith("demo-") for entry in entries)
    assert all(entry.tech_stack for entry in entries)
    assert all(len(entry.questions) == 3 for entry in entries)
    assert all(q.reference_answer and q.tags for entry in entries for q in entry.questions)


def test_ensure_question_bank_is_idempotent() -> None:
    async def scenario(session: AsyncSession) -> None:
        positions, questions, changes = await ensure_question_bank(session, 1)
        assert (positions, questions) == (10, 30)
        assert len(changes) == 40
        assert await ensure_question_bank(session, 1) == (10, 30, [])

        rows = (await session.execute(select(InterviewQuestion))).scalars().all()
        jobs = (await session.execute(select(JobPosition))).scalars().all()
        assert len(rows) == 30 and len(jobs) == 10
        assert {row.category for row in rows} == {entry.category for entry in load_question_bank()}
        assert all(row.job_id is not None for row in rows)
        assert {row.code for row in jobs} == {entry.code for entry in load_question_bank()}

    run_with_session(scenario)


def test_seed_does_not_overwrite_existing_edits() -> None:
    async def scenario(session: AsyncSession) -> None:
        await ensure_question_bank(session, 1)
        first = (
            (await session.execute(select(InterviewQuestion).order_by(InterviewQuestion.id)))
            .scalars()
            .first()
        )
        assert first is not None
        first.question_text = "人工改写后的题目"
        first.question_hash = hash_question_text("人工改写后的题目")
        await session.commit()

        _, _, changes = await ensure_question_bank(session, 1)
        # 只补齐缺失的那道题，不回改人工编辑
        assert len(changes) == 1
        rows = (await session.execute(select(InterviewQuestion))).scalars().all()
        assert len(rows) == 31
        assert any(row.question_text == "人工改写后的题目" for row in rows)

    run_with_session(scenario)
