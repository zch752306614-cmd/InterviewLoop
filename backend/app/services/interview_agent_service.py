"""M6 agent orchestration: dynamic questioning, follow-up and context management.

链路：候选人回答 → 上下文窗口（简历画像 + 计划进度 + 最近历史）→ 版本化 Prompt
→ 结构化 LLM 决策 → service 裁决（状态、进度、追问上限）→ 一次事务落库。
LLM 只产出「问什么、为什么」，确定性约束全部留在本服务，避免模型把面试推进到非法状态。
"""

import json

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.context_builder import InterviewContext, InterviewContextBuilder
from app.core.errors import InvalidStateError
from app.core.es_client import get_es_client
from app.core.llm.client import LLMResult, Message
from app.core.llm.structured import complete_structured_business
from app.models.interview_message import InterviewMessage
from app.models.interview_plan import InterviewPlanItem
from app.models.interview_session import InterviewSession
from app.models.interview_turn import InterviewTurn
from app.rag.retriever import QuestionRetriever
from app.schemas.agent import AnswerRequest, TurnDraft, TurnResponse, TurnType
from app.schemas.planning import PlanItemStatus
from app.schemas.session import MessageRead, MessageRole
from app.services.interview_session_service import InterviewSessionService
from app.services.prompt_service import PromptTemplateService
from app.services.session_context_cache import SessionContextCache
from app.services.session_state import SessionStateMachine

INTERVIEW_TURN_PROMPT = "interview_turn"
_TURN_MAX_TOKENS = 900


async def _structured[T: BaseModel](
    messages: list[Message], schema: type[T], *, max_tokens: int
) -> tuple[T, LLMResult]:
    """Call the shared structured LLM layer (kept as a seam for tests)."""
    return await complete_structured_business(messages, schema, max_tokens=max_tokens)


async def retrieve_reference_block(context: InterviewContext) -> str:
    """Return the soft-reference prompt block (seam; retrieval degrades to empty)."""
    result = await QuestionRetriever(get_es_client()).retrieve(
        context.position_name,
        context.capability_domain,
        json.loads(context.profile_json),
        category=context.category_l1,
    )
    return result.prompt_block


