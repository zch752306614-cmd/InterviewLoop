"""Bounded context assembly for one interview session.

Java 类比：等价于「上下文窗口 = 固定大小的滑动窗口 + 摘要投影」，
把简历画像、计划进度、最近对话历史裁剪到字符预算内，避免长会话把 LLM 输入撑爆。
数据库始终是权威来源；Redis 只做旁路快照，不参与上下文计算。
"""

import json
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import InvalidStateError
from app.models.interview_message import InterviewMessage
from app.models.interview_turn import InterviewTurn
from app.models.job_catalog import JobCatalog
from app.services.interview_session_service import InterviewSessionService
from app.services.planning_service import InterviewPlanService, ResumeProfileService

_ROLE_LABELS = {"interviewer": "面试官", "candidate": "候选人", "system": "系统"}
_DONE_STATUSES = frozenset({"done", "skipped"})
_TURN_SCAN_LIMIT = 30


@dataclass(frozen=True, slots=True)
class PlanItemSnapshot:
    """Immutable view of one plan item used inside the context window."""

    id: int
    seq: int
    dimension: str
    target_question: str
    status: str


@dataclass(frozen=True, slots=True)
class InterviewContext:
    """Everything the LLM needs for one questioning decision."""

    session_id: int
    position_name: str
    category_l1: str
    capability_domain: str
    profile_json: str
    items: tuple[PlanItemSnapshot, ...]
    current_item: PlanItemSnapshot | None
    history: str
    history_count: int
    history_total: int
    followup_depth: int
    max_followup_depth: int

    @property
    def question_count(self) -> int:
        """Number of dimensions in the plan."""
        return len(self.items)

    @property
    def done_count(self) -> int:
        """Number of dimensions already covered or skipped."""
        return sum(item.status in _DONE_STATUSES for item in self.items)

    @property
    def plan_progress(self) -> str:
        """Human-readable progress block for the prompt."""
        if not self.items:
            return "（计划无考察项）"
        return "\n".join(
            f"- [{item.status}] {item.seq}. {item.dimension}｜目标问题：{item.target_question}"
            for item in self.items
        )

    def snapshot(self) -> dict[str, object]:
        """Return the observable, JSON-serializable context summary."""
        return {
            "session_id": self.session_id,
            "position_name": self.position_name,
            "category_l1": self.category_l1,
            "current_item_id": self.current_item.id if self.current_item else None,
            "current_dimension": self.current_item.dimension if self.current_item else "",
            "question_count": self.question_count,
            "done_count": self.done_count,
            "history_count": self.history_count,
            "history_total": self.history_total,
            "followup_depth": self.followup_depth,
            "max_followup_depth": self.max_followup_depth,
            "plan_progress": self.plan_progress,
        }


def _render_history(messages: list[InterviewMessage], budget: int) -> tuple[str, int]:
    """Clip the newest messages into a character-bounded transcript."""
    kept: list[str] = []
    used = 0
    for message in messages:
        role = _ROLE_LABELS.get(message.role, message.role)
        line = f"[第{message.round_no}轮][{role}] {message.content}"
        used += len(line) + 1
        if used > budget:
            break
        kept.append(line)
    if not kept:
        return "（暂无对话）", 0
    return "\n".join(reversed(kept)), len(kept)


class InterviewContextBuilder:
    """Build a bounded context from the authoritative database state."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def build(self, session_id: int, user_id: int) -> InterviewContext:
        """Assemble the context, enforcing ownership and plan readiness."""
        entity = await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        _, items = await InterviewPlanService(self._session).get(session_id, user_id)
        profile = await ResumeProfileService(self._session).get(entity.resume_id, user_id)
        if profile is None:
            raise InvalidStateError("结构化简历未就绪，请先生成面试计划")
        catalog = await self._session.get(JobCatalog, entity.catalog_id)
        if catalog is None:
            raise InvalidStateError("会话关联的标准岗位已失效")

        limit = max(settings.interview_context_max_messages, 1)
        recent = list(
            (
                await self._session.execute(
                    select(InterviewMessage)
                    .where(InterviewMessage.session_id == session_id)
                    .order_by(InterviewMessage.id.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        history, history_count = _render_history(recent, settings.interview_context_max_chars)
        history_total = int(
            await self._session.scalar(
                select(func.count())
                .select_from(InterviewMessage)
                .where(InterviewMessage.session_id == session_id)
            )
            or 0
        )

        snapshots = tuple(
            PlanItemSnapshot(
                id=item.id,
                seq=item.seq,
                dimension=item.dimension,
                target_question=item.target_question,
                status=item.status,
            )
            for item in items
        )
        current = next((item for item in snapshots if item.status == "pending"), None)
        return InterviewContext(
            session_id=session_id,
            position_name=catalog.name,
            category_l1=catalog.category_l1,
            capability_domain="、".join(catalog.tech_stack),
            profile_json=_compact_profile(profile.profile_json),
            items=snapshots,
            current_item=current,
            history=history,
            history_count=history_count,
            history_total=history_total,
            followup_depth=await self._followup_depth(session_id),
            max_followup_depth=settings.interview_max_followup_depth,
        )

    async def _followup_depth(self, session_id: int) -> int:
        """Count consecutive follow-up decisions from the audit trail."""
        rows = list(
            (
                await self._session.execute(
                    select(InterviewTurn)
                    .where(InterviewTurn.session_id == session_id)
                    .order_by(InterviewTurn.id.desc())
                    .limit(_TURN_SCAN_LIMIT)
                )
            )
            .scalars()
            .all()
        )
        depth = 0
        for row in rows:
            if row.decision != "followup":
                break
            depth += 1
        return depth


def _compact_profile(profile_json: dict[str, object]) -> str:
    """Serialize the structured resume with a stable, compact JSON representation."""
    return json.dumps(profile_json, ensure_ascii=False, separators=(",", ":"))
