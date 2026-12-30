"""Interview session business logic: ownership, state transitions and history."""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ForbiddenError, InvalidStateError, NotFoundError
from app.models.interview_message import InterviewMessage
from app.models.interview_session import InterviewSession
from app.schemas.session import MessageCreate, SessionCreate, SessionStatus
from app.services.candidate_key import candidate_key_for_resume
from app.services.config_service import InterviewTemplateService
from app.services.resume_service import ResumeService, get_active_catalog_or_422
from app.services.session_cache import SessionStateCache
from app.services.session_state import SessionStateMachine


def utc_naive_now() -> datetime:
    """Return a timezone-naive UTC timestamp for MySQL DATETIME columns."""
    return datetime.now(UTC).replace(tzinfo=None)


class InterviewSessionService:
    """Manage a candidate's interview runs and their conversation history."""

    def __init__(self, session: AsyncSession, cache: SessionStateCache | None = None) -> None:
        """Bind to a session and an optional best-effort status cache."""
        self._session = session
        self._cache = cache

    async def create(self, payload: SessionCreate, user_id: int) -> InterviewSession:
        """Create a session, enforcing the resume and standard position requirements."""
        # 没有简历与标准岗位不允许面试：先校验归属与字典有效性，再落会话
        resume = await ResumeService(self._session).get_owned_or_404(payload.resume_id, user_id)
        await get_active_catalog_or_422(self._session, payload.catalog_id)
        planned = payload.planned_question_count
        if payload.template_id is not None:
            template = await InterviewTemplateService(self._session).get_or_404(payload.template_id)
            planned = planned or template.question_count

        entity = InterviewSession(
            user_id=user_id,
            resume_id=payload.resume_id,
            catalog_id=payload.catalog_id,
            candidate_key=candidate_key_for_resume(resume.raw_text, resume.id),
            template_id=payload.template_id,
            title=payload.title,
            status="created",
            planned_question_count=planned or 10,
            current_round=0,
        )
        self._session.add(entity)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(entity)
        if self._cache is not None:
            await self._cache.set_status(entity.id, entity.status)
        return entity

    async def get_owned_or_404(self, session_id: int, user_id: int) -> InterviewSession:
        """Fetch a session owned by the caller or raise a business error."""
        result = await self._session.execute(
            select(InterviewSession).where(InterviewSession.id == session_id)
        )
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError("面试会话不存在")
        if entity.user_id != user_id:
            raise ForbiddenError("无权访问该面试会话")
        return entity

    async def list_page(
        self, user_id: int, page: int, page_size: int, *, all_users: bool = False
    ) -> tuple[list[InterviewSession], int]:
        """List sessions visible to the caller and the total count."""
        count_stmt = select(func.count()).select_from(InterviewSession)
        stmt = select(InterviewSession)
        if not all_users:
            count_stmt = count_stmt.where(InterviewSession.user_id == user_id)
            stmt = stmt.where(InterviewSession.user_id == user_id)
        total = await self._session.scalar(count_stmt)
        result = await self._session.execute(
            stmt.order_by(InterviewSession.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def transition(
        self, session_id: int, user_id: int, target: SessionStatus
    ) -> InterviewSession:
        """Apply a validated state transition and persist the timestamps."""
        entity = await self.get_owned_or_404(session_id, user_id)
        SessionStateMachine.assert_transition(entity.status, target)
        now = utc_naive_now()
        if target == "in_progress":
            entity.started_at = entity.started_at or now
            entity.paused_at = None
        elif target == "paused":
            entity.paused_at = now
        elif target in ("completed", "cancelled"):
            entity.ended_at = now
        entity.status = target
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(entity)
        if self._cache is not None:
            if target in ("completed", "cancelled"):
                await self._cache.clear(entity.id)
            else:
                await self._cache.set_status(entity.id, entity.status)
        return entity

    async def append_message(
        self, session_id: int, user_id: int, payload: MessageCreate
    ) -> InterviewMessage:
        """Append one utterance while the session is in progress."""
        entity = await self.get_owned_or_404(session_id, user_id)
        if not SessionStateMachine.is_open(entity.status):
            raise InvalidStateError("仅进行中的会话可以追加消息")
        message = InterviewMessage(
            session_id=entity.id,
            round_no=entity.current_round + 1,
            role=payload.role,
            content=payload.content,
        )
        self._session.add(message)
        entity.current_round += 1
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(message)
        return message

    async def list_messages(
        self, session_id: int, user_id: int, page: int, page_size: int
    ) -> tuple[list[InterviewMessage], int]:
        """Return a page of the conversation history."""
        await self.get_owned_or_404(session_id, user_id)
        total = await self._session.scalar(
            select(func.count())
            .select_from(InterviewMessage)
            .where(InterviewMessage.session_id == session_id)
        )
        result = await self._session.execute(
            select(InterviewMessage)
            .where(InterviewMessage.session_id == session_id)
            .order_by(InterviewMessage.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def cached_status(self, session_id: int, user_id: int) -> str | None:
        """Read the best-effort Redis cache for observability, DB remains authoritative."""
        await self.get_owned_or_404(session_id, user_id)
        if self._cache is None:
            return None
        return await self._cache.get_status(session_id)
