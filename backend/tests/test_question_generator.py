"""M8c tests: industry-scoped LLM batch generation and dedupe."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.llm import structured as structured_module
from app.models.interview_question import InterviewQuestion
from app.services.config_service import InterviewQuestionService
from app.services.question_generator import (
    GeneratedBatch,
    GeneratedQuestion,
    active_question_count,
    build_generation_messages,
    generate_category,
    load_catalog_by_category,
)
from app.services.question_hash import hash_question_text
from tests.helpers import run_with_session


class FakeSync:
    """Record vector upserts without touching Elasticsearch."""

    def __init__(self) -> None:
        self.upserted: list[str] = []

    async def upsert(self, questions: list[InterviewQuestion]) -> int:
        self.upserted.extend(q.question_text for q in questions)
        return len(questions)

    async def delete(self, question_ids: list[int]) -> int:
        return len(question_ids)


def test_catalog_and_prompt_cover_industry_context() -> None:
    catalog = load_catalog_by_category()
    assert len(catalog) == 12
    positions = catalog["金融财会"]
    messages = build_generation_messages("金融财会", positions, ["已有估值题？"], 12)
    user_prompt = messages[-1]["content"]
    assert "金融财会" in user_prompt and "12 道" in user_prompt
    assert "已有估值题？" in user_prompt
    assert str(positions[0]["name"]) in user_prompt


def test_generate_category_dedupes_and_marks_llm_active(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    existing_text = "对一家未上市企业做估值时如何选择估值方法？"

    async def fake_structured(*_args: object, **_kwargs: object) -> tuple[GeneratedBatch, None]:
        return (
            GeneratedBatch(
                questions=[
                    GeneratedQuestion(
                        question_text=existing_text,
                        capability_domain="估值建模",
                        difficulty="medium",
                    ),
                    GeneratedQuestion(
                        question_text="请说明并购尽调中财务与法务的交叉核查要点。",
                        capability_domain="尽调、风控",
                        difficulty="hard",
                        reference_answer="核对资金流与合同条款",
                        tags=["尽调", "风控"],
                    ),
                    GeneratedQuestion(
                        question_text="  请说明并购尽调中财务与法务的交叉核查要点。 ",
                        capability_domain="尽调、风控",
                        difficulty="hard",
                    ),
                ]
            ),
            None,
        )

    monkeypatch.setattr(structured_module, "complete_structured", fake_structured)

    async def scenario(session: AsyncSession) -> None:
        session.add(
            InterviewQuestion(
                category="金融财会",
                category_l1="金融财会",
                question_text=existing_text,
                question_hash=hash_question_text(existing_text),
                status="active",
                source="demo",
                created_by=1,
            )
        )
        await session.flush()

        fake_sync = FakeSync()
        service = InterviewQuestionService(session, fake_sync)
        created, skipped = await generate_category(
            session, "金融财会", count=3, user_id=1, service=service
        )
        assert (created, skipped) == (1, 2)
        assert await active_question_count(session, "金融财会") == 2
        assert fake_sync.upserted == ["请说明并购尽调中财务与法务的交叉核查要点。"]

        rows = (await session.scalars(select(InterviewQuestion))).all()
        generated = next(q for q in rows if q.source == "llm")
        assert generated.status == "active"
        assert generated.category_l1 == "金融财会"
        assert generated.capability_domain == "尽调、风控"
        assert generated.difficulty == "hard"

    run_with_session(scenario)
