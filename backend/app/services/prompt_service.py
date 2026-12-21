"""Prompt template management: built-in seeding, rendering and admin edits.

模板文本随代码入库（app/data/prompt_templates.json），管理员可改内容并自增版本；
seed 只覆盖「内置且未被管理员改过（version=1）」的行，不抹掉人工调整。
Java 类比：配置中心的版本化模板 + 启动时的 repeatable migration。
"""

import re
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import InvalidStateError, NotFoundError
from app.core.llm.client import Message
from app.models.prompt_template import PromptTemplate
from app.schemas.planning import PromptTemplateUpdate

_TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "data" / "prompt_templates.json"
_PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")


class TemplateEntry(BaseModel):
    """One built-in prompt from the JSON file."""

    code: str = Field(min_length=2, max_length=64, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=128)
    scene: str = Field(min_length=1, max_length=32)
    system_prompt: str = Field(min_length=1)
    user_template: str = Field(min_length=1)


def load_templates() -> list[TemplateEntry]:
    """Read and validate the built-in template file."""
    entries = TypeAdapter(list[TemplateEntry]).validate_json(
        _TEMPLATE_PATH.read_text(encoding="utf-8")
    )
    codes = [entry.code for entry in entries]
    if len(codes) != len(set(codes)):
        raise ValueError("Prompt 模板存在重复 code")
    return entries


def render(template: str, values: dict[str, str]) -> str:
    """Replace {{KEY}} placeholders in one pass (values are never re-scanned)."""
    return _PLACEHOLDER.sub(lambda match: values.get(match.group(1), match.group(0)), template)


async def ensure_prompt_templates(session: AsyncSession) -> tuple[int, list[str]]:
    """Upsert built-in templates; return the total and applied changes."""
    entries = load_templates()
    existing = {
        row.code: row for row in (await session.execute(select(PromptTemplate))).scalars().all()
    }
    changes: list[str] = []
    for entry in entries:
        row = existing.get(entry.code)
        if row is None:
            session.add(
                PromptTemplate(
                    code=entry.code,
                    name=entry.name,
                    scene=entry.scene,
                    system_prompt=entry.system_prompt,
                    user_template=entry.user_template,
                    version=1,
                    status="active",
                    is_builtin=True,
                )
            )
            changes.append(f"+{entry.code}")
            continue
        # version > 1 表示管理员改过，内置 seed 不再覆盖
        if not row.is_builtin or row.version > 1:
            continue
        updates = {
            "name": entry.name,
            "scene": entry.scene,
            "system_prompt": entry.system_prompt,
            "user_template": entry.user_template,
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


class PromptTemplateService:
    """Business operations over versioned prompt templates."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to one request-scoped session."""
        self._session = session

    async def list_all(self) -> list[PromptTemplate]:
        """Return all templates ordered by code."""
        result = await self._session.execute(select(PromptTemplate).order_by(PromptTemplate.code))
        return list(result.scalars().all())

    async def get_active(self, code: str) -> PromptTemplate:
        """Resolve an active template or give an actionable initialization hint."""
        result = await self._session.execute(
            select(PromptTemplate).where(
                PromptTemplate.code == code, PromptTemplate.status == "active"
            )
        )
        entity = result.scalar_one_or_none()
        if entity is None:
            raise InvalidStateError(
                f"Prompt 模板 {code} 未初始化或被停用，"
                "请运行 uv run python -m scripts.seed_prompt_templates"
            )
        return entity

    def build_messages(self, template: PromptTemplate, values: dict[str, str]) -> list[Message]:
        """Render the system/user pair consumed by the LLM client."""
        return [
            {"role": "system", "content": template.system_prompt},
            {"role": "user", "content": render(template.user_template, values)},
        ]

    async def update(self, code: str, payload: PromptTemplateUpdate) -> PromptTemplate:
        """Apply an admin edit and bump the version."""
        result = await self._session.execute(
            select(PromptTemplate).where(PromptTemplate.code == code)
        )
        entity = result.scalar_one_or_none()
        if entity is None:
            raise NotFoundError("Prompt 模板不存在")
        data = payload.model_dump(exclude_unset=True)
        changed = [key for key, value in data.items() if getattr(entity, key) != value]
        for key in changed:
            setattr(entity, key, data[key])
        if changed:
            entity.version += 1
            await self._session.flush()
            await self._session.commit()
            await self._session.refresh(entity)
        return entity
