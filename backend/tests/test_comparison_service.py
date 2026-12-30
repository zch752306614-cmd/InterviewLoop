"""Tests for M9b candidate identity, cross-session aggregation and export endpoints."""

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
from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.models.interview_session import InterviewSession
from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.models.user import User
from app.services.candidate_key import candidate_identity, candidate_key_for_resume
from app.services.comparison_service import (
    CandidateComparisonService,
    render_comparison_markdown,
)
from tests.helpers import run_with_session


async def _seed_comparison(session: AsyncSession) -> tuple[str, str]:
    """Create two evaluated sessions of one candidate plus skipped and foreign rows."""
    catalog = JobCatalog(
        id=1,
        code="cat-python",
        name="Python 后端工程师",
        category_l1="技术研发",
        category_l2="后端开发",
        tech_stack=["Python", "FastAPI"],
        status="active",
    )
    resume = Resume(
        id=1,
        user_id=1,
        source_type="text",
        title="李四简历",
        raw_text="姓名：李四\n邮箱：lisi@example.com\n6 年 Python 经验",
        file_name="",
        file_size=0,
        page_count=0,
    )
    other_resume = Resume(
        id=2,
        user_id=1,
        source_type="text",
        title="无身份信息简历",
        raw_text="5 年后端经验，熟悉 FastAPI",
        file_name="",
        file_size=0,
        page_count=0,
    )
    session.add_all([catalog, resume, other_resume])

    key = candidate_key_for_resume(resume.raw_text, resume.id)
    weak_key = candidate_key_for_resume(other_resume.raw_text, other_resume.id)

    def make_session(
        session_id: int,
        user_id: int,
        resume_id: int,
        candidate_key: str,
        status: str,
        created: datetime,
    ) -> InterviewSession:
        return InterviewSession(
            id=session_id,
            user_id=user_id,
            job_id=None,
            template_id=None,
            resume_id=resume_id,
            catalog_id=catalog.id,
            candidate_key=candidate_key,
            title=f"面试 #{session_id}",
            status=status,
            planned_question_count=5,
            current_round=0,
            created_at=created,
            ended_at=created if status == "completed" else None,
        )

    session.add_all(
        [
            make_session(1, 1, 1, key, "completed", datetime(2026, 1, 1)),
            make_session(2, 1, 1, key, "completed", datetime(2026, 2, 1)),
            make_session(3, 1, 1, key, "completed", datetime(2026, 3, 1)),
            make_session(4, 1, 1, key, "in_progress", datetime(2026, 4, 1)),
            make_session(5, 2, 1, key, "completed", datetime(2026, 5, 1)),
            make_session(6, 1, 2, weak_key, "completed", datetime(2026, 6, 1)),
        ]
    )

    def make_eval(
        eval_id: int,
        session_id: int,
        score: float,
        recommendation: str,
        summary: str,
        items: list[tuple[str, int]],
    ) -> None:
        session.add(
            InterviewEvaluation(
                id=eval_id,
                session_id=session_id,
                resume_id=1,
                catalog_id=catalog.id,
                prompt_code="interview_evaluate",
                provider="stub",
                model="stub-model",
                latency_ms=10,
                overall_score=score,
                recommendation=recommendation,
                summary=summary,
                strengths=["回答具体"],
                risks=["深度不够"],
                status="active",
            )
        )
        for seq, (dimension, value) in enumerate(items, start=1):
            session.add(
                InterviewEvaluationItem(
                    evaluation_id=eval_id,
                    seq=seq,
                    dimension=dimension,
                    score=value,
                    evidence="证据",
                    comment="评语",
                )
            )

    make_eval(1, 1, 3.5, "hold", "整体扎实|有数据", [("维度A", 3), ("维度|B", 4)])
    make_eval(2, 2, 4.2, "hire", "第二轮明显提升", [("维度A", 5), ("维度C", 2)])
    make_eval(3, 5, 1.0, "no_hire", "他人会话", [("维度A", 1)])
    make_eval(4, 6, 2.8, "hold", "弱匹配会话", [("维度A", 3)])
    await session.commit()
    return key, weak_key