class InterviewAgentService:
    """Drive one interview session through LLM-decided turns."""

    def __init__(self, session: AsyncSession, cache: SessionContextCache | None = None) -> None:
        """Bind to one request-scoped session and an optional context snapshot cache."""
        self._session = session
        self._builder = InterviewContextBuilder(session)
        self._cache = cache

    async def start(self, session_id: int, user_id: int) -> TurnResponse:
        """Generate the first question for an in-progress session."""
        entity = await self._open_session(session_id, user_id)
        if await self._has_turns(session_id):
            raise InvalidStateError("该会话已开始提问，请使用回答接口继续")
        context = await self._builder.build(session_id, user_id)
        if context.current_item is None:
            raise InvalidStateError("面试计划已无待考察维度")
        draft, result, prompt_code = await self._decide(context)
        return await self._commit(entity, context, draft, result, prompt_code, force_main=True)

    async def answer(self, session_id: int, user_id: int, payload: AnswerRequest) -> TurnResponse:
        """Persist a candidate answer and produce the next interviewer turn."""
        entity = await self._open_session(session_id, user_id)
        await self._builder.build(session_id, user_id)  # 先校验计划与画像就绪，再写入回答
        self._append(entity, "candidate", payload.content)
        await self._session.flush()
        context = await self._builder.build(session_id, user_id)
        if context.current_item is None:
            draft = TurnDraft(question_type="finish", reason="所有考察维度已完成")
            return await self._commit(entity, context, draft, None, "")
        draft, result, prompt_code = await self._decide(context)
        return await self._commit(entity, context, draft, result, prompt_code)

    async def context_snapshot(self, session_id: int, user_id: int) -> dict[str, object]:
        """Return the database-authoritative context-window summary."""
        context = await self._builder.build(session_id, user_id)
        return context.snapshot()

    async def list_turns(self, session_id: int, user_id: int) -> list[InterviewTurn]:
        """Return the audit trail of questioning decisions in order."""
        await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        result = await self._session.execute(
            select(InterviewTurn)
            .where(InterviewTurn.session_id == session_id)
            .order_by(InterviewTurn.id)
        )
        return list(result.scalars().all())

    async def _open_session(self, session_id: int, user_id: int) -> InterviewSession:
        """Resolve an owned session that is currently open for utterances."""
        entity = await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        if not SessionStateMachine.is_open(entity.status):
            raise InvalidStateError("仅进行中的会话可以提问或回答")
        return entity

    async def _has_turns(self, session_id: int) -> bool:
        """Return whether this session already has a questioning decision."""
        count = await self._session.scalar(
            select(func.count())
            .select_from(InterviewTurn)
            .where(InterviewTurn.session_id == session_id)
        )
        return int(count or 0) > 0

    async def _decide(self, context: InterviewContext) -> tuple[TurnDraft, LLMResult, str]:
        """Ask the LLM for the next question using the versioned template."""
        template = await PromptTemplateService(self._session).get_active(INTERVIEW_TURN_PROMPT)
        current = context.current_item
        values = {
            "POSITION_NAME": context.position_name,
            "CAPABILITY_DOMAIN": context.capability_domain,
            "PROFILE_JSON": context.profile_json,
            "REFERENCE_QUESTIONS": await retrieve_reference_block(context),
            "QUESTION_COUNT": str(context.question_count),
            "DONE_COUNT": str(context.done_count),
            "PLAN_PROGRESS": context.plan_progress,
            "CURRENT_DIMENSION": current.dimension if current else "（无待考察维度）",
            "CURRENT_TARGET_QUESTION": current.target_question if current else "（无）",
            "FOLLOWUP_DEPTH": str(context.followup_depth),
            "MAX_FOLLOWUP_DEPTH": str(context.max_followup_depth),
            "HISTORY": context.history,
        }
        messages = PromptTemplateService(self._session).build_messages(template, values)
        draft, result = await _structured(messages, TurnDraft, max_tokens=_TURN_MAX_TOKENS)
        return draft, result, template.code

    @staticmethod
    def _resolve_decision(
        context: InterviewContext, draft: TurnDraft, *, force_main: bool
    ) -> TurnType:
        """Apply deterministic guards on top of the LLM decision."""
        if force_main:
            return "main"
        if context.current_item is None:
            return "finish"
        if (
            draft.question_type == "followup"
            and context.followup_depth >= context.max_followup_depth
        ):
            return "main"
        return draft.question_type

    @staticmethod
    def _resolve_outcome(decision: TurnType, draft: TurnDraft) -> PlanItemStatus:
        """Map a decision to the current plan item's progress."""
        if decision == "finish":
            return "skipped" if draft.plan_item_status == "skipped" else "done"
        if decision == "followup":
            return "pending"
        return draft.plan_item_status

    def _append(
        self, entity: InterviewSession, role: MessageRole, content: str
    ) -> InterviewMessage:
        """Stage one utterance and advance the round counter (commit happens once)."""
        message = InterviewMessage(
            session_id=entity.id,
            round_no=entity.current_round + 1,
            role=role,
            content=content,
        )
        self._session.add(message)
        entity.current_round += 1
        return message

    async def _commit(
        self,
        entity: InterviewSession,
        context: InterviewContext,
        draft: TurnDraft,
        result: LLMResult | None,
        prompt_code: str,
        *,
        force_main: bool = False,
    ) -> TurnResponse:
        """Persist the interview turn, its message and progress in one transaction."""
        decision = self._resolve_decision(context, draft, force_main=force_main)
        question = draft.question.strip()
        message: InterviewMessage | None = None
        if decision != "finish":
            if not question and context.current_item is not None:
                question = context.current_item.target_question
            message = self._append(entity, "interviewer", question)

        # 追问触到上限说明该维度已充分考察，强制推进，避免进度条长期不动
        depth_capped = (
            not force_main
            and draft.question_type == "followup"
            and decision == "main"
            and context.followup_depth >= context.max_followup_depth
        )
        # 首问被强制成主问题，此时还没考察过任何维度，不推进计划进度
        if force_main:
            outcome: PlanItemStatus = "pending"
        elif depth_capped:
            outcome = "done"
        else:
            outcome = self._resolve_outcome(decision, draft)
        if context.current_item is not None and outcome != "pending":
            item = await self._session.get(InterviewPlanItem, context.current_item.id)
            if item is not None and item.status == "pending":
                item.status = outcome

        if message is not None:
            await self._session.flush()  # 先落消息拿 id，审计行与消息在同一事务内
        depth = context.followup_depth + 1 if decision == "followup" else 0
        round_no = message.round_no if message is not None else entity.current_round
        turn = InterviewTurn(
            session_id=entity.id,
            message_id=message.id if message is not None else None,
            plan_item_id=context.current_item.id if context.current_item is not None else None,
            round_no=round_no,
            question_type=draft.question_type,
            decision=decision,
            followup_depth=depth,
            reason=draft.reason,
            answer_assessment=draft.answer_assessment,
            prompt_code=prompt_code,
            provider=result.provider if result is not None else "",
            model=result.model if result is not None else "",
            latency_ms=int(result.latency_ms) if result is not None else 0,
        )
        self._session.add(turn)
        await self._session.flush()
        await self._session.commit()

        fresh = await self._builder.build(entity.id, entity.user_id)
        if self._cache is not None:
            await self._cache.set_snapshot(entity.id, fresh.snapshot())

        return TurnResponse(
            session_id=entity.id,
            round_no=round_no,
            question_type=draft.question_type,
            decision=decision,
            question=question,
            reason=draft.reason,
            answer_assessment=draft.answer_assessment,
            current_item_id=context.current_item.id if context.current_item else None,
            current_dimension=context.current_item.dimension if context.current_item else "",
            followup_depth=depth,
            done_count=fresh.done_count,
            question_count=fresh.question_count,
            finished=decision == "finish",
            prompt_code=prompt_code,
            provider=result.provider if result is not None else "",
            model=result.model if result is not None else "",
            latency_ms=int(result.latency_ms) if result is not None else 0,
            message=MessageRead.model_validate(message) if message is not None else None,
        )
