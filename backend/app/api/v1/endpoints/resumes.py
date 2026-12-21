"""Resume endpoints: paste text, upload PDF, list, inspect and delete."""

from fastapi import APIRouter, File, Query, UploadFile

from app.api.deps import CurrentUser, DbSession
from app.core.errors import InvalidStateError
from app.schemas.common import Page
from app.schemas.resume import ResumeDetail, ResumeRead, ResumeTextCreate
from app.services.resume_service import ResumeService

router = APIRouter(prefix="/resumes")


@router.post("/text", response_model=ResumeRead, status_code=201, summary="新建纯文本简历")
async def create_text_resume(
    payload: ResumeTextCreate, user: CurrentUser, session: DbSession
) -> ResumeRead:
    """Persist a pasted text resume owned by the caller."""
    entity = await ResumeService(session).create_text(user.id, payload)
    return ResumeRead.model_validate(entity)


@router.post("/pdf", response_model=ResumeRead, status_code=201, summary="上传 PDF 简历")
async def create_pdf_resume(
    user: CurrentUser,
    session: DbSession,
    file: UploadFile = File(...),  # noqa: B008
) -> ResumeRead:
    """Extract the PDF text layer and persist it as a resume."""
    file_name = file.filename or ""
    if not file_name.lower().endswith(".pdf"):
        raise InvalidStateError("仅支持 PDF 文件")
    data = await file.read()
    entity = await ResumeService(session).create_pdf(user.id, file_name, data)
    return ResumeRead.model_validate(entity)


@router.get("", response_model=Page[ResumeRead], summary="分页查询我的简历")
async def list_resumes(
    user: CurrentUser,
    session: DbSession,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> Page[ResumeRead]:
    """List resumes owned by the caller."""
    rows, total = await ResumeService(session).list_page(user.id, page, page_size)
    return Page[ResumeRead](
        items=[ResumeRead.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{resume_id}", response_model=ResumeDetail, summary="查询简历详情")
async def get_resume(resume_id: int, user: CurrentUser, session: DbSession) -> ResumeDetail:
    """Return one owned resume including its normalized text."""
    entity = await ResumeService(session).get_owned_or_404(resume_id, user.id)
    return ResumeDetail.model_validate(entity)


@router.delete("/{resume_id}", status_code=204, summary="删除未被引用的简历")
async def delete_resume(resume_id: int, user: CurrentUser, session: DbSession) -> None:
    """Delete a resume only when no interview session references it."""
    await ResumeService(session).delete(resume_id, user.id)
