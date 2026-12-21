"""Resume business logic: ownership, text/PDF ingestion and reference checks."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, InvalidStateError, NotFoundError
from app.models.interview_session import InterviewSession
from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.schemas.resume import ResumeTextCreate
from app.services.pdf_parser import ResumeParseError, extract_pdf_text


class ResumeService:
    """Manage resumes owned by one candidate."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped async session."""
        self._session = session

    async def create_text(self, user_id: int, payload: ResumeTextCreate) -> Resume:
        """Persist a pasted text resume."""
        return await self._persist(
            user_id=user_id,
            source_type="text",
            raw_text=payload.raw_text.strip(),
            title=payload.title or "文本简历",
            file_name="",
            file_size=0,
            page_count=0,
        )

    async def create_pdf(self, user_id: int, file_name: str, data: bytes) -> Resume:
        """Extract the text layer of a PDF and persist it."""
        try:
            text, page_count = extract_pdf_text(data)
        except ResumeParseError as exc:
            raise InvalidStateError(str(exc)) from exc
        return await self._persist(
            user_id=user_id,
            source_type="pdf",
            raw_text=text,
            title=file_name or "PDF 简历",
            file_name=file_name,
            file_size=len(data),
            page_count=page_count,
        )

    async def _persist(
        self,
        *,
        user_id: int,
        source_type: str,
        raw_text: str,
        title: str,
        file_name: str,
        file_size: int,
        page_count: int,
    ) -> Resume:
        entity = Resume(
            user_id=user_id,
            source_type=source_type,
            title=title,
            raw_text=raw_text,
            file_name=file_name,
            file_size=file_size,
            page_count=page_count,
        )
        self._session.add(entity)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(entity)
        return entity

    async def get_owned_or_404(self, resume_id: int, user_id: int) -> Resume:
        """Return an owned resume or a semantic 404/403."""
        result = await self._session.execute(select(Resume).where(Resume.id == resume_id))
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError("简历不存在")
        if entity.user_id != user_id:
            raise ForbiddenError("无权访问该简历")
        return entity

    async def list_page(self, user_id: int, page: int, page_size: int) -> tuple[list[Resume], int]:
        """List the caller's resumes and the total count."""
        total = await self._session.scalar(
            select(func.count()).select_from(Resume).where(Resume.user_id == user_id)
        )
        result = await self._session.execute(
            select(Resume)
            .where(Resume.user_id == user_id)
            .order_by(Resume.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def delete(self, resume_id: int, user_id: int) -> None:
        """Delete an unused resume; referenced resumes stay for history integrity."""
        entity = await self.get_owned_or_404(resume_id, user_id)
        used = await self._session.scalar(
            select(func.count())
            .select_from(InterviewSession)
            .where(InterviewSession.resume_id == entity.id)
        )
        if used:
            raise ConflictError("该简历已被面试会话引用，不能删除")
        await self._session.delete(entity)
        await self._session.flush()
        await self._session.commit()


async def get_active_catalog_or_422(session: AsyncSession, catalog_id: int) -> JobCatalog:
    """Resolve a catalog id, rejecting archived or unknown positions."""
    result = await session.execute(
        select(JobCatalog).where(JobCatalog.id == catalog_id, JobCatalog.status == "active")
    )
    entity = result.scalar_one_or_none()
    if entity is None:
        raise InvalidStateError("请选择有效的标准岗位")
    return entity
