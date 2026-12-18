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
| `app/core/` | 配置、日志、数据库/Redis/ES 客户端 | `config` 包 + `application.yml` + DataSource |
| `app/core/llm/` | LLM 供应商接入与分层路由 | 多数据源路由 + 重试模板 |
| `app/api/v1/` | 路由与端点 | `@RestController` + `@RequestMapping` |
| `app/schemas/` | 请求/响应 DTO | DTO + Bean Validation |
| `app/models/` | ORM 实体基类（业务表在第四阶段） | `@MappedSuperclass` |
| `alembic/` `alembic.ini` | 数据库迁移 | Flyway |
| `scripts/` | 手动检查脚本 | 运维脚本 |
| `tests/` | 单元/集成测试 | `src/test/java` |

后续阶段将按需加入 `services/`（业务逻辑）、`agent/`（LLM 编排与 RAG）。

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
# 38 项配置：真实凭据只放 .env，.env.example 仅留占位
cp .env.example .env
# 第三阶段资源连通性验收（需 .env 与内网可达，不进 CI）
uv run python -m scripts.check_infrastructure
# 迁移状态（只读，真实 URL 由 alembic/env.py 从 .env 注入）
uv run alembic current
```

`alembic.ini` 里的 `sqlalchemy.url` 是占位值；密码含 URL 编码字符（如 `%2A`）时不能写进 ini，会被 ConfigParser 当作插值语法。
