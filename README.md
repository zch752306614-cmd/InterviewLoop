# InterviewLoop

基于 LLM 与 Agent 技术的 AI 面试系统：AI 模拟真实面试官，与候选人进行多轮、动态、有针对性的面试交流。

前后端分离，**同一个 Git 仓库**下两个独立工程。

## 目录结构

```
InterviewLoop/
├── frontend/          # Vue 3 + TypeScript + Vite 前端工程
└── backend/           # FastAPI + Python 3.12 后端工程
```

## 快速启动

前置条件：后端 Python 3.12 + uv；前端 **Node ^22.23.4 || ^24.15.0 || >=26.0.0 + npm 10**（版本以根 [`.nvmrc`](.nvmrc) 的 `22.23.4` 为准，nvm-windows 用户先执行 `nvm install 22.23.4` 再 `nvm use 22.23.4`）。

```bash
# 后端（终端 1）
cd backend
uv sync
cp .env.example .env
uv run alembic upgrade head   # 首次启动前建表（共享库中只管理 il_ 前缀表）
uv run python -m scripts.seed_admin  # 首次初始化管理员（幂等，凭据在 .env）
uv run python -m scripts.seed_job_catalog  # 首次初始化标准岗位字典（幂等，76 条 / 12 个行业大类）
uv run python -m scripts.seed_question_bank  # 初始化多行业演示题库（幂等，测试阶段用）
uv run python -m scripts.seed_prompt_templates  # 首次初始化 Prompt 模板（幂等，5 条）
uv run python -m scripts.seed_question_vectors  # 题库向量化写入 ES（幂等全量重建，需 ES + embedding）
uv run python -m scripts.generate_question_bank  # 可选：LLM 按 12 行业补齐题库到每类 15 道（幂等，需 LLM）
uv run python -m scripts.check_question_vectors  # 可选：核对题库与 ES 向量一致性
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 前端（终端 2）
cd frontend
npm install
npm run dev
```

打开 <http://localhost:5173>，页面会显示后端 `/api/v1/health` 的连通状态。
API 文档：<http://127.0.0.1:8000/api/v1/docs>。

前端开发请求走 Vite 代理 `/api` → `127.0.0.1:8000`，因此本地无需处理跨域；后端仍保留 CORS 白名单以备独立部署。

## 技术栈

| 层 | 选型 |
| --- | --- |
| 前端 | Vue 3、TypeScript、Vite、Pinia、Vue Router、Element Plus、Axios |
| 后端 | Python 3.12、FastAPI、Pydantic v2、pydantic-settings、Uvicorn、uv |
| 认证 | JWT（PyJWT）+ bcrypt 密码哈希，FastAPI 依赖注入做角色鉴权 |
| 基础设施 | MySQL 8.4（SQLAlchemy / Alembic / asyncmy）、Redis、Elasticsearch 7.17、OpenAI 兼容 LLM 接入、bge-m3 Embedding |
| 规范 | Ruff + mypy + pytest + Alembic（后端）、ESLint + Prettier + vue-tsc（前端） |

