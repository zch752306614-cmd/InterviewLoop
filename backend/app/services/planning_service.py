"""Resume structuring and interview plan generation (fifth-stage M5).

链路：标准岗位 + 结构化简历 → 渲染版本化 Prompt → 免费 LLM 链 → Pydantic 校验 → 落库。
LLM 只负责「生成内容」，归属、状态、数量、进度等确定性约束全部留在 service。
"""

import json

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import InvalidStateError, NotFoundError
from app.core.es_client import get_es_client
from app.core.llm.client import LLMResult, Message
from app.core.llm.structured import complete_structured_business
from app.models.interview_plan import InterviewPlan, InterviewPlanItem
from app.models.job_catalog import JobCatalog
from app.models.resume_profile import ResumeProfile
from app.rag.retriever import QuestionRetriever
from app.schemas.planning import (
    PlanDraft,
    PlanItemStatus,
    ResumeProfileData,
)
from app.services.interview_session_service import InterviewSessionService
from app.services.prompt_service import PromptTemplateService
from app.services.resume_service import ResumeService

RESUME_EXTRACT_PROMPT = "resume_extract"
PLAN_GENERATE_PROMPT = "plan_generate"
_MAX_PLAN_ITEMS = 30


async def _structured[T: BaseModel](
    messages: list[Message], schema: type[T], *, max_tokens: int
) -> tuple[T, LLMResult]:
    """Call the shared structured LLM layer (kept as a seam for tests)."""
    return await complete_structured_business(messages, schema, max_tokens=max_tokens)


async def retrieve_reference_block(
    position_name: str,
    capability_domain: str,
    profile_json: dict[str, object],
    category: str | None = None,
) -> str:
    """Return the soft-reference prompt block (seam; retrieval degrades to empty)."""
    result = await QuestionRetriever(get_es_client()).retrieve(
        position_name, capability_domain, profile_json, category=category
    )
    return result.prompt_block


class ResumeProfileService:
    """Extract and cache the structured view of an owned resume."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def get(self, resume_id: int, user_id: int) -> ResumeProfile | None:
        """Return the cached profile after verifying resume ownership."""
        await ResumeService(self._session).get_owned_or_404(resume_id, user_id)
        result = await self._session.execute(
            select(ResumeProfile).where(ResumeProfile.resume_id == resume_id)
        )
        return result.scalar_one_or_none()

    async def extract(self, resume_id: int, user_id: int, *, force: bool = False) -> ResumeProfile:
        """Extract (or reuse) the structured profile for an owned resume."""
        resume = await ResumeService(self._session).get_owned_or_404(resume_id, user_id)
        existing = (
            await self._session.execute(
                select(ResumeProfile).where(ResumeProfile.resume_id == resume_id)
            )
        ).scalar_one_or_none()
        if existing is not None and not force:
            return existing

        template = await PromptTemplateService(self._session).get_active(RESUME_EXTRACT_PROMPT)
        messages = PromptTemplateService(self._session).build_messages(
            template, {"RESUME_TEXT": resume.raw_text}
        )
        profile, result = await _structured(messages, ResumeProfileData, max_tokens=900)
        entity = existing or ResumeProfile(resume_id=resume_id)
        entity.profile_json = profile.model_dump()
        entity.provider = result.provider
        entity.model = result.model
        entity.latency_ms = int(result.latency_ms)
        entity.prompt_code = template.code
        entity.status = "ready"
        entity.error_message = ""
        if existing is None:
            self._session.add(entity)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(entity)
        return entity


class InterviewPlanService:
    """Generate, read and advance the plan of an owned interview session."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def get(
        self, session_id: int, user_id: int
    ) -> tuple[InterviewPlan, list[InterviewPlanItem]]:
        """Return the plan with ordered items, or 404 when not generated yet."""
        await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        plan = (
            await self._session.execute(
                select(InterviewPlan).where(InterviewPlan.session_id == session_id)
            )
        ).scalar_one_or_none()
        if plan is None:
            raise NotFoundError("该会话尚未生成面试计划")
        items = list(
            (
                await self._session.execute(
                    select(InterviewPlanItem)
                    .where(InterviewPlanItem.plan_id == plan.id)
                    .order_by(InterviewPlanItem.seq)
                )
            )
            .scalars()
            .all()
        )
        return plan, items

    async def generate(
        self, session_id: int, user_id: int
    ) -> tuple[InterviewPlan, list[InterviewPlanItem]]:
        """Generate or regenerate a plan grounded in the resume and catalog position."""
        entity = await InterviewSessionService(self._session).get_owned_or_404(session_id, user_id)
        if entity.status in ("completed", "cancelled"):
            raise InvalidStateError("已结束的会话不能生成面试计划")

        profile = await ResumeProfileService(self._session).extract(entity.resume_id, user_id)
        catalog = await self._session.get(JobCatalog, entity.catalog_id)
        if catalog is None or catalog.status != "active":
            raise InvalidStateError("会话关联的标准岗位已失效")

        template = await PromptTemplateService(self._session).get_active(PLAN_GENERATE_PROMPT)
        count = min(max(entity.planned_question_count, 1), _MAX_PLAN_ITEMS)
        values = {
            "POSITION_NAME": catalog.name,
            "CATEGORY_L1": catalog.category_l1,
            "CATEGORY_L2": catalog.category_l2,
            "CAPABILITY_DOMAIN": "、".join(catalog.tech_stack),
            "PROFILE_JSON": json.dumps(profile.profile_json, ensure_ascii=False),
            "REFERENCE_QUESTIONS": await retrieve_reference_block(
                catalog.name,
                "、".join(catalog.tech_stack),
                profile.profile_json,
                category=catalog.category_l1,
            ),
            "QUESTION_COUNT": str(count),
        }
        messages = PromptTemplateService(self._session).build_messages(template, values)
        draft, result = await _structured(messages, PlanDraft, max_tokens=1800)

        plan = (
            await self._session.execute(
                select(InterviewPlan).where(InterviewPlan.session_id == session_id)
            )
        ).scalar_one_or_none()
        if plan is None:
            plan = InterviewPlan(session_id=session_id)
            self._session.add(plan)
        else:
            await self._session.execute(
                delete(InterviewPlanItem).where(InterviewPlanItem.plan_id == plan.id)
            )
        plan.resume_id = entity.resume_id
        plan.catalog_id = entity.catalog_id
        plan.prompt_code = template.code
        plan.provider = result.provider
        plan.model = result.model
        plan.summary = draft.summary
        plan.status = "active"
        await self._session.flush()

        items = [
            InterviewPlanItem(
                plan_id=plan.id,
                seq=index,
                dimension=item.dimension,
                target_question=item.target_question,
                skill_tags=item.skill_tags,
                status="pending",
            )
            for index, item in enumerate(draft.items[:count], start=1)
        ]
        self._session.add_all(items)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(plan)
        for item in items:
            await self._session.refresh(item)
        return plan, items

    async def update_item_status(
        self, session_id: int, item_id: int, status: PlanItemStatus, user_id: int
    ) -> InterviewPlanItem:
        """Advance one plan item, enforcing session ownership and plan binding."""
        plan, _ = await self.get(session_id, user_id)
        item = await self._session.get(InterviewPlanItem, item_id)
        if item is None or item.plan_id != plan.id:
            raise NotFoundError("面试计划项不存在")
        item.status = status
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(item)
        return item
