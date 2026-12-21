"""Integration tests for the built-in catalog, resumes and the mandatory rule."""

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, InvalidStateError, NotFoundError
from app.models.job_catalog import JobCatalog
from app.schemas.session import SessionCreate
from app.services.catalog_seeder import ensure_catalog, load_catalog
from app.services.interview_session_service import InterviewSessionService
from app.services.resume_service import ResumeService, get_active_catalog_or_422
from tests.helpers import run_with_session
from tests.m4_helpers import seed_m4_context


def test_catalog_seed_is_idempotent() -> None:
    async def scenario(session: AsyncSession) -> None:
        assert len(load_catalog()) == 76
        total, changes = await ensure_catalog(session)
        assert (total, len(changes)) == (76, 76)
        total2, changes2 = await ensure_catalog(session)
        assert (total2, changes2) == (76, [])
        rows = (await session.execute(select(JobCatalog))).scalars().all()
        assert len(rows) == 76
        assert all(row.status == "active" for row in rows)

    run_with_session(scenario)


def test_catalog_covers_whole_industry_spectrum() -> None:
    """字典不能只覆盖计算机方向；每条岗位都要有可用作方向边界的能力域。"""
    entries = load_catalog()
    categories = {entry.category_l1 for entry in entries}
    assert len(categories) == 12
    assert {"金融财会", "医疗健康", "教育培训", "生产制造与供应链"} <= categories
    assert all(entry.tech_stack for entry in entries)
    assert all(entry.category_l2 for entry in entries)
    non_tech = [entry for entry in entries if entry.category_l1 == "金融财会"]
    assert len(non_tech) == 5
    assert all("Java" not in entry.tech_stack for entry in non_tech)
    assert len({entry.sort_no for entry in entries}) == len(entries)


def test_resume_text_crud_and_ownership() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, _ = await seed_m4_context(session)
        service = ResumeService(session)
        assert resume.source_type == "text"
        assert resume.text_length > 100
        with pytest.raises(ForbiddenError, match="无权访问"):
            await service.get_owned_or_404(resume.id, 2)
        with pytest.raises(NotFoundError, match="简历不存在"):
            await service.get_owned_or_404(999, 1)
        rows, total = await service.list_page(1, 1, 20)
        assert (len(rows), total) == (1, 1)
        await service.delete(resume.id, 1)
        assert (await service.list_page(1, 1, 20))[1] == 0

    run_with_session(scenario)


def test_referenced_resume_cannot_be_deleted() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, catalog = await seed_m4_context(session)
        await InterviewSessionService(session).create(
            SessionCreate(title="占用简历的会话", resume_id=resume.id, catalog_id=catalog.id), 1
        )
        with pytest.raises(ConflictError, match="已被面试会话引用"):
            await ResumeService(session).delete(resume.id, 1)

    run_with_session(scenario)


def test_session_requires_valid_resume_and_catalog() -> None:
    async def scenario(session: AsyncSession) -> None:
        resume, catalog = await seed_m4_context(session)
        service = InterviewSessionService(session)
        with pytest.raises(ValidationError):
            SessionCreate(title="缺少必填项")
        with pytest.raises(ForbiddenError, match="无权访问"):
            await service.create(
                SessionCreate(title="x", resume_id=resume.id, catalog_id=catalog.id), 2
            )
        with pytest.raises(NotFoundError, match="简历不存在"):
            await service.create(
                SessionCreate(title="x", resume_id=99999, catalog_id=catalog.id), 1
            )
        with pytest.raises(InvalidStateError, match="请选择有效的标准岗位"):
            await service.create(SessionCreate(title="x", resume_id=resume.id, catalog_id=99999), 1)
        assert await get_active_catalog_or_422(session, catalog.id) is not None

    run_with_session(scenario)
