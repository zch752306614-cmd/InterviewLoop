"""Tests for M7a evaluation generation (LLM stubbed, no network)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, InvalidStateError, NotFoundError
from app.core.llm.client import LLMResult
from app.core.llm.provider import ProviderTier
from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.schemas.evaluation import EvaluationDraft, EvaluationItemDraft
from app.services import evaluation_service
from app.services.evaluation_service import InterviewEvaluationService
from tests.helpers import run_with_session
from tests.m6_helpers import seed_m6_context
from tests.m7_helpers import seed_m7_context


def fake_result() -> LLMResult:
    """Deterministic LLM metadata for the stubbed structured call."""
    return LLMResult(
        provider="stub",
        model="stub-model",
        tier=ProviderTier.FREE,
        content="{}",
        latency_ms=10.0,
        prompt_tokens=1,
        completion_tokens=1,
    )


def stub_evaluation(draft: EvaluationDraft):
    """Return an async stub that always yields the given draft."""

    async def fake(messages: list[dict[str, str]], schema: type, *, max_tokens: int):
        return draft, fake_result()

    return fake


def test_draft_normalizes_llm_formats() -> None:
    """免费档常见的 '4/5'、中文推荐、dict 列表都要能落到稳定枚举。"""
    draft = EvaluationDraft.model_validate(
        {
            "summary": "整体扎实",
            "recommendation": "推荐",
            "strengths": [{"name": "沟通清晰"}],
            "risks": "不推荐",
            "items": [
                {"dimension": "维度1", "score": "4/5", "evidence": "回答了细节", "comment": "较好"},
                {"dimension": "维度2", "score": 5.4, "evidence": "给出案例"},
            ],
        }
    )
    assert draft.recommendation == "hire"
    assert draft.strengths == ["沟通清晰"]
    assert [item.score for item in draft.items] == [4, 5]


def test_generate_aligns_dimensions_and_computes_score(monkeypatch: pytest.MonkeyPatch) -> None:
    # LLM 只给 2 项且分数带脏格式，service 必须以计划的 3 个维度为准并补中性项
    draft = EvaluationDraft(
        summary="整体可用",
        recommendation="hire",
        strengths=["回答具体"],
        risks=["细节不足"],
        items=[
            EvaluationItemDraft(dimension="任意改名1", score=4, evidence="说明了流程"),
            EvaluationItemDraft(dimension="任意改名2", score=5, evidence="给出了案例"),
        ],
    )
    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(draft))

    async def scenario(session: AsyncSession) -> None:
        entity, _, items = await seed_m7_context(session)
        evaluation, rows = await InterviewEvaluationService(session).generate(entity.id, 1)
        assert evaluation.session_id == entity.id and evaluation.prompt_code == "interview_evaluate"
        assert evaluation.provider == "stub" and evaluation.latency_ms == 10
        assert evaluation.recommendation == "hire" and evaluation.strengths == ["回答具体"]
        assert [row.dimension for row in rows] == [item.dimension for item in items]
        assert [row.score for row in rows] == [4, 5, 3]
        assert rows[0].evidence == "说明了流程" and rows[2].evidence == ""
        assert "未获得充分证据" in rows[2].comment
        # 总分由 service 按维度均值算出，不信任 LLM 给的总分
        assert evaluation.overall_score == 4.0

    run_with_session(scenario)


def test_generate_upserts_without_duplicates(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = EvaluationDraft(
        summary="可录用",
        recommendation="hire",
        items=[
            EvaluationItemDraft(dimension=f"维度{i}", score=4, evidence="有依据")
            for i in range(1, 4)
        ],
    )
    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(draft))

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m7_context(session)
        service = InterviewEvaluationService(session)
        first, _ = await service.generate(entity.id, 1)
        second, rows = await service.generate(entity.id, 1)
        assert first.id == second.id
        assert await session.scalar(select(func.count()).select_from(InterviewEvaluation)) == 1
        assert len(rows) == 3
        assert await session.scalar(select(func.count()).select_from(InterviewEvaluationItem)) == 3

    run_with_session(scenario)


def test_guards_for_ownership_and_transcript(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = EvaluationDraft(summary="可录用", recommendation="hire")
    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(draft))

    async def scenario(session: AsyncSession) -> None:
        service = InterviewEvaluationService(session)
        entity, _, _ = await seed_m7_context(session, with_answers=False)
        with pytest.raises(NotFoundError, match="尚未生成评估报告"):
            await service.get(entity.id, 1)
        with pytest.raises(InvalidStateError, match="没有候选人回答"):
            await service.generate(entity.id, 1)
        with pytest.raises(ForbiddenError):
            await service.generate(entity.id, 2)

    run_with_session(scenario)


def test_guard_for_in_progress_session(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = EvaluationDraft(summary="可录用", recommendation="hire")
    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(draft))

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        with pytest.raises(InvalidStateError, match="仅已完成"):
            await InterviewEvaluationService(session).generate(entity.id, 1)

    run_with_session(scenario)
