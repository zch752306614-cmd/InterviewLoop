# InterviewLoop Backend

FastAPI 后端服务。Python 3.12 + uv 管理依赖。

## 环境准备

```bash
cd backend
uv sync            # 类比 mvn install：按 uv.lock 创建 .venv 并安装依赖
cp .env.example .env
```

> `uv` ≈ Maven（依赖解析/锁文件）+ SDKMAN（Python 版本管理）。`.python-version` 固定 3.12，`uv.lock` 保证跨机器可复现，两者都应提交到 Git。

## 本地运行

```bash
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- 健康检查：<http://127.0.0.1:8000/api/v1/health>
- API 文档：<http://127.0.0.1:8000/api/v1/docs>
- OpenAPI：<http://127.0.0.1:8000/api/v1/openapi.json>

## 校验

```bash
uv run pytest          # 测试
uv run ruff check .    # lint
uv run ruff format .   # 格式化
```

## 目录

| 路径 | 职责 | Java 类比 |
| --- | --- | --- |
| `app/main.py` | 应用装配入口 | `XxxApplication` + `@SpringBootApplication` |
| `app/core/` | 配置、日志、认证、数据库/Redis/ES 客户端 | `config` 包 + `application.yml` + DataSource |
| `app/core/llm/` | LLM 供应商接入与分层路由 | 多数据源路由 + 重试模板 |
| `app/api/v1/` | 路由与端点 | `@RestController` + `@RequestMapping` |
| `app/api/deps.py` | 认证与权限依赖注入 | Spring Security 过滤器链 + 参数解析器 |
| `app/schemas/` | 请求/响应 DTO | DTO + Bean Validation |
| `app/models/` | ORM 实体（`il_` 前缀业务表） | `@MappedSuperclass` + `@Entity` |
| `app/services/` | 业务逻辑、泛型仓储、状态机 | `@Service` + `IService` + 状态机 |
| `alembic/` `alembic.ini` | 数据库迁移 | Flyway |
| `scripts/` | 手动检查脚本 | 运维脚本 |
| `tests/` | 单元/集成测试（SQLite 内存库，无需内网资源） | `src/test/java` |

第五阶段将按需加入 `agent/`（LLM 编排与 RAG）。

## 第三阶段基础设施

| 资源 | 接入方式 | 状态 |
| --- | --- | --- |
| MySQL 8.4.7 主库 | SQLAlchemy 2 async + asyncmy + Alembic | 已连通，`app/core/database.py` |
| Redis（db 20） | redis-py asyncio，密码字面值传参 | 已连通，`app/core/redis_client.py` |
| Elasticsearch 7.17.23 | 7.x 客户端，仅关键词/混合检索 | 已连通，`app/core/es_client.py` |
| LLM 供应商 | OpenAI 兼容统一封装 + 分层降级 | `app/core/llm/`，见下方路由 |
| Embedding | 硅基流动 `BAAI/bge-m3`（1024 维） | `app/core/llm/client.py` 的 `embed()` |
| MongoDB | 仅登记连接信息 | 暂不启用 |

Provider 链按成本分层：`siliconflow-chat`（免费）→ `zhipu-flash` / `zhipu-flash-legacy`（免费）→ `ollama-local`（本地）→ `deepseek`（付费保底）；触发 429/5xx、整体超时、空 content 时自动降级，`prefer_paid=True` 可倒序优先付费档。每次调用记录 provider/model/tier/latency/tokens。

```bash
# 47 项配置：真实凭据只放 .env，.env.example 仅留占位
cp .env.example .env
# 第三阶段资源连通性验收（需 .env 与内网可达，不进 CI）
uv run python -m scripts.check_infrastructure
# 迁移：真实 URL 由 alembic/env.py 从 .env 注入
uv run alembic current
uv run alembic revision --autogenerate -m "create xxx table"
uv run alembic upgrade head
```

`alembic.ini` 里的 `sqlalchemy.url` 是占位值；密码含 URL 编码字符（如 `%2A`）时不能写进 ini，会被 ConfigParser 当作插值语法。中文 Windows 下 Alembic 按系统 locale（GBK）读取 ini，因此 ini 注释保持 ASCII；生成的迁移脚本由 `script.py.mako` 统一为符合 Ruff 规范的模板。

## 第四阶段业务模块

目标库是共享业务库，本项目所有表统一 `il_` 前缀；`alembic/env.py` 的 `include_object` 只跟踪该前缀，避免 autogenerate 误生成删除他人表的脚本。

| 模块 | 接口前缀 | 职责 |
| --- | --- | --- |
| 用户与权限 | `/auth`、`/users` | 注册登录（JWT + bcrypt）、当前用户、管理员分页 |
| 岗位与面试配置 | `/job-positions`、`/interview-questions`、`/interview-templates` | 三组资源 CRUD，泛型仓储复用，删除限管理员 |
| 面试会话 | `/interview-sessions` | 状态机流转（创建→进行中→暂停/恢复→完成/取消）、对话历史、Redis 状态旁路缓存 |

认证用 `JWT_SECRET_KEY` 签名（随机生成、只写 `.env`）；`get_db_session` 提供请求级事务边界，写操作在 service 内显式提交，避免响应发送后才提交导致的读写竞态。

注册接口只接受 `candidate` / `interviewer`，管理员账号由幂等脚本从 `.env` 的 `SEED_ADMIN_*` 初始化，密码不回显、不入库明文、不提交到 Git；重复执行不会产生重复账号，配置变更时会同步角色、状态与密码哈希。

```bash
uv run python -m scripts.seed_admin   # 首次初始化管理员（需 .env，不进 CI）
uv run pytest                         # 57 项：认证 / 服务层 / 状态机 / PDF / 模板 / 结构化输出 / 计划生成 / API 守卫
```

## 第五阶段 M4：标准岗位字典与简历管理

创建面试必须同时选择一份简历与一个标准岗位，服务端做归属与字典有效性校验，避免自由填写岗位导致出题范围失控。

| 资源 | 接口前缀 | 说明 |
| --- | --- | --- |
| 标准岗位字典 | `/job-catalog` | 系统内置 40 条、用户只读，按大类→中类→岗位三级；`app/data/job_catalog.json` 为唯一数据源 |
| 简历 | `/resumes` | 纯文本粘贴（`/text`）与 PDF 上传（`/pdf`）；PDF 只存抽取文本与文件元信息，扫描件明确拒绝 |

字典用 `scripts/seed_job_catalog.py` 幂等 upsert；简历大小、页数与文本长度由 `.env` 的 `RESUME_MAX_*` 控制。历史会话在迁移 `a235bdb97c26` 中按「加可空列 → 回填占位数据 → 改 NOT NULL」处理，占位岗位为 `archived` 状态不可被选中。

## 第五阶段 M5：Prompt 模板、结构化简历与面试计划

| 资源 | 接口 | 说明 |
| --- | --- | --- |
| Prompt 模板 | `GET /prompt-templates`、`GET /{code}`、`PATCH /{code}` | 内置 2 条（`resume_extract` / `plan_generate`），管理员可改并自增版本 |
| 结构化简历 | `GET /resumes/{id}/profile`、`POST /resumes/{id}/profile?force=` | LLM 抽取技能、项目、年限、亮点与疑点，按 resume_id 唯一缓存 |
| 面试计划 | `GET/POST /interview-sessions/{id}/plan`、`PATCH .../plan/items/{item_id}` | 岗位 + 结构化简历生成分维度计划，逐项可标记待考察/已完成/已跳过 |

链路：标准岗位（`il_job_catalog`）定边界 → 简历结构化抽取（`il_resume_profiles`）→ 版本化 Prompt 渲染 → 免费 LLM 链 → Pydantic 校验 → `il_interview_plans` + `il_interview_plan_items` 落库。计划以 `session_id` 唯一，不在会话表反向存 `plan_id`，避免循环外键；重新生成会先删除旧计划项。

LLM 结构化输出统一走 `app/core/llm/structured.py`：容忍 markdown 围栏与解释文字，解析或校验失败会带错误反馈重试一次；供应商全链失败或两次不合规则返回 502。结构化调用使用 `timeout_override=25s`，覆盖默认免费档 8s 无法完成的长计划响应。模板用单次 `{{KEY}}` 替换渲染，替换值不会被二次扫描。

首次启动前运行 `uv run python -m scripts.seed_prompt_templates`（幂等）；管理员改过的模板 `version > 1`，seed 不再覆盖。迁移 `4bfec8d0cae6` 建立上述 4 张表。
