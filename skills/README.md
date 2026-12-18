# Agent Skills · 跨工具复用

本目录是 5 个规范 skill 的**权威副本**，纳入 Git 管理。切换 AI 编程工具时直接复制/软链即可，不依赖任何单一平台的技能市场。

## 清单

| 目录 | 名称 | 覆盖 |
| --- | --- | --- |
| `ai-coding-engineering` | AI 研发工程规范 | 中文总纲：风险分档、需求→交付全流程，Java/Go/Python/Vue/React 专项细则与安全红线 |
| `vue-best-practices` | Vue 最佳实践 | Composition API + `<script setup>` + TS，组件/状态/性能，含 22 篇 references |
| `python-style-reviewer` | Python 代码风格评审 | 命名、结构、类型注解、异常处理、性能反模式，分级中文问题清单 |
| `llm-agent-development` | LLM Agent与工具调用开发 | Agent 架构、Tool Calling、ReAct、记忆、护栏、LangGraph 选型 |
| `llm-rag-build` | 大模型接入-RAG搭建技能包 | API 接入、Prompt、RAG 切分/向量化/重排、评测与成本 |

共 45 个文件、约 270 KB，全部为 Markdown / JSON，无二进制与大文件。

## 接入到其它工具

各工具识别 skills 的目录不同（**以目标工具文档为准**），常见位置：

| 工具 | 常见 skills 目录 |
| --- | --- |
| WorkBuddy | `~/.workbuddy/skills/` |
| Claude Code | `.claude/skills/` 或 `~/.claude/skills/` |
| Cursor | `.cursor/skills/` |
| 遵循 Agent Skills 开放标准的工具 | `~/.agents/skills/` |

Git Bash 示例（按需取用，不必全装）：

```bash
cp -r skills/ai-coding-engineering ~/.agents/skills/
cp -r skills/vue-best-practices .claude/skills/
# 或用软链保持与仓库同步
ln -s "$(pwd)/skills/python-style-reviewer" ~/.workbuddy/skills/python-style-reviewer-repo
```

## 维护约定

- 遵循 **Agent Skills 开放标准**：每个目录必须含 `SKILL.md`（YAML frontmatter 至少 `name` / `description`），可选 `references/`、`scripts/`、`templates/`。
- **先改本仓库副本 → 提交 → 再同步到工具目录**；不要在工具安装目录里直接改，避免两边漂移。
- `_skillhub_meta.json` 记录来源、版本与安装时间，仅用于追溯，不参与 skill 逻辑。
- 项目自身的编码与工程约定见仓库根 [`CONTRIBUTING.md`](../CONTRIBUTING.md)。
