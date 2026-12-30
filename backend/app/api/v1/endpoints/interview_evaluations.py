"""Interview evaluation endpoints: read, generate, review and export the report."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import AccessibleSession, AdminUser, DbSession
from app.schemas.evaluation import EvaluationRead, evaluation_to_read
from app.schemas.report import EvaluationReportRead, ReportFormat
from app.services.evaluation_service import InterviewEvaluationService
from app.services.report_service import EvaluationReportService, render_report_markdown

router = APIRouter(prefix="/interview-sessions")


@router.get("/{session_id}/evaluation", response_model=EvaluationRead, summary="查询评估报告")
async def get_evaluation(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> EvaluationRead:
    """Return the generated evaluation, or 404 when it does not exist yet."""
    evaluation, items = await InterviewEvaluationService(session).get(
        session_id, accessible.user_id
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
    response_model=EvaluationReportRead,
    summary="查看完整评估报告",
)
async def get_evaluation_report(
    session_id: int, _: AdminUser, accessible: AccessibleSession, session: DbSession
) -> EvaluationReportRead:
    """Return dimension scores, per-round evidence and reference hits in one payload."""
    return await EvaluationReportService(session).build(session_id, accessible.user_id)


@router.get("/{session_id}/evaluation/export", summary="导出评估报告（Markdown / JSON）")
async def export_evaluation_report(
    session_id: int,
    _: AdminUser,
    accessible: AccessibleSession,
    session: DbSession,
    export_format: Annotated[ReportFormat, Query(alias="format")] = "markdown",
) -> Response:
    """Download the complete report as a UTF-8 Markdown or JSON attachment."""
    report = await EvaluationReportService(session).build(session_id, accessible.user_id)
    if export_format == "json":
        content = json.dumps(report.model_dump(mode="json"), ensure_ascii=False, indent=2)
        disposition = f'attachment; filename="interview-report-{session_id}.json"'
        return Response(
            content=content,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": disposition},
        )
    return Response(
        content=render_report_markdown(report),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="interview-report-{session_id}.md"'},
    )
