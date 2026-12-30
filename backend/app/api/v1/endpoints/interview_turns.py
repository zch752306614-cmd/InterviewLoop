"""Dynamic questioning endpoints: start, answer, SSE stream, context and audit trail."""

import asyncio
import contextlib
import json
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.api.deps import AccessibleSession, AdminUser, DbSession
from app.core.database import get_session_factory
from app.core.errors import AppError
from app.schemas.agent import (
    AnswerRequest,
    ContextRead,
    InterviewTurnRead,
    TurnResponse,
    TurnStreamRequest,
)
from app.services.interview_agent_service import InterviewAgentService
from app.services.session_context_cache import SessionContextCache

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/interview-sessions")


async def _stream_turn_events(
    session_id: int, user_id: int, payload: TurnStreamRequest
) -> AsyncIterator[str]:
    """Yield SSE frames: delta (question preview) → done (authoritative TurnResponse)."""
    queue: asyncio.Queue[tuple[str, str] | None] = asyncio.Queue()

    async def produce() -> None:
        # SSE 响应体的消费晚于 FastAPI yield 依赖退出，这里自管会话覆盖整条流。
        async with get_session_factory()() as session:
            try:
                service = InterviewAgentService(session, SessionContextCache())
                plan = await service.prepare_stream(session_id, user_id, payload)

                async def emit(text: str) -> None:
                    await queue.put(("delta", json.dumps({"text": text}, ensure_ascii=False)))

                response = await service.execute_stream(plan, emit)
                await session.commit()
                await queue.put(("done", response.model_dump_json()))
            except Exception as exc:
                await session.rollback()
                logger.warning("SSE turn stream failed for session %s: %s", session_id, exc)
                message = (
                    exc.message if isinstance(exc, AppError) else "流式出题失败，请重新同步或重试"
                )
                await queue.put(("error", json.dumps({"message": message}, ensure_ascii=False)))
            finally:
                await queue.put(None)

    task = asyncio.create_task(produce())
    try:
        while True:
            item = await queue.get()
            if item is None:
                return
            event, data = item
            yield f"event: {event}\ndata: {data}\n\n"
    finally:
        if not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task


@router.post("/{session_id}/turns/start", response_model=TurnResponse, summary="生成首个面试问题")
async def start_turn(
    session_id: int, accessible: AccessibleSession, session: DbSession
) -> TurnResponse:
    """Ask the LLM for the opening question of an in-progress session."""
    return await InterviewAgentService(session, SessionContextCache()).start(
        session_id, accessible.user_id
    )


@router.post(
    "/{session_id}/turns/answer", response_model=TurnResponse, summary="提交回答并获取下一问"
)
async def answer_turn(
    session_id: int,
    payload: AnswerRequest,
    accessible: AccessibleSession,
    session: DbSession,
) -> TurnResponse:
    """Append a candidate answer and return the next interviewer turn."""
    return await InterviewAgentService(session, SessionContextCache()).answer(
        session_id, accessible.user_id, payload
    )


@router.post("/{session_id}/turns/stream", summary="流式生成首个问题或下一问（SSE）")
async def stream_turn(
    session_id: int,
    payload: TurnStreamRequest,
    accessible: AccessibleSession,
) -> StreamingResponse:
    """Emit question deltas followed by the final authoritative TurnResponse."""
    # 先做只读前置校验，使 401/404/422 仍以标准 HTTP 状态码返回，而非 SSE error 事件。
    async with get_session_factory()() as guard_session:
        await InterviewAgentService(guard_session, SessionContextCache()).validate_stream(
            session_id, accessible.user_id, payload
        )
    return StreamingResponse(
        _stream_turn_events(session_id, accessible.user_id, payload),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/{session_id}/context", response_model=ContextRead, summary="查看面试上下文窗口")
async def get_context(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> ContextRead:
    """Return the database-authoritative context snapshot for interviewers."""
    snapshot = await InterviewAgentService(session).context_snapshot(session_id, accessible.user_id)
    return ContextRead.model_validate(snapshot)


@router.get("/{session_id}/cached-context", summary="查看 Redis 中的上下文快照")
async def get_cached_context(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> dict[str, object]:
    """Compare the authoritative snapshot with the best-effort Redis copy."""
    service = InterviewAgentService(session)
    return {
        "session_id": session_id,
        "db_context": await service.context_snapshot(session_id, accessible.user_id),
        "cached_context": await SessionContextCache().get_snapshot(session_id),
    }


@router.get(
    "/{session_id}/turns",
    response_model=list[InterviewTurnRead],
    summary="查询提问决策审计记录",
)
async def list_turns(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> list[InterviewTurnRead]:
    """Return the ordered audit trail of LLM decisions and service overrides."""
    rows = await InterviewAgentService(session).list_turns(session_id, accessible.user_id)
    return [InterviewTurnRead.model_validate(row) for row in rows]
