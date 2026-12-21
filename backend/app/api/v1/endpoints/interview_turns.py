"""Dynamic questioning endpoints: start, answer, context and audit trail."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession
from app.schemas.agent import (
    AnswerRequest,
    ContextRead,
    InterviewTurnRead,
    TurnResponse,
)
from app.services.interview_agent_service import InterviewAgentService
from app.services.session_context_cache import SessionContextCache

router = APIRouter(prefix="/interview-sessions")


@router.post("/{session_id}/turns/start", response_model=TurnResponse, summary="生成首个面试问题")
async def start_turn(session_id: int, user: CurrentUser, session: DbSession) -> TurnResponse:
    """Ask the LLM for the opening question of an in-progress session."""
    return await InterviewAgentService(session, SessionContextCache()).start(session_id, user.id)


@router.post(
    "/{session_id}/turns/answer", response_model=TurnResponse, summary="提交回答并获取下一问"
)
async def answer_turn(
    session_id: int,
    payload: AnswerRequest,
    user: CurrentUser,
    session: DbSession,
) -> TurnResponse:
    """Append a candidate answer and return the next interviewer turn."""
    return await InterviewAgentService(session, SessionContextCache()).answer(
        session_id, user.id, payload
    )


@router.get("/{session_id}/context", response_model=ContextRead, summary="查看面试上下文窗口")
async def get_context(session_id: int, user: CurrentUser, session: DbSession) -> ContextRead:
    """Return the database-authoritative context snapshot."""
    snapshot = await InterviewAgentService(session).context_snapshot(session_id, user.id)
    return ContextRead.model_validate(snapshot)


@router.get("/{session_id}/cached-context", summary="查看 Redis 中的上下文快照")
async def get_cached_context(
    session_id: int, user: CurrentUser, session: DbSession
) -> dict[str, object]:
    """Compare the authoritative snapshot with the best-effort Redis copy."""
    service = InterviewAgentService(session)
    return {
        "session_id": session_id,
        "db_context": await service.context_snapshot(session_id, user.id),
        "cached_context": await SessionContextCache().get_snapshot(session_id),
    }


@router.get(
    "/{session_id}/turns",
    response_model=list[InterviewTurnRead],
    summary="查询提问决策审计记录",
)
async def list_turns(
    session_id: int, user: CurrentUser, session: DbSession
) -> list[InterviewTurnRead]:
    """Return the ordered audit trail of LLM decisions and service overrides."""
    rows = await InterviewAgentService(session).list_turns(session_id, user.id)
    return [InterviewTurnRead.model_validate(row) for row in rows]
