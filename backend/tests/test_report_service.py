"""Tests for M9a evaluation report aggregation, rendering and export endpoints."""

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.deps import get_current_user
from app.core.database import get_db_session
from app.main import app
from app.models import Base
from app.models.interview_turn import InterviewTurn
from app.models.user import User
from app.schemas.evaluation import EvaluationDraft, EvaluationItemDraft
from app.schemas.rag import ReferencePreviewRead, ReferenceQuestionRead
from app.services import evaluation_service, report_service
from app.services.evaluation_service import InterviewEvaluationService
from app.services.report_service import EvaluationReportService, render_report_markdown
from tests.helpers import run_with_session
from tests.m7_helpers import seed_m7_context

_STUB_DRAFT = EvaluationDraft(
    summary="整体扎实|有案例",
    recommendation="hire",
    strengths=["回答具体"],
    risks=["深度不足"],
    items=[
        EvaluationItemDraft(
            dimension="维度1", score=4, evidence="说明了流程|有指标", comment="清晰"
        ),
        EvaluationItemDraft(dimension="维度2", score=5, evidence="给出了案例", comment="扎实"),
        EvaluationItemDraft(dimension="维度3", score=3, evidence="", comment="证据不足"),
    ],
)


def _stub_structured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Patch the LLM seam with deterministic evaluation scores."""
    from tests.test_evaluation_service import stub_evaluation

    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(_STUB_DRAFT))


async def _seed_report_context(monkeypatch: pytest.MonkeyPatch, session: AsyncSession) -> int:
    """Create a finished session with an evaluation, decision audit and one turn."""
    _stub_structured(monkeypatch)
    entity, _, _ = await seed_m7_context(session)
    await InterviewEvaluationService(session).generate(entity.id, 1)
    session.add(
        InterviewTurn(
            session_id=entity.id,
            round_no=1,
            question_type="main",
            decision="main",
            followup_depth=0,
            reason="按计划推进",
            answer_assessment="回答具体",
            prompt_code="interview_turn",
            provider="stub",
            model="stub-model",
            latency_ms=12,
        )
    )
    await session.commit()
    return entity.id


def _owner_user(user_id: int, username: str) -> User:
    """Build a test user entity for dependency overrides."""
    return User(
        id=user_id,
        username=username,
        email=f"{username}@example.com",
        password_hash="x",
        full_name="",
        role="candidate",
        status="active",
        created_at=datetime(2026, 1, 1),
    )


def _references() -> ReferencePreviewRead:
    """Deterministic reference hits for report assertions."""
    return ReferencePreviewRead(
        session_id=1,
        degraded=False,
        reranked=True,
        questions=[
            ReferenceQuestionRead(
                question_id=42,
                question_text="如何做接口设计？",
                category="计算机与互联网",
                difficulty="medium",
                score=0.8123,
            )
        ],
    )


def test_report_aggregates_evaluation_rounds_and_references(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def provider() -> ReferencePreviewRead:
        return _references()

    async def scenario(session: AsyncSession) -> None:
        session_id = await _seed_report_context(monkeypatch, session)
        report = await EvaluationReportService(session, reference_provider=provider).build(
            session_id, 1
        )
        assert report.session_id == session_id and report.title == "M5 测试面试"
        assert report.position_name and report.resume_title
        assert report.evaluation.overall_score == 4.0
        assert [item.score for item in report.evaluation.items] == [4, 5, 3]
        assert [rnd.round_no for rnd in report.rounds] == [1, 2]
        assert "请介绍你在项目中的实际做法" in report.rounds[0].question
        assert "我负责过接口设计与性能优化" in report.rounds[0].answer
        assert report.rounds[0].decision == "main"
        assert report.rounds[0].reason == "按计划推进"
        assert report.rounds[0].latency_ms == 12
        assert report.reference_reranked is True and report.reference_degraded is False
        assert [q.question_id for q in report.reference_questions] == [42]

    run_with_session(scenario)


def test_report_degrades_when_reference_retrieval_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def failing_provider() -> ReferencePreviewRead:
        raise RuntimeError("ES unavailable")

    async def scenario(session: AsyncSession) -> None:
        session_id = await _seed_report_context(monkeypatch, session)
        report = await EvaluationReportService(session, reference_provider=failing_provider).build(
            session_id, 1
        )
        assert report.reference_degraded is True
        assert report.reference_questions == []
        assert report.evaluation.overall_score == 4.0
        markdown = render_report_markdown(report)
        assert "检索暂不可用" in markdown

    run_with_session(scenario)


def test_markdown_render_escapes_cells_and_includes_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def provider() -> ReferencePreviewRead:
        return _references()

    async def scenario(session: AsyncSession) -> None:
        session_id = await _seed_report_context(monkeypatch, session)
        report = await EvaluationReportService(session, reference_provider=provider).build(
            session_id, 1
        )
        markdown = render_report_markdown(report)
        assert "# 面试评估报告" in markdown
        assert "说明了流程\\|有指标" in markdown
        assert "整体扎实|有案例" in markdown
        assert "总分：4.00 / 5" in markdown
        assert "推荐等级：推荐" in markdown
        assert "第 1 轮" in markdown and "回答具体" in markdown
        assert "语义召回 + 重排" in markdown and "如何做接口设计？" in markdown

    run_with_session(scenario)


@pytest.fixture
def report_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[TestClient, int, int]]:
    """Serve the API with a file-backed SQLite database shared across event loops."""
    from tests.test_evaluation_service import stub_evaluation

    monkeypatch.setattr(evaluation_service, "_structured", stub_evaluation(_STUB_DRAFT))

    async def preview_stub(_self: object, session_id: int, _user_id: int) -> ReferencePreviewRead:
        result = _references()
        return result.model_copy(update={"session_id": session_id})

    monkeypatch.setattr(report_service.RagPreviewService, "preview", preview_stub)

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'report.db'}")
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def init() -> tuple[int, int]:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with factory() as db:
            ready_id = await _seed_report_context(monkeypatch, db)
            from app.schemas.session import SessionCreate
            from app.services.interview_session_service import InterviewSessionService

            no_eval = await InterviewSessionService(db).create(
                SessionCreate(
                    title="尚无评估的面试",
                    resume_id=1,
                    catalog_id=1,
                    planned_question_count=3,
                ),
                1,
            )
            return ready_id, no_eval.id

    session_id, no_eval_session_id = asyncio.run(init())
    user = _owner_user(1, "alice")
    user.role = "admin"  # 评估报告属面试官端视图

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as db:
            yield db

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        yield client, session_id, no_eval_session_id
    finally:
        app.dependency_overrides.clear()
        asyncio.run(engine.dispose())


def test_report_and_export_endpoints(
    report_client: tuple[TestClient, int, int],
) -> None:
    client, session_id, no_eval_session_id = report_client
    detail = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/report")
    assert detail.status_code == 200
    assert detail.json()["evaluation"]["overall_score"] == 4.0
    assert len(detail.json()["rounds"]) == 2
    assert detail.json()["reference_reranked"] is True

    md = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export")
    assert md.status_code == 200
    assert "text/markdown" in md.headers["content-type"]
    assert "attachment" in md.headers["content-disposition"]
    assert "# 面试评估报告" in md.text

    js = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export?format=json")
    assert js.status_code == 200
    assert "application/json" in js.headers["content-type"]
    assert json.loads(js.text)["evaluation"]["overall_score"] == 4.0

    invalid = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export?format=pdf")
    assert invalid.status_code == 422

    missing = client.get(f"/api/v1/interview-sessions/{no_eval_session_id}/evaluation/report")
    assert missing.status_code == 404

    app.dependency_overrides[get_current_user] = lambda: _owner_user(2, "bob")
    try:
        forbidden = client.get(f"/api/v1/interview-sessions/{session_id}/evaluation/export")
        assert forbidden.status_code == 403
    finally:
        app.dependency_overrides[get_current_user] = lambda: _owner_user(1, "alice")
