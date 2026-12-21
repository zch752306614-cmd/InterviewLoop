"""Tests for built-in prompt seeding, rendering and admin edits."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import InvalidStateError, NotFoundError
from app.schemas.planning import PromptTemplateUpdate
from app.services.prompt_service import (
    PromptTemplateService,
    ensure_prompt_templates,
    load_templates,
    render,
)
from tests.helpers import run_with_session


def test_load_templates_and_single_pass_render() -> None:
    assert {entry.code for entry in load_templates()} == {"resume_extract", "plan_generate"}
    # 替换值本身含占位符时不能被二次扫描，否则会造成模板注入
    assert render("A {{NAME}} B {{NAME}}", {"NAME": "{{OTHER}}"}) == "A {{OTHER}} B {{OTHER}}"


def test_seed_is_idempotent_and_preserves_admin_edits() -> None:
    async def scenario(session: AsyncSession) -> None:
        total, changes = await ensure_prompt_templates(session)
        assert total == 2 and len(changes) == 2
        assert await ensure_prompt_templates(session) == (2, [])

        service = PromptTemplateService(session)
        updated = await service.update("resume_extract", PromptTemplateUpdate(name="改过的名字"))
        assert updated.version == 2
        unchanged = await service.update("resume_extract", PromptTemplateUpdate(name="改过的名字"))
        assert unchanged.version == 2

        # 管理员改过的内置模板不再被 seed 覆盖
        assert await ensure_prompt_templates(session) == (2, [])
        assert (await service.get_active("resume_extract")).name == "改过的名字"

    run_with_session(scenario)


def test_get_active_missing_template_gives_actionable_hint() -> None:
    async def scenario(session: AsyncSession) -> None:
        with pytest.raises(InvalidStateError, match="seed_prompt_templates"):
            await PromptTemplateService(session).get_active("resume_extract")

    run_with_session(scenario)


def test_update_unknown_template_raises_not_found() -> None:
    async def scenario(session: AsyncSession) -> None:
        with pytest.raises(NotFoundError):
            await PromptTemplateService(session).update("missing", PromptTemplateUpdate(name="x"))

    run_with_session(scenario)
