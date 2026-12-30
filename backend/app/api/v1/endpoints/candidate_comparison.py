"""M9b cross-session comparison endpoints: read and export."""

import json
from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import AdminUser, DbSession
from app.schemas.comparison import CandidateComparisonRead, ReportFormat
from app.services.comparison_service import CandidateComparisonService, render_comparison_markdown

router = APIRouter(prefix="/candidates")


@router.get(
    "/{candidate_key}/comparison",
    response_model=CandidateComparisonRead,
    summary="查看候选人跨会话对比",
)
async def get_candidate_comparison(
    candidate_key: str, _: AdminUser, session: DbSession
) -> CandidateComparisonRead:
    """Aggregate evaluated sessions for one candidate identity across owners."""
    return await CandidateComparisonService(session).get(candidate_key, 0, all_users=True)


@router.get("/{candidate_key}/comparison/export", summary="导出候选人对比（Markdown / JSON）")
async def export_candidate_comparison(
    candidate_key: str,
    _: AdminUser,
    session: DbSession,
    export_format: Annotated[ReportFormat, Query(alias="format")] = "markdown",
) -> Response:
    """Download the comparison as a UTF-8 Markdown or JSON attachment."""
    comparison = await CandidateComparisonService(session).get(candidate_key, 0, all_users=True)
    suffix = "json" if export_format == "json" else "md"
    disposition = f'attachment; filename="candidate-comparison-{candidate_key[:12]}.{suffix}"'
    if export_format == "json":
        content = json.dumps(comparison.model_dump(mode="json"), ensure_ascii=False, indent=2)
        return Response(
            content=content,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": disposition},
        )
    return Response(
        content=render_comparison_markdown(comparison),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": disposition},
    )
