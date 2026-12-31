"""Interview session endpoints: lifecycle, history and cache observability."""

import logging

from fastapi import APIRouter, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AccessContextDep, AccessibleSession, AdminUser, CurrentUser, DbSession
from app.core.errors import ForbiddenError
from app.schemas.common import Page
from app.schemas.session import (
    MessageCreate,
    MessageRead,
    SessionCreate,
    SessionRead,
    TransitionRequest,
)
from app.services.evaluation_service import InterviewEvaluationService
from app.services.interview_session_service import InterviewSessionService
from app.services.session_cache import SessionStateCache

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/interview-sessions")


async def _auto_generate_evaluation(session: AsyncSession, session_id: int, user_id: int) -> None:
    """Best-effort evaluation right after a candidate finishes their own interview."""
    try:
        await InterviewEvaluationService(session).generate(session_id, user_id)
    except Exception as exc:  # 自动生成失败不得阻塞面试结束
        await session.rollback()
        logger.warning("候选人结束会话后自动生成评估失败: %s: %s", type(exc).__name__, exc)


@router.get("", response_model=Page[SessionRead], summary="分页查询我的面试会话")
async def list_sessions(
    user: CurrentUser,
    session: DbSession,
    access: AccessContextDep,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[SessionRead]:
    """List own sessions; interviewers see all candidates' sessions."""
    rows, total = await InterviewSessionService(session, SessionStateCache()).list_page(
        user.id, page, page_size, all_users=access.is_interviewer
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
async def get_session(
    session_id: int, accessible: AccessibleSession, session: DbSession
) -> SessionRead:
    """Return one accessible session or 404/403."""
    entity = await InterviewSessionService(session, SessionStateCache()).get_owned_or_404(
        session_id, accessible.user_id
    )
    return SessionRead.model_validate(entity)


@router.post("/{session_id}/transition", response_model=SessionRead, summary="推进会话状态")
async def transition_session(
    session_id: int,
    payload: TransitionRequest,
    user: CurrentUser,
    accessible: AccessibleSession,
    session: DbSession,
) -> SessionRead:
    """Candidates may start and finish their own session; interviewers control the rest."""
    owns_session = accessible.user_id == user.id
    starts_own = accessible.status == "created" and payload.target == "in_progress" and owns_session
    finishes_own = (
        accessible.status == "in_progress" and payload.target == "completed" and owns_session
    )
    if user.role != "admin" and not (starts_own or finishes_own):
        raise ForbiddenError("仅面试官可推进后续会话状态")
    entity = await InterviewSessionService(session, SessionStateCache()).transition(
        session_id, accessible.user_id, payload.target
    )
    result = SessionRead.model_validate(entity)
    if finishes_own:
        await _auto_generate_evaluation(session, session_id, accessible.user_id)
    return result


@router.get("/{session_id}/messages", response_model=Page[MessageRead], summary="分页查询对话历史")
async def list_messages(
    session_id: int,
    accessible: AccessibleSession,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> Page[MessageRead]:
    """Return the conversation history of an accessible session."""
    rows, total = await InterviewSessionService(session, SessionStateCache()).list_messages(
        session_id, accessible.user_id, page, page_size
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
    accessible: AccessibleSession,
    session: DbSession,
) -> MessageRead:
    """Append one utterance while the session is in progress."""
    message = await InterviewSessionService(session, SessionStateCache()).append_message(
        session_id, accessible.user_id, payload
    )
    return MessageRead.model_validate(message)


@router.get("/{session_id}/cached-status", summary="查看 Redis 中的会话状态")
async def get_cached_status(
    session_id: int,
    _: AdminUser,
    accessible: AccessibleSession,
    session: DbSession,
) -> dict[str, object]:
    """Expose the best-effort cache for observability."""
    service = InterviewSessionService(session, SessionStateCache())
    entity = await service.get_owned_or_404(session_id, accessible.user_id)
    return {
        "session_id": session_id,
        "db_status": entity.status,
        "cached_status": await service.cached_status(session_id, accessible.user_id),
    }
