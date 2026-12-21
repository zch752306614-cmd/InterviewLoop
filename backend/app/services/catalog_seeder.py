"""Idempotent built-in job catalog seeding.

字典数据放在 app/data/job_catalog.json（随代码入库、可审计），本模块只负责校验与 upsert。
覆盖全行业：tech_stack 沿用历史字段名，语义为「岗位核心能力域」，技术岗填技术栈，
非技术岗填专业知识、业务流程、资质与方法论；在出题链路里只作为方向边界。
Java 类比：等价于 Flyway 的 repeatable migration / 启动时字典表同步。
"""

from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.job_catalog import JobCatalog

_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "job_catalog.json"


class CatalogEntry(BaseModel):
    """One curated position from the JSON catalog."""

    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9-]+$")
    name: str = Field(min_length=1, max_length=128)
    category_l1: str = Field(min_length=1, max_length=64)
    category_l2: str = Field(min_length=1, max_length=64)
    tech_stack: list[str] = Field(default_factory=list)
    sort_no: int = 0


def load_catalog() -> list[CatalogEntry]:
    """Read and validate the built-in catalog file."""
    entries = TypeAdapter(list[CatalogEntry]).validate_json(
        _CATALOG_PATH.read_text(encoding="utf-8")
    )
    codes = [entry.code for entry in entries]
    if len(codes) != len(set(codes)):
        raise ValueError("岗位字典存在重复 code")
    return entries


async def ensure_catalog(session: AsyncSession) -> tuple[int, list[str]]:
    """Upsert the built-in catalog; return the total and the applied changes."""
    entries = load_catalog()
    existing = {
        row.code: row for row in (await session.execute(select(JobCatalog))).scalars().all()
    }
    changes: list[str] = []
    for entry in entries:
        row = existing.get(entry.code)
        if row is None:
            session.add(
                JobCatalog(
                    code=entry.code,
                    name=entry.name,
                    category_l1=entry.category_l1,
                    category_l2=entry.category_l2,
                    tech_stack=entry.tech_stack,
                    sort_no=entry.sort_no,
                    status="active",
                )
            )
            changes.append(f"+{entry.code}")
            continue
        updates = {
            "name": entry.name,
            "category_l1": entry.category_l1,
            "category_l2": entry.category_l2,
            "tech_stack": entry.tech_stack,
            "sort_no": entry.sort_no,
        }
        diff = [key for key, value in updates.items() if getattr(row, key) != value]
        if row.status != "active":
            diff.append("status")
            row.status = "active"
        for key in diff:
            if key != "status":
                setattr(row, key, updates[key])
        if diff:
            changes.append(f"~{entry.code}")
    if changes:
        await session.flush()
        await session.commit()
    return len(entries), changes
