"""Tests for the M11c SSE turn endpoint and service orchestration."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import deps
from app.api.v1.endpoints import interview_turns
from app.core.database import get_db_session
from app.core.errors import ExternalServiceError
from app.main import app
from app.models import Base
from app.models.user import User
from app.schemas.agent import TurnDraft, TurnStreamRequest
from app.services import interview_agent_service
from app.services.interview_agent_service import InterviewAgentService
from tests.helpers import run_with_session
from tests.m6_helpers import seed_m6_context

_QUESTION = "请说明你在注册申报中如何核对关键模块？"
_DRAFT = TurnDraft(
    question_type="main",
    question=_QUESTION,
    reason="考察注册资料撰写能力",
    plan_item_status="pending",
)
_USER = User(
    id=1,
    username="alice",
    email="alice@example.com",
    password_hash="x",
    full_name="",
    role="candidate",
    status="active",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)


def fake_result():
    from app.core.llm.client import LLMResult
    from app.core.llm.provider import ProviderTier

    return LLMResult(
        provider="stub",
        model="stub-model",
        tier=ProviderTier.FREE,
        content="{}",
        latency_ms=1.0,
        prompt_tokens=1,
        completion_tokens=1,
    )


def install_stream_stub(
    monkeypatch: pytest.MonkeyPatch,
    *,
    deltas: list[str] | None = None,
    fail_after_delta: bool = False,
    fail_before_delta: bool = False,
    calls: list[int] | None = None,
) -> None:
    """Patch the streaming structured seam with deterministic delta emission."""

    async def fake_stream(messages, schema, *, on_field_delta, max_tokens):
        if calls is not None:
            calls.append(1)
        if fail_before_delta:
            raise ExternalServiceError("流式供应商不可用")
        for piece in deltas if deltas is not None else [_QUESTION[:4], _QUESTION[4:]]:
            await on_field_delta(piece)
        if fail_after_delta:
            raise ExternalServiceError("流式输出校验失败")
        return _DRAFT, fake_result()

    monkeypatch.setattr(interview_agent_service, "_stream_structured", fake_stream)


def test_turn_stream_request_requires_answer_content() -> None:
    assert TurnStreamRequest(action="start").content is None
    with pytest.raises(ValidationError):
        TurnStreamRequest(action="answer", content="   ")
    assert TurnStreamRequest(action="answer", content="有效回答").content == "有效回答"


def test_prepare_and_execute_stream_emits_delta_and_commits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stream_stub(monkeypatch)
    preview: list[str] = []

    async def emit(text: str) -> None:
        preview.append(text)

    async def scenario(session: AsyncSession) -> None:
        entity, _, items = await seed_m6_context(session)
        service = InterviewAgentService(session)
        plan = await service.prepare_stream(entity.id, 1, TurnStreamRequest(action="start"))
        assert plan.prompt_code == "interview_turn_stream" and plan.force_main
        response = await service.execute_stream(plan, emit)
        assert "".join(preview) == _QUESTION == response.question
        assert response.decision == "main" and response.prompt_code == "interview_turn_stream"
        assert response.message is not None and response.message.content == _QUESTION
        turns = await service.list_turns(entity.id, 1)
        assert len(turns) == 1 and turns[0].prompt_code == "interview_turn_stream"
        assert (await service.context_snapshot(entity.id, 1))["current_item_id"] == items[0].id

    run_with_session(scenario)


def test_stream_failure_after_delta_does_not_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    install_stream_stub(monkeypatch, fail_after_delta=True)
    fallback_calls: list[int] = []

    async def fake_non_stream(messages, schema, *, max_tokens):
        fallback_calls.append(1)
        return _DRAFT, fake_result()

    monkeypatch.setattr(interview_agent_service, "_structured", fake_non_stream)

    async def emit(_: str) -> None:
        return None

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewAgentService(session)
        plan = await service.prepare_stream(entity.id, 1, TurnStreamRequest(action="start"))
        with pytest.raises(ExternalServiceError, match="流式输出校验失败"):
            await service.execute_stream(plan, emit)
        assert fallback_calls == []
        assert await service.list_turns(entity.id, 1) == []

    run_with_session(scenario)


def test_stream_failure_before_delta_falls_back_to_non_stream(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    install_stream_stub(monkeypatch, fail_before_delta=True)
    fallback_calls: list[int] = []

    async def fake_non_stream(messages, schema, *, max_tokens):
        fallback_calls.append(1)
        return _DRAFT, fake_result()

    monkeypatch.setattr(interview_agent_service, "_structured", fake_non_stream)

    async def emit(_: str) -> None:
        pytest.fail("首 token 前失败不应推出任何预览")

    async def scenario(session: AsyncSession) -> None:
        entity, _, _ = await seed_m6_context(session)
        service = InterviewAgentService(session)
        plan = await service.prepare_stream(entity.id, 1, TurnStreamRequest(action="start"))
        response = await service.execute_stream(plan, emit)
        assert response.question == _QUESTION and len(fallback_calls) == 1

    run_with_session(scenario)


def _init_db(db_file: Path):
    """Create a file-backed SQLite factory usable across TestClient event loops."""
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", poolclass=NullPool)

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(setup())
    return async_sessionmaker(engine, expire_on_commit=False)


def _parse_sse(text: str) -> list[tuple[str, dict]]:
    frames: list[tuple[str, dict]] = []
    for block in text.strip().split("\n\n"):
        event = ""
        data = ""
        for line in block.splitlines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: "):
                data = line[6:]
        frames.append((event, json.loads(data)))
    return frames


def test_sse_endpoint_emits_delta_then_done(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_stream_stub(monkeypatch)
    db_file = tmp_path / "sse_stream.db"
    factory = _init_db(db_file)

    async def seed() -> int:
        async with factory() as session:
            entity, _, _ = await seed_m6_context(session)
            return entity.id

    session_id = asyncio.run(seed())
    monkeypatch.setattr(interview_turns, "get_session_factory", lambda: factory)

    async def override_db():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[deps.get_current_user] = lambda: _USER
    try:
        resp = client.post(
            f"/api/v1/interview-sessions/{session_id}/turns/stream",
            json={"action": "start"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/event-stream")
        frames = _parse_sse(resp.text)
        assert [event for event, _ in frames] == ["delta", "delta", "done"]
        assert (
            "".join(payload["text"] for event, payload in frames if event == "delta") == _QUESTION
        )
        assert frames[-1][1]["question"] == _QUESTION
        assert frames[-1][1]["prompt_code"] == "interview_turn_stream"
    finally:
        app.dependency_overrides.clear()


def test_sse_endpoint_precondition_returns_http_error(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    install_stream_stub(monkeypatch)
    db_file = tmp_path / "sse_guard.db"
    factory = _init_db(db_file)

    # 直接插一条已有提问决策来触发 422 前置校验
    from app.models.interview_message import InterviewMessage
    from app.models.interview_turn import InterviewTurn

    async def seed() -> int:
        async with factory() as session:
            entity, _, _ = await seed_m6_context(session)
            message = InterviewMessage(
                session_id=entity.id, round_no=1, role="interviewer", content="已有问题"
            )
            session.add(message)
            await session.flush()
            session.add(
                InterviewTurn(
                    session_id=entity.id,
                    message_id=message.id,
                    round_no=1,
                    question_type="main",
                    decision="main",
                    followup_depth=0,
                    reason="",
                    answer_assessment="",
                    prompt_code="interview_turn",
                    provider="stub",
                    model="stub-model",
                    latency_ms=1,
                )
            )
            await session.commit()
            return entity.id

    session_id = asyncio.run(seed())
    monkeypatch.setattr(interview_turns, "get_session_factory", lambda: factory)

    async def override_db():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[deps.get_current_user] = lambda: _USER
    try:
        resp = client.post(
            f"/api/v1/interview-sessions/{session_id}/turns/stream",
            json={"action": "start"},
        )
        assert resp.status_code == 422
        assert "已开始提问" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()
