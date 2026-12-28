# 开发约定 / Contributing

本仓库为前后端同仓、双独立工程。**此文件是项目结构与编码约定的唯一权威来源**；工具链配置分别落在 `backend/pyproject.toml`、`frontend/eslint.config.ts`、`.pre-commit-config.yaml`、`.github/workflows/ci.yml`。

## 1. 目录与分层

```
InterviewLoop/
├── backend/                  # FastAPI 工程
│   ├── app/
│   │   ├── main.py           # 装配入口（create_app 工厂）
│   │   ├── core/             # 配置、日志、认证、基础设施客户端，不含业务
│   │   │   └── llm/          # LLM 供应商接入与路由（第三阶段）
│   │   ├── api/v1/           # 路由聚合 router.py + endpoints/
│   │   │   └── deps.py       # 认证与权限依赖（第四阶段）
│   │   ├── schemas/          # 请求/响应 DTO（Pydantic）
│   │   ├── models/           # ORM 实体，统一 il_ 前缀（第四阶段建表）
│   │   ├── services/         # 业务逻辑、泛型仓储、状态机、LLM 编排服务（第四、五阶段）
│   │   ├── data/             # 内置基础数据（全行业岗位字典、演示题库、Prompt 模板 JSON）
│   │   ├── agent/            # LLM / Agent 编排（M6 起落地上下文组装）
│   │   └── rag/              # 题库向量化与语义检索（M7b：ES 索引 IO + 检索降级）
│   ├── alembic/              # 数据库迁移脚本（第三阶段初始化）
│   ├── alembic.ini           # Alembic 框架标准配置，不含凭据
│   ├── scripts/              # 手动运维/检查脚本，用 python -m 运行
│   ├── tests/                # 测试，共享 fixtures 放 conftest.py
│   └── pyproject.toml        # 依赖 + 所有工具配置，不新增散落配置文件
└── frontend/                 # Vue 3 工程（create-vue 脚手架结构）
    └── src/
        ├── api/              # Axios 实例 + 接口定义
        ├── router/           # 路由表
        ├── stores/           # Pinia
        ├── views/            # 路由级页面
        ├── components/       # 可复用组件
        ├── types/            # 类型声明（含自动生成的 *.d.ts）
        └── assets/           # 全局样式与静态资源
```

依赖方向单向：`api → services → models/agent`，**禁止反向依赖**；跨层数据用 `schemas` DTO 传递，不直接传 ORM 实体到 Controller 层。

## 2. 命名规范

| 对象 | 规范 | 示例 |
| --- | --- | --- |
| Python 模块/包/函数/变量 | `snake_case` | `health_check`、`api_v1_prefix` |
| Python 类 | `PascalCase` | `HealthResponse`、`Settings` |
| Python 常量 | `UPPER_SNAKE_CASE` | `API_V1_PREFIX` |
| 配置字段 | `snake_case`，环境变量自动映射大写 | `app_name` ← `APP_NAME` |
| Vue 组件文件 | `PascalCase.vue`，**多单词** | `InterviewPanel.vue` |
| 路由级页面 | `XxxView.vue` | `HomeView.vue` |
| TS 类型/接口 | `PascalCase`，不加 `I` 前缀 | `HealthResponse` |
| API 路径 | `/api/v1/{资源复数}`，小写连字符 | `/api/v1/interview-sessions` |
| 数据库表 | 统一 `il_` 前缀（共享业务库隔离，也是 Alembic 过滤依据） | `il_users`、`il_job_positions` |
| 前端环境变量 | `VITE_` 前缀 | `VITE_API_BASE_URL` |
| 提交信息 | Conventional Commits + 中文描述（见第 8 节） | `feat(backend): 新增健康检查接口` |

## 3. 代码质量要求

- **Python**：所有公开函数必须有类型注解与 docstring（PEP 8 / PEP 257），由 Ruff `ANN`/`D` + mypy `strict` 强制。
- **TypeScript**：`vue-tsc --build` 零错误；不用 `any`，不用 `@ts-ignore`。
- **Vue**：Composition API + `<script setup lang="ts">`，组件名多单词，props/emit 显式类型。
- 敏感信息一律走 `.env`，`.env.example` 提交、`.env` 忽略；`VITE_` 变量会打进浏览器产物，**禁止放密钥**。
- 新增配置集中到既有文件，不新增零散 rc 文件；唯一例外是 `alembic.ini`（Alembic 框架标准配置，且不含凭据）。
- 表结构变更必须通过 Alembic 迁移；新实体在 `app/models/__init__.py` 集中注册，否则 autogenerate 不会发现。
- 业务异常继承 `AppError` 由全局处理器映射状态码，Controller 不散落 try/except；事务边界由 `get_db_session` 与 service 显式提交共同保证。
- LLM 输出一律经 `app/core/llm/structured.py` 做「剥围栏 → 取 JSON → Pydantic 校验 → 带反馈重试」，业务 service 不自行解析字符串；上游失败统一转 `ExternalServiceError`（502）。
- Prompt 文本只放 `app/data/prompt_templates.json` 与版本化模板表，不硬编码在 service 里；管理员改动自增 `version`，内置 seed 不覆盖已改版本。
- 面试面向全行业：岗位字典与出题模板不得出现技术岗专属措辞；`tech_stack` 沿用历史字段名，语义为「岗位核心能力域」，只作方向边界，考察内容以候选人结构化简历为准。
- 评估（M7a）只评分不给题：维度必须沿用面试计划，LLM 漏项由 service 补中性项；总分取维度均值，推荐枚举由 service 校验，已结束且无候选人回答的会话不得评估。
- RAG 参考池（M7b）只做软参考：召回题经 `{{REFERENCE_QUESTIONS}}` 注入 Prompt，措辞必须声明「仅供参考、不得照抄、忽略与简历无关项」；检索/embedding 任一失败降级为空参考，绝不阻断面试；同行业先过滤、不足再全库补齐；向量化只由 `seed_question_vectors.py` 全量重建，不写业务库。
- 动态提问的上下文窗口由 `app/agent/context_builder.py` 统一裁剪（条数 + 字符预算），Redis 只存旁路快照，数据库为权威来源；追问深度上限与计划推进等确定性约束由 service 裁决，LLM 原始决策与最终决策分别记入 `il_interview_turns` 的 `question_type` / `decision`。

