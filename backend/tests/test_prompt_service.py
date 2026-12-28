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
    entries = {entry.code: entry for entry in load_templates()}
    assert set(entries) == {
        "resume_extract",
        "plan_generate",
        "interview_turn",
        "interview_turn_stream",
        "interview_evaluate",
    }
    # 出题口径 2：岗位只定方向，简历优先，冲突时不硬考简历没有的技术
    assert "以简历为准" in entries["plan_generate"].system_prompt
    assert "仅作方向边界" in entries["plan_generate"].user_template
    assert "追问深度上限" in entries["interview_turn"].system_prompt
    # M7b 软参考：参考题占位符存在，且措辞明确「仅供参考、不得照抄」
    for code in ("plan_generate", "interview_turn", "interview_turn_stream"):
        assert "{{REFERENCE_QUESTIONS}}" in entries[code].user_template
        assert "仅供参考" in entries[code].user_template
        assert "不得照抄" in entries[code].system_prompt
    assert "question 必须是对象的第一个字段" in entries["interview_turn_stream"].system_prompt
    # 全行业口径：模板不得残留技术岗专属措辞，能力域只作方向边界
    for entry in entries.values():
        assert "资深技术" not in entry.system_prompt
        assert "{{TECH_STACK}}" not in entry.user_template
    assert "面向全行业" in entries["plan_generate"].system_prompt
    assert "面向全行业" in entries["interview_turn"].system_prompt
    assert "{{CAPABILITY_DOMAIN}}" in entries["plan_generate"].user_template
    assert "{{CAPABILITY_DOMAIN}}" in entries["interview_turn"].user_template
    # 替换值本身含占位符时不能被二次扫描，否则会造成模板注入
    assert render("A {{NAME}} B {{NAME}}", {"NAME": "{{OTHER}}"}) == "A {{OTHER}} B {{OTHER}}"


def test_seed_is_idempotent_and_preserves_admin_edits() -> None:
    async def scenario(session: AsyncSession) -> None:
        total, changes = await ensure_prompt_templates(session)
        assert total == 5 and len(changes) == 5
        assert await ensure_prompt_templates(session) == (5, [])

        service = PromptTemplateService(session)
        updated = await service.update("resume_extract", PromptTemplateUpdate(name="改过的名字"))
        assert updated.version == 2
        unchanged = await service.update("resume_extract", PromptTemplateUpdate(name="改过的名字"))
        assert unchanged.version == 2

        # 管理员改过的内置模板不再被 seed 覆盖
        assert await ensure_prompt_templates(session) == (5, [])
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
