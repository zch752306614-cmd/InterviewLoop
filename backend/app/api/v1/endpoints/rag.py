"""RAG reference preview endpoints (M7b)."""

from fastapi import APIRouter

from app.api.deps import AccessibleSession, AdminUser, DbSession
from app.schemas.rag import ReferencePreviewRead
from app.services.rag_service import RagPreviewService

router = APIRouter(prefix="/interview-sessions")


@router.get(
    "/{session_id}/reference-questions",
    response_model=ReferencePreviewRead,
    summary="预览当前会话会参考的题库题",
)
async def preview_reference_questions(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> ReferencePreviewRead:
    """Return semantic matches from the bank; empty when retrieval degrades."""
    return await RagPreviewService(session).preview(session_id, accessible.user_id)