def test_comparison_aggregates_trends_and_enforces_isolation() -> None:
    async def scenario(session: AsyncSession) -> None:
        key, weak_key = await _seed_comparison(session)
        result = await CandidateComparisonService(session).get(key, 1)
        assert result.candidate_name == "李四"
        assert result.candidate_email == "lisi@example.com"
        assert result.weak_match is False
        assert [row.session_id for row in result.sessions] == [1, 2]
        assert result.score_trend == [3.5, 4.2]
        assert result.recommendation_trend == ["hold", "hire"]
        assert [d.dimension for d in result.dimensions] == ["维度A", "维度|B", "维度C"]
        assert [d.scores for d in result.dimensions] == [[3, 5], [4, None], [None, 2]]
        assert [d.delta for d in result.dimensions] == [2, None, None]

        # service 默认仍按 user_id 隔离；面试官端显式 all_users=True 才跨用户
        own = await CandidateComparisonService(session).get(key, 2)
        assert [row.session_id for row in own.sessions] == [5]
        cross = await CandidateComparisonService(session).get(key, 2, all_users=True)
        assert [row.session_id for row in cross.sessions] == [1, 2, 5]

        markdown = render_comparison_markdown(result)
        assert "# 候选人跨会话对比 · 李四" in markdown
        assert "整体扎实|有数据" in markdown
        assert "| 维度A | 3 | 5 | +2 |" in markdown
        assert "| 维度\\|B | 4 | — | — |" in markdown

        weak = await CandidateComparisonService(session).get(weak_key, 1)
        assert weak.weak_match is True and weak.candidate_name == ""
        assert weak.session_count == 1 and [r.session_id for r in weak.sessions] == [6]

    run_with_session(scenario)


def test_comparison_rejects_foreign_owner_and_unknown_key() -> None:
    async def scenario(session: AsyncSession) -> None:
        key, _ = await _seed_comparison(session)
        with pytest.raises(Exception, match="该候选人暂无可对比的面试会话"):
            await CandidateComparisonService(session).get(key, 999)

    run_with_session(scenario)


def test_comparison_api_and_exports(tmp_path: Path) -> None:
    """Serve the comparison API with a file-backed SQLite database."""

    async def init() -> str:
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'comparison.db'}")
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            key, _ = await _seed_comparison(db)
        await engine.dispose()
        return key

    key = asyncio.run(init())
    owner = User(
        id=1,
        username="alice",
        email="alice@example.com",
        password_hash="x",
        full_name="",
        role="admin",  # 跨会话对比属面试官端视图
        status="active",
        created_at=datetime(2026, 1, 1),
    )
    other = User(
        id=2,
        username="bob",
        email="bob@example.com",
        password_hash="x",
        full_name="",
        role="candidate",
        status="active",
        created_at=datetime(2026, 1, 1),
    )

    async def override_db() -> AsyncIterator[AsyncSession]:
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'comparison.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory() as db:
            yield db
        await engine.dispose()

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    try:
        detail = client.get(f"/api/v1/candidates/{key}/comparison")
        assert detail.status_code == 200
        assert detail.json()["candidate_name"] == "李四"
        # 面试官端跨用户聚合 user 1 与 user 2 的已完成且已评估会话
        assert [row["session_id"] for row in detail.json()["sessions"]] == [1, 2, 5]

        md = client.get(f"/api/v1/candidates/{key}/comparison/export")
        assert md.status_code == 200
        assert "# 候选人跨会话对比 · 李四" in md.text
        assert ".md" in md.headers["content-disposition"]

        js = client.get(f"/api/v1/candidates/{key}/comparison/export?format=json")
        assert js.status_code == 200
        assert json.loads(js.text)["score_trend"] == [3.5, 4.2, 1.0]

        assert (
            client.get(f"/api/v1/candidates/{key}/comparison/export?format=pdf").status_code == 422
        )

        # 候选人端不可访问跨会话对比（面试官端专属）
        app.dependency_overrides[get_current_user] = lambda: other
        assert client.get(f"/api/v1/candidates/{key}/comparison").status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_session_creation_derives_candidate_key() -> None:
    """Runtime session creation writes the same key as migration backfill."""
    from app.schemas.session import SessionCreate
    from app.services.interview_session_service import InterviewSessionService

    async def scenario(session: AsyncSession) -> None:
        session.add(
            JobCatalog(
                id=1,
                code="cat-python",
                name="Python 后端工程师",
                category_l1="技术研发",
                category_l2="后端开发",
                tech_stack=["Python"],
                status="active",
            )
        )
        resume = Resume(
            id=1,
            user_id=1,
            source_type="text",
            title="李四简历",
            raw_text="姓名：李四\n邮箱：lisi@example.com",
            file_name="",
            file_size=0,
            page_count=0,
        )
        session.add(resume)
        await session.commit()

        created = await InterviewSessionService(session).create(
            SessionCreate(title="新面试", resume_id=1, catalog_id=1), 1
        )
        expected = candidate_identity(resume.raw_text, resume.id).key
        assert created.candidate_key == expected

    run_with_session(scenario)