## 4. 命令入口

前置：前端需 **Node ^22.23.4 || ^24.15.0 || >=26.0.0 + npm 10+**，版本以根 `.nvmrc`（`22.23.4`）为准；nvm-windows 用户先执行 `nvm install 22.23.4` 再 `nvm use 22.23.4`。`frontend/.npmrc` 的 `engine-strict=true` 会在版本不符时于 `npm install` 阶段直接报错。

```bash
# 后端（在 backend/ 下）
uv sync                                    # 按 uv.lock 复现环境
uv run uvicorn app.main:app --reload --port 8000
uv run pytest                              # 测试
uv run ruff check . && uv run ruff format --check .
uv run mypy app                            # 类型检查
uv run python -m scripts.check_infrastructure  # 第三阶段资源验收（需 .env）
uv run python -m scripts.seed_admin            # 首次初始化管理员（幂等，需 .env）
uv run python -m scripts.seed_job_catalog      # 首次初始化全行业标准岗位字典（幂等，需 .env）
uv run python -m scripts.seed_question_bank    # 初始化多行业演示题库（幂等，测试阶段用）
uv run python -m scripts.seed_prompt_templates # 首次初始化 Prompt 模板（幂等，需 .env）
uv run python -m scripts.seed_question_vectors # 题库向量化写入 ES（幂等全量重建，需 ES + embedding）
uv run alembic current                     # 迁移状态（只读）
uv run alembic revision --autogenerate -m "create xxx table"
uv run alembic upgrade head                # 执行迁移（只管理 il_ 前缀表）
uv run pre-commit run --all-files          # 全量提交前检查

# 前端（在 frontend/ 下）
npm ci
npm run dev                                # http://127.0.0.1:5173
npm run lint && npm run type-check && npm run build
```

开发期前端 `/api` 由 Vite 代理到 `127.0.0.1:8000`；后端保留 CORS 白名单供独立部署。

## 5. 提交流程

1. `pre-commit install`（首次）后，提交自动执行 Ruff / mypy / pytest / ESLint / vue-tsc。
2. CI 在 `main` 的 push 与 PR 上跑同一套命令，外加前端构建。
3. hook 或 CI 失败先修代码，不要用 `--no-verify` 跳过。

## 6. Skills 复用（跨 AI 编程工具）

仓库根 `skills/` 是 5 个规范 skill 的**权威副本**，纳入 Git 管理，切换 AI 编程工具时可直接复用，详细说明见 [`skills/README.md`](skills/README.md)。WorkBuddy 用户级目录 `~/.workbuddy/skills/` 中的同名 skill 是该副本的安装态，两者内容保持一致；更新时先改仓库副本再同步。

## 7. 自动提交规则

**提交由 AI 在开发过程中自主判断时机**，不设定时任务、不按固定周期。判断依据（满足即提交）：

| 节点 | 说明 |
| --- | --- |
| 阶段完成 | 一个开发阶段的目标全部达成、全套校验通过 |
| 模块完成 | 一个功能模块走完「需求→表结构→接口→后端→前端→联调→测试→代码质量」 |
| 逻辑变更边界 | 一次内聚改动收尾，如工程规范加固、依赖与配置调整、重构收尾 |
| 拆分提交 | 同一阶段内出现多个不相关主题时按主题拆开，不攒成一次大提交 |

约束：**只 commit，不 push**（推送须明确指令）；遵循 Conventional Commits；正常走 pre-commit hooks，禁止 `--no-verify`；不改历史（`--amend` / `reset --hard`）；无改动则不动。提交信息 body 标注当前阶段，提交后汇报 hash、信息、改动文件数与 hooks 结果。

## 8. 提交信息语言

**默认中文，仅专有名称保留英文**；subject 与 body 同样适用。Conventional Commits 的 `type` 与 `scope` 属于规范关键字，固定用英文。

格式：`<type>(<scope>): <中文描述>`；body 用中文补充原因与阶段，subject 不加句号、不写空泛的「更新代码」。

| 保留英文的情形 | 示例 |
| --- | --- |
| Conventional Commits 的 type | `feat` `fix` `chore` `docs` `refactor` `test` `ci` |
| scope（模块名） | `backend` `frontend` `skills` `agent` |
| 技术/框架/工具名 | `FastAPI` `Vue 3` `Vite` `Ruff` `mypy` `pytest` `Element Plus` `Pinia` `LangGraph` `RAG` `GitHub Actions` |
| 命令、路径、配置项、skill 名 | `uv sync`、`pyproject.toml`、`api_v1_prefix`、`ai-coding-engineering` |

正例：

- `feat(backend): 新增健康检查接口`
- `chore: 引入 pre-commit 与 GitHub Actions CI`
- `fix(frontend): 修复 Vite 代理超时未提示的问题`

反例：`feat(backend): add health endpoint`、`chore: update configs`。

本节优先于 `skills/` 内通用工程规范的语言约定；冲突时以本节为准。

## 9. 阶段纪律

一次只推进一个阶段，未经确认不进入下一阶段；汇报区分**已实施 / 待确认 / 仅记录**三态。基础设施（数据库、Redis、LLM API、向量库）按阶段逐步引入，不提前堆砌。
