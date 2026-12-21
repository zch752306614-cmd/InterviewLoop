"""Interview evaluation generation and readback (fifth-stage M7a).

链路：已完成会话 + 结构化简历 + 计划维度 + 对话历史 → 版本化 Prompt → 结构化 LLM
→ Pydantic 校验 → 逐维度落库。LLM 只负责评分与文字；维度归属、总分、枚举、状态
约束全部是 service 的确定性裁决，失败整体回滚。
"""

import json

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import InvalidStateError, NotFoundError
from app.core.llm.client import LLMResult, Message
from app.core.llm.structured import complete_structured_business
from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.models.interview_message import InterviewMessage
from app.models.job_catalog import JobCatalog
from app.schemas.evaluation import EvaluationDraft
from app.services.interview_session_service import InterviewSessionService
from app.services.planning_service import InterviewPlanService, ResumeProfileService
from app.services.prompt_service import PromptTemplateService

EVALUATION_PROMPT = "interview_evaluate"
_ROLE_LABELS = {"interviewer": "面试官", "candidate": "候选人", "system": "系统"}
_HISTORY_SCAN_LIMIT = 200
_NEUTRAL_SCORE = 3


async def _structured[T: BaseModel](
    messages: list[Message], schema: type[T], *, max_tokens: int
) -> tuple[T, LLMResult]:
    """Call the shared structured LLM layer (kept as a seam for tests)."""
    return await complete_structured_business(messages, schema, max_tokens=max_tokens)


class InterviewEvaluationService:
    """Generate and read the evaluation of an owned, finished interview session."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def get(
        self, session_id: int, user_id: int
    ) -> tuple[InterviewEvaluation, list[InterviewEvaluationItem]]:
        """Return the evaluation with ordered items, or 404 when not generated yet."""
        await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        evaluation = (
            await self._session.execute(
                select(InterviewEvaluation).where(InterviewEvaluation.session_id == session_id)
            )
        ).scalar_one_or_none()
        if evaluation is None:
            raise NotFoundError("该会话尚未生成评估报告")
        items = list(
            (
                await self._session.execute(
                    select(InterviewEvaluationItem)
                    .where(InterviewEvaluationItem.evaluation_id == evaluation.id)
                    .order_by(InterviewEvaluationItem.seq)
                )
            )
            .scalars()
            .all()
        )
        return evaluation, items

    async def generate(
        self, session_id: int, user_id: int
    ) -> tuple[InterviewEvaluation, list[InterviewEvaluationItem]]:
        """Generate or regenerate an evaluation grounded in the finished transcript."""
        entity = await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        if entity.status != "completed":
            raise InvalidStateError("仅已完成的会话可以生成评估报告")

        _, plan_items = await InterviewPlanService(self._session).get(session_id, user_id)
        answered = int(
            await self._session.scalar(
                select(func.count())
                .select_from(InterviewMessage)
                .where(
                    InterviewMessage.session_id == session_id,
                    InterviewMessage.role == "candidate",
                )
            )
            or 0
        )
        if answered == 0:
            raise InvalidStateError("会话没有候选人回答，无法生成评估报告")

        profile = await ResumeProfileService(self._session).get(entity.resume_id, user_id)
        if profile is None:
            raise InvalidStateError("结构化简历未就绪，请先生成面试计划")
        catalog = await self._session.get(JobCatalog, entity.catalog_id)
        if catalog is None or catalog.status != "active":
            raise InvalidStateError("会话关联的标准岗位已失效")

        template = await PromptTemplateService(self._session).get_active(EVALUATION_PROMPT)
        dimensions = "\n".join(
            f"{item.seq}. {item.dimension}｜目标问题：{item.target_question}" for item in plan_items
        )
        values = {
            "POSITION_NAME": catalog.name,
            "CATEGORY_L1": catalog.category_l1,
            "CATEGORY_L2": catalog.category_l2,
            "CAPABILITY_DOMAIN": "、".join(catalog.tech_stack),
            "PROFILE_JSON": json.dumps(
                profile.profile_json, ensure_ascii=False, separators=(",", ":")
            ),
            "PLAN_DIMENSIONS": dimensions,
            "DIMENSION_COUNT": str(len(plan_items)),
            "HISTORY": await self._render_history(session_id),
        }
        messages = PromptTemplateService(self._session).build_messages(template, values)
        draft, result = await _structured(messages, EvaluationDraft, max_tokens=1800)

        # 维度以计划为准：LLM 漏项补中性分，多项截断，避免改维度名导致对不上
        items = []
        for seq, plan_item in enumerate(plan_items, start=1):
            proposed = draft.items[seq - 1] if seq - 1 < len(draft.items) else None
            items.append(
                InterviewEvaluationItem(
                    seq=seq,
                    dimension=plan_item.dimension,
                    score=proposed.score if proposed else _NEUTRAL_SCORE,
                    evidence=proposed.evidence if proposed else "",
                    comment=proposed.comment if proposed else "未获得充分证据，按中性分处理。",
                )
            )

        evaluation = (
            await self._session.execute(
                select(InterviewEvaluation).where(InterviewEvaluation.session_id == session_id)
            )
        ).scalar_one_or_none()
        if evaluation is None:
            evaluation = InterviewEvaluation(session_id=session_id)
            self._session.add(evaluation)
        else:
            await self._session.execute(
                delete(InterviewEvaluationItem).where(
                    InterviewEvaluationItem.evaluation_id == evaluation.id
                )
            )
        evaluation.resume_id = entity.resume_id
        evaluation.catalog_id = entity.catalog_id
        evaluation.prompt_code = template.code
        evaluation.provider = result.provider
        evaluation.model = result.model
        evaluation.latency_ms = int(result.latency_ms)
        evaluation.overall_score = round(sum(item.score for item in items) / len(items), 2)
        evaluation.recommendation = draft.recommendation
        evaluation.summary = draft.summary
        evaluation.strengths = draft.strengths
        evaluation.risks = draft.risks
        evaluation.status = "active"
        await self._session.flush()

        for item in items:
            item.evaluation_id = evaluation.id
        self._session.add_all(items)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(evaluation)
        for item in items:
            await self._session.refresh(item)
        return evaluation, items

    async def _render_history(self, session_id: int) -> str:
        """Render the newest transcript lines within the evaluation char budget."""
        recent = list(
            (
                await self._session.execute(
                    select(InterviewMessage)
                    .where(InterviewMessage.session_id == session_id)
                    .order_by(InterviewMessage.id.desc())
                    .limit(_HISTORY_SCAN_LIMIT)
                )
            )
            .scalars()
            .all()
        )
        budget = max(settings.evaluation_max_history_chars, 1)
        kept: list[str] = []
        used = 0
        for message in recent:
            role = _ROLE_LABELS.get(message.role, message.role)
            line = f"[第{message.round_no}轮][{role}] {message.content}"
            used += len(line) + 1
            if used > budget:
                break
            kept.append(line)
        if not kept:
            return "（暂无对话）"
        return "\n".join(reversed(kept))
