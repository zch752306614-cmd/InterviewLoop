"""Tests for M6 dynamic questioning (LLM stubbed, no network)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context_builder import _render_history
from app.core.config import settings
from app.core.errors import ForbiddenError, InvalidStateError, NotFoundError
from app.core.llm.client import LLMResult
from app.core.llm.provider import ProviderTier
from app.models.interview_message import InterviewMessage
from app.models.interview_plan import InterviewPlanItem
from app.schemas.agent import AnswerRequest, TurnDraft
from app.schemas.session import MessageCreate
from app.services import interview_agent_service
from app.services.interview_agent_service import InterviewAgentService
from app.services.interview_session_service import InterviewSessionService
from tests.helpers import run_with_session
from tests.m5_helpers import seed_m5_context
from tests.m6_helpers import seed_m6_context


def fake_result() -> LLMResult:
    """Deterministic LLM metadata for stubbed structured calls."""
    return LLMResult(
        provider="stub",
        model="stub-model",
        tier=ProviderTier.FREE,
        content="{}",
        latency_ms=12.0,
        prompt_tokens=1,
        completion_tokens=1,
    )


def stub_turns(drafts: list[TurnDraft], calls: list[int] | None = None):
    """Return an async stub that replays drafts and counts calls."""

    async def fake(messages: list[dict[str, str]], schema: type, *, max_tokens: int):
        if calls is not None:
            calls.append(len(messages))
        value = drafts.pop(0) if len(drafts) > 1 else drafts[0]
        return value, fake_result()

    return fake


def test_start_generates_first_question_and_audit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        interview_agent_service,
        "_structured",
        stub_turns([TurnDraft(question_type="main", question="请解释 FastAPI 依赖注入？")]),
    )

    async def scenario(session: AsyncSession) -> None:
        entity, _, items = await seed_m6_context(session)
        service = InterviewAgentService(session)
        response = await service.start(entity.id, 1)
        assert response.decision == "main" and response.question == "请解释 FastAPI 依赖注入？"
        assert response.prompt_code == "interview_turn" and response.provider == "stub"
        assert response.message is not None and response.message.role == "interviewer"
        assert response.message.round_no == 1 and not response.finished
        assert response.current_item_id == items[0].id and response.question_count == 3

        snapshot = await service.context_snapshot(entity.id, 1)
        assert snapshot["done_count"] == 0 and snapshot["history_total"] == 1
        assert snapshot["current_item_id"] == items[0].id

        turns = await service.list_turns(entity.id, 1)
        assert len(turns) == 1 and turns[0].decision == "main"
        assert turns[0].message_id == response.message.id
        with pytest.raises(InvalidStateError, match="已开始提问"):
            await service.start(entity.id, 1)

    run_with_session(scenario)


def test_followup_depth_cap_forces_progression(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        interview_agent_service,
        "_structured",
        stub_turns(
            [
                TurnDraft(question_type="main", question="第一问？", plan_item_status="done"),
                TurnDraft(question_type="followup", question="能展开说说吗？"),
            ],
            calls,
        ),
    )

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewAgentService(session)
        await service.start(entity.id, 1)
        decisions, dones = [], []
        for index in range(3):
            result = await service.answer(entity.id, 1, AnswerRequest(content=f"回答{index}"))
            decisions.append(result.decision)
            dones.append(result.done_count)
        # 深度上限 2：第三次 LLM 仍想追问，service 强制推进主问题并收尾该维度
        assert decisions == ["followup", "followup", "main"]
        assert dones == [0, 0, 1]
        assert (
            await session.scalar(select(func.count()).select_from(InterviewMessage)) == 7
        )  # 首问 1 + 3 轮×(回答+追问)
        turns = await service.list_turns(entity.id, 1)
        assert [turn.followup_depth for turn in turns] == [0, 1, 2, 0]
        assert turns[3].question_type == "followup" and turns[3].decision == "main"

    run_with_session(scenario)


def test_finish_converges_plan_without_extra_llm_call(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    monkeypatch.setattr(
        interview_agent_service,
        "_structured",
        stub_turns([TurnDraft(question_type="finish", plan_item_status="done")], calls),
    )

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewAgentService(session)
        await service.start(entity.id, 1)
        for index in range(4):
            result = await service.answer(entity.id, 1, AnswerRequest(content=f"回答{index}"))
            assert result.finished and result.message is None and result.question == ""
        # 3 个维度由 LLM 收尾，第 4 次已无待考察维度，不再调用 LLM
        assert len(calls) == 4  # start + 3 次有维度的回答
        assert (await service.context_snapshot(entity.id, 1))["done_count"] == 3
        statuses = list(
            (
                await session.execute(
                    select(InterviewPlanItem.status).order_by(InterviewPlanItem.seq)
                )
            ).scalars()
        )
        assert statuses == ["done", "done", "done"]

    run_with_session(scenario)


def test_requires_plan_before_questioning(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        interview_agent_service,
        "_structured",
        stub_turns([TurnDraft(question_type="main", question="第一问？")]),
    )

    async def scenario(session: AsyncSession) -> None:
        _, _, created = await seed_m5_context(session)
        service = InterviewAgentService(session)
        with pytest.raises(InvalidStateError, match="仅进行中"):
            await service.start(created.id, 1)
        with pytest.raises(NotFoundError, match="尚未生成"):
            await service.context_snapshot(created.id, 1)

    run_with_session(scenario)


def test_ownership_and_open_state_guards(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        interview_agent_service,
        "_structured",
        stub_turns([TurnDraft(question_type="main", question="第一问？")]),
    )

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewAgentService(session)
        with pytest.raises(ForbiddenError):
            await service.context_snapshot(entity.id, 999)
        await InterviewSessionService(session).transition(entity.id, 1, "paused")
        with pytest.raises(InvalidStateError, match="仅进行中"):
            await service.answer(entity.id, 1, AnswerRequest(content="迟到的回答"))

    run_with_session(scenario)


def test_context_window_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "interview_context_max_messages", 3)
    monkeypatch.setattr(settings, "interview_context_max_chars", 200)

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewSessionService(session)
        for index in range(8):
            await service.append_message(
                entity.id,
                1,
                MessageCreate(role="candidate", content=f"第{index}条较长的回答内容" * 4),
            )
        snapshot = await InterviewAgentService(session).context_snapshot(entity.id, 1)
        assert snapshot["history_total"] == 8
        assert snapshot["history_count"] <= 3
        assert snapshot["followup_depth"] == 0
        assert "维度1" in str(snapshot["plan_progress"])
        assert int(snapshot["max_followup_depth"]) == 2

    run_with_session(scenario)


def test_render_history_clips_by_char_budget() -> None:
    from types import SimpleNamespace

    messages = [
        SimpleNamespace(round_no=index, role="candidate", content="内容" * 20)
        for index in range(1, 6)
    ]
    text, count = _render_history(messages[::-1], 60)
    assert count >= 1 and "第5轮" in text
    assert all(f"第{index}轮" not in text for index in range(1, 3))
