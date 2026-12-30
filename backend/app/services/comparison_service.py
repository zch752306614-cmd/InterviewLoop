"""Cross-session candidate comparison and Markdown rendering (M9b).

严格按 user_id 隔离，只聚合已完成且已生成评估的会话；维度按名称并集对齐，
某次会话缺失的维度记 None，不强行拉平或补零。
"""

from __future__ import annotations

from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.models.interview_evaluation import InterviewEvaluation, InterviewEvaluationItem
from app.models.interview_session import InterviewSession
from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.schemas.comparison import (
    CandidateComparisonRead,
    ComparisonSessionRead,
    DimensionTrendRead,
)
from app.schemas.evaluation import EvaluationItemRead, Recommendation
from app.services.candidate_key import CandidateIdentity, candidate_identity

_RECOMMENDATION_LABELS = {
    "strong_hire": "强烈推荐",
    "hire": "推荐",
    "hold": "待定",
    "no_hire": "不推荐",
}


def _cell(value: str) -> str:
    """Escape Markdown table cell content so user text cannot break columns."""
    return value.replace("|", "\\|").replace("\r\n", " ").replace("\n", " ")


def render_comparison_markdown(comparison: CandidateComparisonRead) -> str:
    """Render a self-contained Markdown comparison for download or archiving."""
    name = comparison.candidate_name or "未识别姓名"
    lines = [
        f"# 候选人跨会话对比 · {name}",
        "",
        f"- 候选人标识：`{comparison.candidate_key}`",
        f"- 简历姓名：{name}｜邮箱：{comparison.candidate_email or '-'}｜"
        f"身份口径：{'弱匹配（按简历兜底）' if comparison.weak_match else '简历姓名/邮箱'}",
        f"- 可对比会话数：{comparison.session_count}",
        "",
        "## 会话总览",
        "",
        "| # | 会话 ID | 岗位 | 总分 | 推荐等级 | 结束时间 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for idx, item in enumerate(comparison.sessions, start=1):
        ended = item.ended_at.strftime("%Y-%m-%d %H:%M:%S") if item.ended_at else "-"
        recommendation = _RECOMMENDATION_LABELS.get(item.recommendation, item.recommendation)
        lines.append(
            f"| {idx} | {item.session_id} | {_cell(item.position_name)} | "
            f"{item.overall_score:.2f} | {recommendation} | {ended} |"
        )

    lines.extend(
        [
            "",
            "## 维度趋势",
            "",
            "| 维度 | " + " | ".join(f"#{s.session_id}" for s in comparison.sessions) + " | 变化 |",
            "| --- | " + " | ".join("---" for _ in comparison.sessions) + " | --- |",
        ]
    )
    for dim in comparison.dimensions:
        cells = [f"{score:.0f}" if score is not None else "—" for score in dim.scores]
        delta = f"{dim.delta:+.0f}" if dim.delta is not None else "—"
        lines.append("| " + " | ".join([_cell(dim.dimension), *cells, delta]) + " |")

    lines.extend(["", "## 逐次评估摘要", ""])
    for item in comparison.sessions:
        lines.extend(
            [
                f"### 会话 #{item.session_id} · {item.title}",
                "",
                f"- 岗位：{item.position_name}（{item.category_l1}）｜简历：{item.resume_title}",
                f"- 总分：{item.overall_score:.2f} / 5｜推荐等级："
                f"{_RECOMMENDATION_LABELS.get(item.recommendation, item.recommendation)}",
                "",
                item.summary or "（无总体评价）",
                "",
                "优势：" + "、".join(item.strengths) if item.strengths else "优势：（无）",
                "",
                "待提升：" + "、".join(item.risks) if item.risks else "待提升：（无）",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


class CandidateComparisonService:
    """Aggregate one identity's evaluated sessions for the owning user."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped async session."""
        self._session = session

    async def get(
        self, candidate_key: str, user_id: int, *, all_users: bool = False
    ) -> CandidateComparisonRead:
        """Return the timeline and dimension trend, or 404 when no evaluation exists."""
        conditions = [
            InterviewSession.candidate_key == candidate_key,
            InterviewSession.status == "completed",
        ]
        if not all_users:
            conditions.append(InterviewSession.user_id == user_id)
        sessions = list(
            (
                await self._session.execute(
                    select(InterviewSession)
                    .where(*conditions)
                    .order_by(InterviewSession.created_at, InterviewSession.id)
                )
            )
            .scalars()
            .all()
        )
        if not sessions:
            raise NotFoundError("该候选人暂无可对比的面试会话")

        session_ids = [s.id for s in sessions]
        evaluations = list(
            (
                await self._session.execute(
                    select(InterviewEvaluation)
                    .where(InterviewEvaluation.session_id.in_(session_ids))
                    .order_by(InterviewEvaluation.id)
                )
            )
            .scalars()
            .all()
        )
        eval_by_session = {e.session_id: e for e in evaluations}
        if not eval_by_session:
            raise NotFoundError("该候选人暂无已生成的评估报告")

        eval_ids = [e.id for e in evaluations]
        items = list(
            (
                await self._session.execute(
                    select(InterviewEvaluationItem)
                    .where(InterviewEvaluationItem.evaluation_id.in_(eval_ids))
                    .order_by(InterviewEvaluationItem.evaluation_id, InterviewEvaluationItem.seq)
                )
            )
            .scalars()
            .all()
        )
        items_by_eval: dict[int, list[EvaluationItemRead]] = {}
        for item in items:
            items_by_eval.setdefault(item.evaluation_id, []).append(
                EvaluationItemRead.model_validate(item)
            )

        catalog_ids = {s.catalog_id for s in sessions}
        catalogs = {
            c.id: c
            for c in (
                await self._session.execute(
                    select(JobCatalog).where(JobCatalog.id.in_(catalog_ids))
                )
            )
            .scalars()
            .all()
        }
        resume_ids = {s.resume_id for s in sessions}
        resumes = {
            r.id: r
            for r in (await self._session.execute(select(Resume).where(Resume.id.in_(resume_ids))))
            .scalars()
            .all()
        }

        compared: list[ComparisonSessionRead] = []
        for s in sessions:
            evaluation = eval_by_session.get(s.id)
            if evaluation is None:
                continue
            catalog = catalogs.get(s.catalog_id)
            resume = resumes.get(s.resume_id)
            compared.append(
                ComparisonSessionRead(
                    session_id=s.id,
                    title=s.title,
                    status=s.status,
                    position_name=catalog.name if catalog else "",
                    category_l1=catalog.category_l1 if catalog else "",
                    resume_title=resume.title if resume else "",
                    overall_score=evaluation.overall_score,
                    recommendation=cast(Recommendation, evaluation.recommendation),
                    summary=evaluation.summary,
                    strengths=list(evaluation.strengths or []),
                    risks=list(evaluation.risks or []),
                    created_at=evaluation.created_at,
                    ended_at=s.ended_at,
                    items=items_by_eval.get(evaluation.id, []),
                )
            )

        if not compared:
            raise NotFoundError("该候选人暂无已生成的评估报告")

        # 身份展示取第一条有姓名的简历；弱匹配标记与运行期口径保持一致
        identity = CandidateIdentity(key=candidate_key, name="", email="", weak=True)
        for s in sessions:
            resume = resumes.get(s.resume_id)
            if resume is None:
                continue
            found = candidate_identity(resume.raw_text, resume.id)
            if found.name or found.email:
                identity = found
                break
            if identity.weak:
                identity = found

        # 维度名按首次出现顺序取并集；同一次会话重复维度取第一条
        dimension_order: list[str] = []
        per_session_scores: list[dict[str, float]] = []
        for row in compared:
            scores: dict[str, float] = {}
            for read_item in row.items:
                if read_item.dimension not in scores:
                    scores[read_item.dimension] = float(read_item.score)
                if read_item.dimension not in dimension_order:
                    dimension_order.append(read_item.dimension)
            per_session_scores.append(scores)

        dimensions = [
            DimensionTrendRead(
                dimension=dimension,
                scores=[scores.get(dimension) for scores in per_session_scores],
                delta=(
                    per_session_scores[-1][dimension] - per_session_scores[0][dimension]
                    if dimension in per_session_scores[0] and dimension in per_session_scores[-1]
                    else None
                ),
            )
            for dimension in dimension_order
        ]

        return CandidateComparisonRead(
            candidate_key=candidate_key,
            candidate_name=identity.name,
            candidate_email=identity.email,
            weak_match=identity.weak,
            session_count=len(compared),
            sessions=compared,
            dimensions=dimensions,
            score_trend=[row.overall_score for row in compared],
            recommendation_trend=[row.recommendation for row in compared],
        )
