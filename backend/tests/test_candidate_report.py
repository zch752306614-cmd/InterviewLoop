"""第八阶段 M12b：候选人裁剪报告视图与面试官评标信息隔离。"""

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_current_user
from app.core.database import get_db_session
from app.main import app
from app.models import Base
from app.services import report_service
from tests.test_report_service import _owner_user, _references, _seed_report_context

_INTERVIEWER_FIELDS = {
    "recommendation",
    "provider",
    "model",
    "prompt_code",
    "latency_ms",
    "candidate_key",
    "reference_questions",
    "reference_degraded",
    "reference_reranked",
}
_ROUND_INTERNAL_FIELDS = {
    "decision",
    "question_type",
    "followup_depth",
    "reason",
    "provider",
    "latency_ms",
}


@pytest.fixture
def candidate_client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Serve one evaluated session with role switching between candidate and interviewer."""

    async def preview_stub(_self: object, session_id: int, _user_id: int):
        result = _references()
        return result.model_copy(update={"session_id": session_id})

    monkeypatch.setattr(report_service.RagPreviewService, "preview", preview_stub)
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'candidate-report.db'}", poolclass=NullPool
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init() -> int:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as db:
            return await _seed_report_context(monkeypatch, db)

    session_id = asyncio.run(init())

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = override_db

    candidate = _owner_user(1, "alice")
    interviewer = _owner_user(9, "interviewer")
    interviewer.role = "admin"

    def set_user(user) -> None:
        app.dependency_overrides[get_current_user] = lambda: user

    set_user(candidate)
    try:
        yield TestClient(app), session_id, set_user, candidate, interviewer
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_candidate_report_hides_interviewer_internals(candidate_client) -> None:
    client, session_id, _, _, _ = candidate_client
    evaluation = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation")
    assert evaluation.status_code == 200
    assert not _INTERVIEWER_FIELDS.intersection(evaluation.json())
    assert evaluation.json()["overall_score"] == 4.0
    assert len(evaluation.json()["items"]) == 3

    report = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/report")
    assert report.status_code == 200
    payload = report.json()
    assert not _INTERVIEWER_FIELDS.intersection(payload)
    assert payload["evaluation"]["overall_score"] == 4.0
    assert payload["evaluation"]["summary"] == "整体扎实|有案例"
    assert len(payload["rounds"]) == 2
    assert "请介绍你在项目中的实际做法" in payload["rounds"][0]["question"]
    assert "我负责过接口设计与性能优化" in payload["rounds"][0]["answer"]
    assert payload["rounds"][0]["answer_assessment"] == "回答具体"
    assert not _ROUND_INTERNAL_FIELDS.intersection(payload["rounds"][0])

    md = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export")
    assert md.status_code == 200
    assert "面试反馈报告" in md.text
    assert "综合评分" in md.text
    for secret in ("推荐等级", "决策理由", "参考题命中", "stub-model", "interview_turn"):
        assert secret not in md.text

    js = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export?format=json")
    assert js.status_code == 200
    data = json.loads(js.text)
    assert not _INTERVIEWER_FIELDS.intersection(data)
    assert not _ROUND_INTERNAL_FIELDS.intersection(data["rounds"][0])


def test_candidate_cannot_generate_or_cross_read_but_interviewer_keeps_full_view(
    candidate_client,
) -> None:
    client, session_id, set_user, candidate, interviewer = candidate_client
    assert client.post(f"/api/v1/interview-sessions/{session_id}/evaluation").status_code == 403

    set_user(_owner_user(2, "bob"))
    assert (
        client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/report").status_code == 403
    )
    assert (
        client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export").status_code == 403
    )

    set_user(interviewer)
    full = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/report")
    assert full.status_code == 200
    assert full.json()["evaluation"]["recommendation"] == "hire"
    assert full.json()["reference_reranked"] is True
    assert full.json()["rounds"][0]["reason"] == "按计划推进"
    assert full.json()["rounds"][0]["provider"] == "stub"
    md = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export")
    assert "参考题命中" in md.text and "推荐等级" in md.text
    assert client.post(f"/api/v1/interview-sessions/{session_id}/evaluation").status_code == 200

    set_user(candidate)
