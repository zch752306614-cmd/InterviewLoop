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
| `app/core/` | 配置、日志等基础设施 | `config` 包 + `application.yml` |
| `app/api/v1/` | 路由与端点 | `@RestController` + `@RequestMapping` |
| `app/schemas/` | 请求/响应 DTO | DTO + Bean Validation |
| `tests/` | 单元/集成测试 | `src/test/java` |

后续阶段将按需加入 `models/`（ORM 实体）、`services/`（业务逻辑）、`db/`（会话与迁移）、`agent/`（LLM 编排）。
