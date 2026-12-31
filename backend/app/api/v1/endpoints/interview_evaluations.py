"""Interview evaluation endpoints: read, generate, review and export the report."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import AccessContextDep, AccessibleSession, AdminUser, DbSession
from app.schemas.evaluation import EvaluationRead, evaluation_to_read
from app.schemas.report import (
    CandidateEvaluationItemRead,
    CandidateEvaluationRead,
    CandidateReportRead,
    EvaluationReportRead,
    ReportFormat,
)
from app.services.evaluation_service import InterviewEvaluationService
from app.services.report_service import (
    EvaluationReportService,
    render_candidate_report_markdown,
    render_report_markdown,
)

router = APIRouter(prefix="/interview-sessions")


@router.get(
    "/{session_id}/evaluation",
    response_model=EvaluationRead | CandidateEvaluationRead,
    summary="查询评估报告",
)
async def get_evaluation(
    session_id: int, access: AccessContextDep, accessible: AccessibleSession, session: DbSession
) -> EvaluationRead | CandidateEvaluationRead:
    """Return the generated evaluation; candidates receive a trimmed feedback view."""
    evaluation, items = await InterviewEvaluationService(session).get(
        session_id, accessible.user_id
    )
    if not access.is_interviewer:
        return CandidateEvaluationRead(
            overall_score=evaluation.overall_score,
            summary=evaluation.summary,
            strengths=list(evaluation.strengths),
            risks=list(evaluation.risks),
            items=[
                CandidateEvaluationItemRead(
                    seq=item.seq,
                    dimension=item.dimension,
                    score=item.score,
                    evidence=item.evidence,
                    comment=item.comment,
                )
                for item in items
            ],
        )
    return evaluation_to_read(evaluation, items)


@router.post(
    "/{session_id}/evaluation", response_model=EvaluationRead, summary="生成或重新生成评估报告"
)
async def generate_evaluation(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> EvaluationRead:
    """Score the finished transcript against the planned dimensions."""
    evaluation, items = await InterviewEvaluationService(session).generate(
        session_id, accessible.user_id
    )
    return evaluation_to_read(evaluation, items)


@router.get(
    "/{session_id}/evaluation/report",
    response_model=EvaluationReportRead | CandidateReportRead,
    summary="查看完整评估报告",
)
async def get_evaluation_report(
    session_id: int, access: AccessContextDep, accessible: AccessibleSession, session: DbSession
) -> EvaluationReportRead | CandidateReportRead:
    """Return the role-appropriate report: interviewer audit or candidate feedback."""
    service = EvaluationReportService(session)
    if not access.is_interviewer:
        return await service.build_candidate(session_id, accessible.user_id)
    return await service.build(session_id, accessible.user_id)


@router.get("/{session_id}/evaluation/export", summary="导出评估报告（Markdown / JSON）")
async def export_evaluation_report(
    session_id: int,
    access: AccessContextDep,
    accessible: AccessibleSession,
    session: DbSession,
    export_format: Annotated[ReportFormat, Query(alias="format")] = "markdown",
) -> Response:
    """Download the complete report for interviewers, or trimmed feedback for candidates."""
    service = EvaluationReportService(session)
    suffix = "report" if access.is_interviewer else "feedback"
    if access.is_interviewer:
        report = await service.build(session_id, accessible.user_id)
        content = (
            json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2)
            if export_format == "json"
            else render_report_markdown(report)
        )
    else:
        feedback = await service.build_candidate(session_id, accessible.user_id)
        content = (
            json.dumps(feedback.model_dump(mode="json"), ensure_ascii=False, indent=2)
            if export_format == "json"
            else render_candidate_report_markdown(feedback)
        )
    media_type = (
        "application/json; charset=utf-8"
        if export_format == "json"
        else "text/markdown; charset=utf-8"
    )
    disposition = f'attachment; filename="interview-{suffix}-{session_id}.{export_format}"'
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": disposition},
    )
