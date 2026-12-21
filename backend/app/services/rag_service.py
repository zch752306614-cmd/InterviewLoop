"""RAG reference preview for the UI (M7b).

只读预览：用当前会话的岗位 + 结构化简历组装查询串，返回语义召回的题库题。
与实际注入 Prompt 的检索走同一个 QuestionRetriever，口径一致（软参考、失败降级）。
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import InvalidStateError
from app.core.es_client import get_es_client
from app.models.job_catalog import JobCatalog
from app.models.resume_profile import ResumeProfile
from app.rag.retriever import QuestionRetriever
from app.schemas.rag import ReferencePreviewRead, ReferenceQuestionRead
from app.services.interview_session_service import InterviewSessionService


class RagPreviewService:
    """Build the reference-question preview for an owned session."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def preview(self, session_id: int, user_id: int) -> ReferencePreviewRead:
        """Return semantically retrieved questions, degrading to empty on failure."""
        entity = await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        profile = (
            await self._session.execute(
                select(ResumeProfile).where(ResumeProfile.resume_id == entity.resume_id)
            )
        ).scalar_one_or_none()
        if profile is None:
            raise InvalidStateError("结构化简历未就绪，无法生成参考题预览")
        catalog = await self._session.get(JobCatalog, entity.catalog_id)
        if catalog is None:
            raise InvalidStateError("会话关联的标准岗位已失效")

        result = await QuestionRetriever(get_es_client()).retrieve(
            catalog.name,
            "、".join(catalog.tech_stack),
            profile.profile_json,
            category=catalog.category_l1,
        )
        return ReferencePreviewRead(
            session_id=session_id,
            degraded=result.degraded,
            reranked=result.reranked,
            questions=[
                ReferenceQuestionRead(
                    question_id=q.question_id,
                    question_text=q.question_text,
                    category=q.category,
                    difficulty=q.difficulty,
                    score=round(q.score, 4),
                )
                for q in result.questions
            ],
        )
