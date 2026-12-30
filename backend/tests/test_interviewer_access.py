"""M11d role-based access matrix for candidate and interviewer views."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api import deps
from app.api.v1.endpoints import interview_turns
from app.core.database import get_db_session
from app.main import app
from app.models import Base
from app.models.interview_message import InterviewMessage
from app.models.interview_session import InterviewSession
from app.models.interview_turn import InterviewTurn
from app.models.user import User
from app.services import interview_agent_service
from app.services.session_cache import SessionStateCache
from tests.m6_helpers import seed_m6_context

_CANDIDATE = User(
    id=1,
    username="alice",
    email="alice@example.com",
    password_hash="x",
    full_name="",
    role="candidate",
    status="active",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)
_INTERVIEWER = User(
    id=9,
    username="interviewer",
    email="interviewer@example.com",
    password_hash="x",
    full_name="",
    role="admin",
    status="active",
    created_at=datetime(2026, 1, 1, tzinfo=UTC),
)


def _init_db(db_file: Path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}", poolclass=NullPool)

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(setup())
    return async_sessionmaker(engine, expire_on_commit=False)


@pytest.fixture
def access_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Serve two owned sessions on an isolated SQLite file with role switching."""
    factory = _init_db(tmp_path / "access.db")
    monkeypatch.setattr(interview_turns, "get_session_factory", lambda: factory)

    async def empty_references(*_a: object, **_k: object) -> str:
        return "（无）"

    monkeypatch.setattr(interview_agent_service, "retrieve_reference_block", empty_references)

    async def noop_clear(_self: SessionStateCache, _session_id: int) -> None:
        return None

    monkeypatch.setattr(SessionStateCache, "clear", noop_clear)

    async def seed() -> tuple[int, int]:
        async with factory() as db:
            entity, _, _ = await seed_m6_context(db)
            own_id = entity.id
            other = InterviewSession(
                user_id=9,
                job_id=None,
                template_id=None,
                resume_id=entity.resume_id,
                catalog_id=entity.catalog_id,
                candidate_key=None,
                title="他人面试",
                status="in_progress",
                planned_question_count=3,
                current_round=0,
            )
            db.add(other)
            await db.flush()
            message = InterviewMessage(
                session_id=other.id, round_no=1, role="interviewer", content="他人会话问题"
            )
            db.add(message)
            await db.flush()
            db.add(
                InterviewTurn(
                    session_id=other.id,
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
            await db.commit()
            return own_id, other.id

    own_id, other_id = asyncio.run(seed())

    async def override_db():
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = override_db

    def set_user(user: User) -> None:
        app.dependency_overrides[deps.get_current_user] = lambda: user

    set_user(_CANDIDATE)
    try:
        yield TestClient(app), own_id, other_id, set_user
    finally:
        app.dependency_overrides.clear()


def test_candidate_sees_only_own_session_and_cannot_use_interviewer_endpoints(
    access_client,
) -> None:
    client, own_id, other_id, set_user = access_client
    assert client.get(f"/api/v1/interview-sessions/{own_id}").status_code == 200
    assert client.get(f"/api/v1/interview-sessions/{other_id}").status_code == 403
    assert client.get(f"/api/v1/interview-sessions/{other_id}/messages").status_code == 403
    assert len(client.get("/api/v1/interview-sessions").json()["items"]) == 1

    interviewer_only = [
        f"/api/v1/interview-sessions/{own_id}/turns",
        f"/api/v1/interview-sessions/{own_id}/context",
        f"/api/v1/interview-sessions/{own_id}/cached-context",
        f"/api/v1/interview-sessions/{own_id}/cached-status",
        f"/api/v1/interview-sessions/{own_id}/evaluation",
        f"/api/v1/interview-sessions/{own_id}/evaluation/report",
        f"/api/v1/interview-sessions/{own_id}/reference-questions",
        f"/api/v1/interview-sessions/{own_id}/plan",
    ]
    for path in interviewer_only:
        assert client.get(path).status_code == 403, path
    assert client.get("/api/v1/candidates/any-key/comparison").status_code == 403

    # 候选人仅可推进 created -> in_progress，不可结束会话
    assert (
        client.post(
            f"/api/v1/interview-sessions/{own_id}/transition", json={"target": "completed"}
        ).status_code
        == 403
    )

    set_user(_INTERVIEWER)
    assert len(client.get("/api/v1/interview-sessions").json()["items"]) == 2
    assert client.get(f"/api/v1/interview-sessions/{other_id}").status_code == 200
    assert client.get(f"/api/v1/interview-sessions/{other_id}/turns").status_code == 200
    assert (
        client.post(
            f"/api/v1/interview-sessions/{other_id}/transition",
            json={"target": "completed"},
        ).status_code
        == 200
    )
