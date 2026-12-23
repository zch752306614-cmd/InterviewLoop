"""M8b tests: incremental ES vector sync and DB/ES consistency checks."""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_question import InterviewQuestion
from app.rag import sync as sync_module
from app.rag.sync import EsQuestionIndexSync, check_index_consistency
from app.schemas.config import (
    InterviewQuestionBulkCreate,
    InterviewQuestionCreate,
    InterviewQuestionUpdate,
)
from app.services.config_service import InterviewQuestionService
from tests.helpers import run_with_session


class FakeSync:
    """Record index calls without touching Elasticsearch."""

    def __init__(self) -> None:
        self.upserted: list[list[str]] = []
        self.deleted: list[int] = []

    async def upsert(self, questions: list[InterviewQuestion]) -> int:
        self.upserted.append([q.question_text for q in questions])
        return len(questions)

    async def delete(self, question_ids: list[int]) -> int:
        self.deleted.extend(question_ids)
        return len(question_ids)


def test_service_calls_sync_on_create_update_delete_and_bulk() -> None:
    fake = FakeSync()

    async def scenario(session: AsyncSession) -> None:
        service = InterviewQuestionService(session, fake)
        created = await service.create(
            InterviewQuestionCreate(question_text="如何做估值？", category="金融财会"), 1
        )
        assert fake.upserted == [["如何做估值？"]]

        archived = await service.apply_update(created, InterviewQuestionUpdate(status="archived"))
        assert fake.upserted[-1] == ["如何做估值？"]
        assert archived.status == "archived"

        result = await service.bulk_create(
            InterviewQuestionBulkCreate(
                items=[
                    InterviewQuestionCreate(question_text="如何做估值？"),
                    InterviewQuestionCreate(question_text="如何做尽调？", category="金融财会"),
                ]
            ),
            1,
        )
        assert (result.created, result.skipped, result.synced) == (1, 1, 1)
        assert fake.upserted[-1] == ["如何做尽调？"]

        await service.delete(archived)
        assert fake.deleted == [archived.id]

    run_with_session(scenario)


def test_es_sync_uses_category_l1_and_deletes_archived(monkeypatch: pytest.MonkeyPatch) -> None:
    """Indexed documents carry industry_l1 from category_l1; archived docs are removed."""
    captured: dict[str, object] = {}

    class FakeES:
        def __init__(self) -> None:
            self.deleted_ids: list[str] = []

        def delete(self, *, index: str, id: str, refresh: bool = False) -> None:
            self.deleted_ids.append(id)

    fake_es = FakeES()

    async def fake_embed(texts: list[str]) -> tuple[list[list[float]], str]:
        return [[0.1] * 1024 for _ in texts], "stub"

    monkeypatch.setattr(sync_module, "ensure_index", lambda _client: False)
    monkeypatch.setattr(sync_module, "embed", fake_embed)
    monkeypatch.setattr(
        sync_module,
        "upsert_vectors",
        lambda _client, rows: captured.update(rows=rows) or len(rows),
    )

    active = InterviewQuestion(
        id=11,
        category="金融财会",
        category_l1="金融财会",
        question_text="如何做估值？",
        question_hash="h1",
        difficulty="hard",
        status="active",
        source="llm",
        created_by=1,
    )
    archived = InterviewQuestion(
        id=12,
        category="金融财会",
        category_l1="金融财会",
        question_text="旧题",
        question_hash="h2",
        difficulty="easy",
        status="archived",
        source="manual",
        created_by=1,
    )

    sync = EsQuestionIndexSync(fake_es)  # type: ignore[arg-type]
    assert asyncio.run(sync.upsert([active, archived])) == 1
    rows = captured["rows"]
    assert isinstance(rows, list) and len(rows) == 1
    assert rows[0][:4] == (11, "如何做估值？", "金融财会", "hard")
    assert fake_es.deleted_ids == ["12"]


def test_es_sync_degrades_on_embedding_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(_texts: list[str]) -> tuple[list[list[float]], str]:
        raise RuntimeError("embedding quota exceeded")

    monkeypatch.setattr(sync_module, "ensure_index", lambda _client: False)
    monkeypatch.setattr(sync_module, "embed", boom)

    active = InterviewQuestion(
        id=1,
        category="金融财会",
        category_l1="金融财会",
        question_text="如何做估值？",
        question_hash="h",
        status="active",
        source="manual",
        created_by=1,
    )
    sync = EsQuestionIndexSync(object())  # type: ignore[arg-type]
    assert asyncio.run(sync.upsert([active])) == 0


def test_check_index_consistency_reports_missing_and_extra() -> None:
    class FakeES:
        def search(self, **_kwargs: object) -> dict[str, object]:
            return {"hits": {"hits": [{"_id": "1"}, {"_id": "99"}]}}

    async def scenario(session: AsyncSession) -> None:
        session.add(
            InterviewQuestion(
                id=1,
                category="金融财会",
                category_l1="金融财会",
                question_text="题1",
                question_hash="h1",
                status="active",
                source="manual",
                created_by=1,
            )
        )
        session.add(
            InterviewQuestion(
                id=2,
                category="金融财会",
                category_l1="金融财会",
                question_text="题2",
                question_hash="h2",
                status="archived",
                source="manual",
                created_by=1,
            )
        )
        await session.flush()
        stats = await check_index_consistency(session, FakeES())  # type: ignore[arg-type]
        assert stats == {"db_active": 1, "es_docs": 2, "missing": 0, "extra": 1}

    run_with_session(scenario)
