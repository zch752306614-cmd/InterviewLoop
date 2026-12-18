"""Interview session endpoints: lifecycle, history and cache observability."""

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.session import (
    MessageCreate,
    MessageRead,
    SessionCreate,
    SessionRead,
    TransitionRequest,
)
from app.services.interview_session_service import InterviewSessionService
from app.services.session_cache import SessionStateCache

router = APIRouter(prefix="/interview-sessions")


@router.get("", response_model=Page[SessionRead], summary="分页查询我的面试会话")
async def list_sessions(
    user: CurrentUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[SessionRead]:
    """List sessions belonging to the caller."""
    rows, total = await InterviewSessionService(session, SessionStateCache()).list_page(
        user.id, page, page_size
    )
    return Page[SessionRead](
        items=[SessionRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=SessionRead, status_code=201, summary="创建面试任务")
async def create_session(
    payload: SessionCreate, user: CurrentUser, session: DbSession
) -> SessionRead:
    """Create an interview task in the created state."""
    entity = await InterviewSessionService(session, SessionStateCache()).create(payload, user.id)
    return SessionRead.model_validate(entity)


@router.get("/{session_id}", response_model=SessionRead, summary="查询会话详情")
async def get_session(session_id: int, user: CurrentUser, session: DbSession) -> SessionRead:
    """Return one owned session or 404/403."""
    entity = await InterviewSessionService(session, SessionStateCache()).get_owned_or_404(
        session_id, user.id
    )
    return SessionRead.model_validate(entity)


@router.post("/{session_id}/transition", response_model=SessionRead, summary="推进会话状态")
async def transition_session(
    session_id: int,
    payload: TransitionRequest,
    user: CurrentUser,
    session: DbSession,
) -> SessionRead:
    """Apply a state-machine validated transition."""
    entity = await InterviewSessionService(session, SessionStateCache()).transition(
        session_id, user.id, payload.target
    )
    return SessionRead.model_validate(entity)


@router.get("/{session_id}/messages", response_model=Page[MessageRead], summary="分页查询对话历史")
async def list_messages(
    session_id: int,
    user: CurrentUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> Page[MessageRead]:
    """Return the conversation history of an owned session."""
    rows, total = await InterviewSessionService(session, SessionStateCache()).list_messages(
        session_id, user.id, page, page_size
    )
    return Page[MessageRead](
        items=[MessageRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/{session_id}/messages", response_model=MessageRead, status_code=201, summary="追加对话消息"
)
async def append_message(
    session_id: int,
    payload: MessageCreate,
    user: CurrentUser,
    session: DbSession,
) -> MessageRead:
    """Append one utterance while the session is in progress."""
    message = await InterviewSessionService(session, SessionStateCache()).append_message(
        session_id, user.id, payload
    )
    return MessageRead.model_validate(message)


@router.get("/{session_id}/cached-status", summary="查看 Redis 中的会话状态")
async def get_cached_status(
    session_id: int, user: CurrentUser, session: DbSession
) -> dict[str, object]:
    """Expose the best-effort cache for observability."""
    service = InterviewSessionService(session, SessionStateCache())
    entity = await service.get_owned_or_404(session_id, user.id)
    return {
        "session_id": session_id,
        "db_status": entity.status,
        "cached_status": await service.cached_status(session_id, user.id),
    }