基础设施按阶段逐步引入：主库复用现有 MySQL，未引入 PostgreSQL；向量检索复用现有 ES 7.17（dense_vector + script_score 余弦检索，无 HNSW）。第四阶段落地用户与权限、岗位/题库/模板配置、面试会话状态机与对话历史；第五阶段已落地标准岗位字典、简历管理（M4）、Prompt 模板与结构化简历、面试计划生成（M5）、动态提问、智能追问与上下文窗口管理（M6）、已完成会话的结构化评估（M7a）、题库向量化与语义检索参考池（M7b，软参考不阻断面试，失败降级为空），以及按行业分组重排保持行业优先的 RAG 精排（M7c）。第六阶段 M8 已落地题库字段扩展与归一化去重、CRUD 与批量导入、ES 向量增量同步与一致性自检，以及按 12 行业 LLM 幂等造题扩容（182 道启用题，生成即 active）；M9a 已落地单会话完整评估报告页与 Markdown/JSON 导出，聚合维度评分、逐轮问答与决策依据、参考题命中，检索失败按软参考降级不阻断报告；M9b 已落地候选人跨会话对比，以简历姓名与邮箱归一化哈希作为身份标识（无身份信息时按 resume_id 弱匹配兜底），支持维度趋势、总分变化与 Markdown/JSON 导出；M10 已落地面试交互体验（新增面试官消息打字机呈现与跳过、思考态提示、基于服务端 started_at 的计时、按用户与会话隔离的草稿自动保存、断线续聊与重新同步），全程不改后端协议。第七阶段 M11a 落地分层 LLM 流式调用（仅首 token 前允许供应商降级），M11b 新增 `interview_turn_stream` 独立模板与 question 字段增量解析（收齐后 Pydantic 校验，已推流不重试），M11c 落地 POST + fetch 流解析的 SSE 出题端点与前端接管（`delta` 增量预览、`done` 最终裁决校正、`error`/中断仅提示重新同步或重试），非流式接口保留作回退；M11d 落地候选人端与面试官端分离，复用 `role` 字段（admin 为面试官端、candidate 为候选人端），面试官可跨用户查看会话/审计/参考题/评估/对比并控制状态，候选人仅本人会话与作答，权限在 API 层集中守卫、前端按角色切换导航与视图。第八阶段 M12 补齐候选人端闭环：M12a 候选人可结束本人进行中会话并自动生成评估（生成失败降级不阻塞结束），M12b 后端按角色裁剪评估报告与导出（候选人仅见总分、维度评分与评语证据、总体评价、优势待提升、逐轮问答与回答反馈，隐藏推荐等级、出题决策理由、模型元数据与参考题命中，生成/重生成仍面试官专属），M12c 前端开放候选人报告路由、裁剪视图与完成/列表页报告入口。

**面试面向全行业**：标准岗位字典覆盖 12 个行业大类（含技术研发、金融财会、医疗健康、教育培训、市场营销与销售、人力资源与法务、生产制造与供应链、建筑与房地产、文化传媒与设计等）。`tech_stack` 为历史字段名，实际语义是「岗位核心能力域」——技术岗填技术栈，非技术岗填专业知识、业务流程、资质与方法论；在出题链路里只作方向边界，考察内容以候选人结构化简历为准（口径 2），不得越界到无关行业。测试阶段的演示题库同样覆盖多个行业，便于验证跨行业出题效果。

## 开发阶段

1. 项目初始化与仓库准备 ✅
2. 基础工程搭建 ✅
3. 基础设施准备 ✅
4. 业务功能开发 ✅（用户与权限 / 岗位与面试配置 / 面试会话）
5. AI Agent 能力建设 ✅（模块化迭代完成：M4 字典与简历 / M5 模板、抽取与计划 / M6 动态提问与智能追问 / M7a 结构化评估 / M7b RAG 题库参考池 / M7c 重排与行业优先）
6. 题库资产化与评估闭环 ✅（M8 题库 CRUD、增量向量同步与 LLM 批量造题；M9a 单会话评估报告与导出；M9b 候选人跨会话对比；M10 交互体验）
7. 流式出题与双端视图 ✅（M11a 分层 LLM 流式调用；M11b `interview_turn_stream` 模板与 question 字段增量解析；M11c SSE 端点与前端流式接管；M11d 候选人/面试官双端视图与角色权限）
8. 候选人端闭环补齐 ✅（M12a 候选人结束本人会话与评估自动生成；M12b 后端裁剪报告视图与评标信息隔离；M12c 前端报告入口与裁剪视图）

敏感配置一律通过 `.env` 提供，`.env.example` 提交、`.env` 忽略。

**编码与工程约定见 [CONTRIBUTING.md](CONTRIBUTING.md)**（目录分层、命名规范、命令入口、提交流程）。

仓库内 [`skills/`](skills/README.md) 收录 5 个规范 skill 的权威副本，纳入 Git 管理，便于切换 AI 编程工具时复用。
