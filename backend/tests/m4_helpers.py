"""Shared M4 fixtures: a user, one resume and the built-in job catalog."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_catalog import JobCatalog
from app.models.resume import Resume
from app.models.user import User
from app.schemas.resume import ResumeTextCreate
from app.services.catalog_seeder import ensure_catalog
from app.services.resume_service import ResumeService

_RESUME_TEXT = "六年以上 Java 后端开发经验，熟悉 Spring Boot、MySQL、Redis 与分布式系统。" * 3


async def seed_m4_context(session: AsyncSession, user_id: int = 1) -> tuple[Resume, JobCatalog]:
    """Create the minimal graph required by the resume/catalog mandatory rule."""
    session.add(
        User(
            id=user_id,
            username=f"m4user{user_id}",
            email=f"m4user{user_id}@example.com",
            password_hash="$2b$12$fakehash",
            full_name="",
            role="candidate",
            status="active",
        )
    )
    await session.flush()
    resume = await ResumeService(session).create_text(
        user_id, ResumeTextCreate(title="测试简历", raw_text=_RESUME_TEXT)
    )
    await ensure_catalog(session)
    catalog = (
        await session.execute(select(JobCatalog).where(JobCatalog.code == "backend-java"))
    ).scalar_one()
    return resume, catalog
