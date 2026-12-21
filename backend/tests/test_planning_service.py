"""Tests for resume structuring and plan generation (LLM stubbed, no network)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, InvalidStateError, NotFoundError
from app.core.llm.client import LLMResult
from app.core.llm.provider import ProviderTier
from app.models.interview_plan import InterviewPlanItem
from app.schemas.planning import PlanDraft, PlanItemDraft, ResumeProfileData
from app.services import planning_service
from app.services.interview_session_service import InterviewSessionService
from app.services.planning_service import InterviewPlanService, ResumeProfileService
from tests.helpers import run_with_session
from tests.m5_helpers import seed_m5_context


def fake_result() -> LLMResult:
    """Deterministic LLM metadata for the stubbed structured calls."""
    return LLMResult(
        provider="stub",
        model="stub-model",
        tier=ProviderTier.FREE,
        content="{}",
        latency_ms=10.0,
        prompt_tokens=1,
        completion_tokens=1,
    )


def stub_structured(calls: list[str]):
    """Return an async stub that records which schema was requested."""

    async def fake(messages: list[dict[str, str]], schema: type, *, max_tokens: int):
        calls.append(schema.__name__)
        if schema is ResumeProfileData:
            value = ResumeProfileData(
                summary="五年 Java 后端", years_of_experience=5, skills=["Spring Boot"]
            )
        else:
            value = PlanDraft(
                summary="覆盖技术栈与项目",
                items=[
                    PlanItemDraft(
                        dimension=f"维度{i}",
                        target_question=f"第{i}个技术问题？",
                        skill_tags=["Java"],
                    )
                    for i in range(1, 6)
                ],
            )
        return value, fake_result()

    return fake


def test_extract_caches_and_force_regenerates(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(planning_service, "_structured", stub_structured(calls))

    async def scenario(session: AsyncSession) -> None:
        resume, _, _ = await seed_m5_context(session)
        service = ResumeProfileService(session)
        first = await service.extract(resume.id, 1)
        assert first.status == "ready" and first.provider == "stub"
        assert first.prompt_code == "resume_extract"
        assert first.profile_json["years_of_experience"] == 5
        second = await service.extract(resume.id, 1)
        assert second.id == first.id and calls == ["ResumeProfileData"]
        await service.extract(resume.id, 1, force=True)
        assert calls == ["ResumeProfileData", "ResumeProfileData"]
        with pytest.raises(ForbiddenError):
            await service.extract(resume.id, 999)

    run_with_session(scenario)


def test_generate_plan_creates_items_and_regenerates(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(planning_service, "_structured", stub_structured(calls))

    async def scenario(session: AsyncSession) -> None:
        _, _, entity = await seed_m5_context(session)
        service = InterviewPlanService(session)
        plan, items = await service.generate(entity.id, 1)
        assert plan.prompt_code == "plan_generate" and plan.provider == "stub"
        # 会话计划题量为 3，即使 LLM 给了 5 个维度也要截断
        assert len(items) == 3 and [item.seq for item in items] == [1, 2, 3]
        assert all(item.status == "pending" for item in items)
        assert "ResumeProfileData" in calls and "PlanDraft" in calls

        again, new_items = await service.generate(entity.id, 1)
        assert again.id == plan.id and len(new_items) == 3
        total = await session.scalar(select(func.count()).select_from(InterviewPlanItem))
        assert total == 3  # 旧计划项已删除，不会累积

    run_with_session(scenario)


def test_update_item_status_and_binding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(planning_service, "_structured", stub_structured([]))

    async def scenario(session: AsyncSession) -> None:
        _, _, entity = await seed_m5_context(session)
        service = InterviewPlanService(session)
        _, items = await service.generate(entity.id, 1)
        updated = await service.update_item_status(entity.id, items[0].id, "done", 1)
        assert updated.status == "done"
        with pytest.raises(NotFoundError):
            await service.update_item_status(entity.id, 999999, "done", 1)
        with pytest.raises(ForbiddenError):
            await service.get(entity.id, 999)

    run_with_session(scenario)


def test_get_plan_without_generation_raises_not_found() -> None:
    async def scenario(session: AsyncSession) -> None:
        _, _, entity = await seed_m5_context(session)
        with pytest.raises(NotFoundError, match="尚未生成"):
            await InterviewPlanService(session).get(entity.id, 1)

    run_with_session(scenario)


def test_generate_rejects_finished_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(planning_service, "_structured", stub_structured([]))

    async def scenario(session: AsyncSession) -> None:
        _, _, entity = await seed_m5_context(session)
        state = InterviewSessionService(session)
        await state.transition(entity.id, 1, "in_progress")
        await state.transition(entity.id, 1, "completed")
        with pytest.raises(InvalidStateError, match="已结束的会话"):
            await InterviewPlanService(session).generate(entity.id, 1)

    run_with_session(scenario)
