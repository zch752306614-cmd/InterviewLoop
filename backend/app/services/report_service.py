"""Evaluate-report aggregation and Markdown rendering (sixth-stage M9a).

报告只读拼接权威数据：评估报告来自 M7a 落库结果，逐轮依据来自对话与提问决策审计，
参考题命中复用 RAG 预览口径；检索异常按软参考语义降级，不阻断报告与导出。
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.models.interview_message import InterviewMessage
from app.models.interview_session import InterviewSession
from app.models.interview_turn import InterviewTurn
from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.schemas.evaluation import evaluation_to_read
from app.schemas.rag import ReferencePreviewRead
from app.schemas.report import (
    CandidateEvaluationItemRead,
    CandidateEvaluationRead,
    CandidateReportRead,
    CandidateReportRoundRead,
    EvaluationReportRead,
    ReportRoundRead,
)
from app.services.evaluation_service import InterviewEvaluationService
from app.services.rag_service import RagPreviewService

_RECOMMENDATION_LABELS = {
    "strong_hire": "强烈推荐",
    "hire": "推荐",
    "hold": "待定",
    "no_hire": "不推荐",
}
_ROLE_LABELS = {"interviewer": "面试官", "candidate": "候选人", "system": "系统"}
_DECISION_LABELS = {"main": "主问题", "followup": "智能追问", "finish": "结束"}


def _cell(value: str) -> str:
    """Escape Markdown table cell content so user text cannot break columns."""
    return value.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ")


def _datetime_text(value: datetime | None) -> str:
    """Format a datetime snapshot, or a dash when absent."""
    return value.strftime("%Y-%m-%d %H:%M:%S") if value is not None else "-"


def render_report_markdown(report: EvaluationReportRead) -> str:
    """Render a self-contained Markdown report for download or archiving."""
    evaluation = report.evaluation
    recommendation = _RECOMMENDATION_LABELS.get(
        evaluation.recommendation, evaluation.recommendation
    )
    lines = [
        f"# 面试评估报告 · {report.title}",
        "",
        f"- 会话 ID：{report.session_id}",
        f"- 面试岗位：{report.position_name}（{report.category_l1} / {report.category_l2}）",
        f"- 能力域：{'、'.join(report.capability_domain) or '-'}",
        f"- 简历：{report.resume_title}",
        f"- 会话状态：{report.status}",
        f"- 创建时间：{_datetime_text(report.created_at)}｜"
        f"结束时间：{_datetime_text(report.ended_at)}",
        "",
        f"**总分：{evaluation.overall_score:.2f} / 5｜推荐等级：{recommendation}**",
        "",
        "## 总体评价",
        "",
        evaluation.summary or "（无摘要）",
        "",
        "## 维度评分与证据",
        "",
        "| # | 维度 | 分数 | 评语 | 证据 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in evaluation.items:
        lines.append(
            f"| {item.seq} | {_cell(item.dimension)} | {item.score}/5 | "
            f"{_cell(item.comment)} | {_cell(item.evidence)} |"
        )

    lines.extend(["", "## 优势与待提升", "", "### 优势", ""])
    lines.extend(f"- {line}" for line in evaluation.strengths)
    if not evaluation.strengths:
        lines.append("- （无）")
    lines.extend(["", "### 待提升", ""])
    lines.extend(f"- {line}" for line in evaluation.risks)
    if not evaluation.risks:
        lines.append("- （无）")

    lines.extend(["", "## 逐轮对话与决策依据", ""])
    for rnd in report.rounds:
        label = _DECISION_LABELS.get(rnd.decision or "", rnd.decision or "未记录")
        lines.extend(
            [
                f"### 第 {rnd.round_no} 轮 · {label}"
                + (f"（追问深度 {rnd.followup_depth}）" if rnd.followup_depth else ""),
                "",
                f"- 面试官：{rnd.question or '（无）'}",
                f"- 候选人：{rnd.answer or '（无）'}",
            ]
        )
        if rnd.reason:
            lines.append(f"- 决策理由：{rnd.reason}")
        if rnd.answer_assessment:
            lines.append(f"- 回答评价：{rnd.answer_assessment}")
        if rnd.provider:
            lines.append(f"- 调用：{rnd.provider} · {rnd.latency_ms} ms")
        lines.append("")
    if not report.rounds:
        lines.append("（暂无对话记录）")
        lines.append("")

    lines.extend(["## 参考题命中", ""])
    if report.reference_degraded:
        lines.append("> 检索暂不可用，本次报告未包含参考题命中。")
    else:
        status = "语义召回 + 重排" if report.reference_reranked else "语义召回"
        lines.extend(
            [
                f"> {status}，仅供出题参考，不强制照抄。",
                "",
                "| 题号 | 行业 | 难度 | 分数 | 题目 |",
                "| --- | --- | --- | --- | --- |",
            ]
        )
        for question in report.reference_questions:
            lines.append(
                f"| {question.question_id} | {_cell(question.category)} | "
                f"{_cell(question.difficulty)} | {question.score:.4f} | "
                f"{_cell(question.question_text)} |"
            )
        if not report.reference_questions:
            lines.append("| - | - | - | - | （无命中） |")

    lines.extend(
        [
            "",
            "---",
            f"评估生成：{evaluation.provider} · {evaluation.model} · "
            f"{evaluation.latency_ms} ms · 模板 {evaluation.prompt_code} · "
            f"{_datetime_text(evaluation.created_at)}",
            "",
        ]
    )
    return "\n".join(lines)


def render_candidate_report_markdown(report: CandidateReportRead) -> str:
    """Render the candidate-facing feedback report without interviewer internals."""
    evaluation = report.evaluation
    lines = [
        f"# 面试反馈报告 · {report.title}",
        "",
        f"- 面试岗位：{report.position_name}（{report.category_l1} / {report.category_l2}）",
        f"- 能力域：{'、'.join(report.capability_domain) or '-'}",
        f"- 简历：{report.resume_title}",
        f"- 会话状态：{report.status}",
        f"- 创建时间：{_datetime_text(report.created_at)}｜"
        f"结束时间：{_datetime_text(report.ended_at)}",
        "",
        f"**综合评分：{evaluation.overall_score:.2f} / 5**",
        "",
        "## 总体评价",
        "",
        evaluation.summary or "（无总体评价）",
        "",
        "## 维度评分与评语",
        "",
        "| # | 维度 | 分数 | 评语 | 证据 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in evaluation.items:
        lines.append(
            f"| {item.seq} | {_cell(item.dimension)} | {item.score}/5 | "
            f"{_cell(item.comment)} | {_cell(item.evidence)} |"
        )

    lines.extend(["", "## 优势与待提升", "", "### 优势", ""])
    lines.extend(f"- {line}" for line in evaluation.strengths)
    if not evaluation.strengths:
        lines.append("- （无）")
    lines.extend(["", "### 待提升", ""])
    lines.extend(f"- {line}" for line in evaluation.risks)
    if not evaluation.risks:
        lines.append("- （无）")

    lines.extend(["", "## 逐轮问答", ""])
    for rnd in report.rounds:
        lines.extend(
            [
                f"### 第 {rnd.round_no} 轮",
                "",
                f"- 面试官：{rnd.question or '（无）'}",
                f"- 候选人：{rnd.answer or '（无）'}",
            ]
        )
        if rnd.answer_assessment:
            lines.append(f"- 回答反馈：{rnd.answer_assessment}")
        lines.append("")
    if not report.rounds:
        lines.append("（暂无对话记录）")
        lines.append("")
    return "\n".join(lines)


@dataclass(frozen=True, slots=True)
class _ReportContext:
    """Shared authoritative records assembled once for both report views."""

    evaluation: InterviewEvaluation
    items: list[InterviewEvaluationItem]
    entity: InterviewSession
    catalog: JobCatalog | None
    resume: Resume | None
    rounds: list[ReportRoundRead]


class EvaluationReportService:
    """Assemble a complete, user-owned evaluation report from authoritative tables."""

    def __init__(
        self,
        session: AsyncSession,
        *,
        reference_provider: Callable[[], Awaitable[ReferencePreviewRead]] | None = None,
    ) -> None:
        """Bind to one request-scoped session, with an optional reference seam for tests."""
        self._session = session
        self._reference_provider = reference_provider

    async def _collect(self, session_id: int, user_id: int) -> _ReportContext:
        """Load authoritative records once after the ownership guard."""
        evaluation, items = await InterviewEvaluationService(self._session).get(session_id, user_id)
        entity = await self._session.get(InterviewSession, evaluation.session_id)
        if entity is None:
            raise ValueError("评估关联的会话不存在")
        catalog = await self._session.get(JobCatalog, evaluation.catalog_id)
        resume = await self._session.get(Resume, evaluation.resume_id)
        rounds = await self._collect_rounds(session_id)
        return _ReportContext(
            evaluation=evaluation,
            items=items,
            entity=entity,
            catalog=catalog,
            resume=resume,
            rounds=rounds,
        )

    async def build(self, session_id: int, user_id: int) -> EvaluationReportRead:
        """Return the interviewer report for a generated evaluation."""
        ctx = await self._collect(session_id, user_id)
        references = await self._collect_references(session_id, user_id)
        return EvaluationReportRead(
            session_id=session_id,
            candidate_key=ctx.entity.candidate_key,
            title=ctx.entity.title,
            status=ctx.entity.status,
            created_at=ctx.evaluation.created_at,
            ended_at=ctx.entity.ended_at,
            position_name=ctx.catalog.name if ctx.catalog else "（岗位已失效）",
            category_l1=ctx.catalog.category_l1 if ctx.catalog else "",
            category_l2=ctx.catalog.category_l2 if ctx.catalog else "",
            capability_domain=list(ctx.catalog.tech_stack) if ctx.catalog else [],
            resume_title=ctx.resume.title if ctx.resume else f"简历 #{ctx.evaluation.resume_id}",
            evaluation=evaluation_to_read(ctx.evaluation, ctx.items),
            rounds=ctx.rounds,
            reference_questions=references.questions,
            reference_degraded=references.degraded,
            reference_reranked=references.reranked,
        )

    async def build_candidate(self, session_id: int, user_id: int) -> CandidateReportRead:
        """Return the candidate-facing report without interviewer-only fields."""
        ctx = await self._collect(session_id, user_id)
        return CandidateReportRead(
            session_id=session_id,
            title=ctx.entity.title,
            status=ctx.entity.status,
            created_at=ctx.evaluation.created_at,
            ended_at=ctx.entity.ended_at,
            position_name=ctx.catalog.name if ctx.catalog else "（岗位已失效）",
            category_l1=ctx.catalog.category_l1 if ctx.catalog else "",
            category_l2=ctx.catalog.category_l2 if ctx.catalog else "",
            capability_domain=list(ctx.catalog.tech_stack) if ctx.catalog else [],
            resume_title=ctx.resume.title if ctx.resume else f"简历 #{ctx.evaluation.resume_id}",
            evaluation=CandidateEvaluationRead(
                overall_score=ctx.evaluation.overall_score,
                summary=ctx.evaluation.summary,
                strengths=list(ctx.evaluation.strengths),
                risks=list(ctx.evaluation.risks),
                items=[
                    CandidateEvaluationItemRead(
                        seq=item.seq,
                        dimension=item.dimension,
                        score=item.score,
                        evidence=item.evidence,
                        comment=item.comment,
                    )
                    for item in ctx.items
                ],
            ),
            rounds=[
                CandidateReportRoundRead(
                    round_no=rnd.round_no,
                    question=rnd.question,
                    answer=rnd.answer,
                    answer_assessment=rnd.answer_assessment,
                )
                for rnd in ctx.rounds
            ],
        )

    async def _collect_rounds(self, session_id: int) -> list[ReportRoundRead]:
        """Pair each interviewer question with the candidate answer that follows it.

        数据库 round_no 是逐条消息递增的序号（提问与回答各占一号），报告按「问答对」
        重新编号，便于一页复核每道题的依据与决策。
        """
        messages = list(
            (
                await self._session.execute(
                    select(InterviewMessage)
                    .where(InterviewMessage.session_id == session_id)
                    .order_by(InterviewMessage.id)
                )
            )
            .scalars()
            .all()
        )
        turns = list(
            (
                await self._session.execute(
                    select(InterviewTurn)
                    .where(InterviewTurn.session_id == session_id)
                    .order_by(InterviewTurn.id)
                )
            )
            .scalars()
            .all()
        )
        rounds: list[ReportRoundRead] = []
        by_message: dict[int, int] = {}
        by_message_round: dict[int, int] = {}

        for message in messages:
            if message.role == "interviewer":
                entry = ReportRoundRead(round_no=len(rounds) + 1, question=message.content)
                rounds.append(entry)
                by_message[message.id] = entry.round_no
                by_message_round[message.round_no] = entry.round_no
            elif message.role == "candidate":
                if not rounds:
                    rounds.append(ReportRoundRead(round_no=1))
                entry = rounds[-1]
                line = message.content
                entry.answer = f"{entry.answer}\n{line}".strip() if entry.answer else line
            else:
                label = _ROLE_LABELS.get(message.role, message.role)
                if not rounds:
                    rounds.append(ReportRoundRead(round_no=1))
                entry = rounds[-1]
                line = f"[{label}] {message.content}"
                entry.question = f"{entry.question}\n{line}".strip() if entry.question else line

        for turn in turns:
            target = (
                by_message.get(turn.message_id)
                if turn.message_id is not None
                else by_message_round.get(turn.round_no)
            )
            if target is None:
                continue  # finish 决策没有对应提问消息，不产生独立问答轮次
            entry = rounds[target - 1]
            entry.decision = turn.decision
            entry.question_type = turn.question_type
            entry.followup_depth = max(entry.followup_depth, turn.followup_depth)
            if turn.reason:
                entry.reason = (
                    f"{entry.reason}\n{turn.reason}".strip() if entry.reason else turn.reason
                )
            if turn.answer_assessment:
                entry.answer_assessment = (
                    f"{entry.answer_assessment}\n{turn.answer_assessment}".strip()
                    if entry.answer_assessment
                    else turn.answer_assessment
                )
            if turn.provider:
                entry.provider = turn.provider
            entry.latency_ms += turn.latency_ms
        return rounds

    async def _collect_references(self, session_id: int, user_id: int) -> ReferencePreviewRead:
        """Reuse the RAG preview; degrade to empty on any retrieval failure."""
        provider = self._reference_provider or (
            lambda: RagPreviewService(self._session).preview(session_id, user_id)
        )
        try:
            return await provider()
        except Exception:  # 软参考失败不得阻断评估报告
            return ReferencePreviewRead(
                session_id=session_id, degraded=True, reranked=False, questions=[]
            )
