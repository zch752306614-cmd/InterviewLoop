---
name: llm-agent-development
description: "本技能应在开发 LLM Agent、工具调用（Function Calling / Tool Use）、多智能体协作、MCP 集成或智能工作流编排时使用。适用于 Agent 架构设计、工具定义、ReAct 循环、记忆管理、护栏与安全、LangChain/LlamaIndex/LangGraph 选型。当出现『Agent』『智能体』『工具调用』『Function Calling』『MCP』『多智能体』『LangChain』等需求时触发。"
description_zh: "本技能应在开发 LLM Agent、工具调用（Function Calling / Tool Use）、多智能体协作、MCP 集成或智能工作流编排时使用。适用于 Agent 架构设计、工具定义、ReAct 循环、记忆管理、护栏与安全、LangChain/LlamaIndex/LangGraph 选型。当出现『Agent』『智能体』『工具调用』『Function Calling』『MCP』『多智能体』『LangChain』等需求时触发。"
description_en: "Use to develop LLM agents, function/tool calling, multi-agent collaboration, MCP integration, or agentic workflows. Covers agent architecture, tool design, memory, guardrails, and observability."
display_name: "LLM Agent与工具调用开发"
display_name_zh: "LLM Agent与工具调用开发"
display_name_en: "LLM Agent & Tool-Use Development"
version: "1.0.1"
metadata:
  displayName: "LLM Agent与工具调用开发"
  version: "1.0.1"
  summary: "从提示到可用的智能体系统"
agent_created: true
---

# LLM Agent 与工具调用开发

构建能可靠完成任务的智能体，而非停留在 Demo。聚焦工具设计、控制循环、记忆、安全护栏与可观测性，把不确定性关进工程化的笼子。Agent 是 2026 年最显著的范式转变。

## 何时使用

- 开发能调用工具 / API 的智能助手
- 设计 ReAct / Plan-and-Execute 等 Agent 架构
- 集成 MCP 工具或多智能体协作
- 需要为 Agent 设计记忆、护栏与可观测性

## Agent 核心组件

```
用户目标 → [规划] → [工具执行] → [观察] → 循环 → [交付结果]
              ↕          ↕           ↕
           记忆系统    工具集       护栏/安全
```

## 工作流程

### 第 1 步：判断是否真的需要 Agent
- 确定性流程用普通代码，别为了「智能」引入不确定性
- Agent 适合：目标明确但路径不确定、需要动态决策、多工具组合的场景

### 第 2 步：设计工具（Tools）
- 工具要原子化、职责单一、描述清晰（模型靠描述选工具）
- 明确参数 schema、类型、约束与示例
- 控制工具数量，过多会降低选择准确率
- 工具返回结构化、简洁的结果，避免上下文膨胀

### 第 3 步：选择架构模式
- **ReAct**：边思考边行动，适合探索性任务
- **Plan-and-Execute**：先规划再执行，适合复杂多步任务
- **Reflection**：执行后自我反思修正，提升质量
- **多智能体**：角色分工协作，适合复杂领域（注意成本与协调开销）

### 第 4 步：记忆管理
- 短期记忆：对话上下文（注意窗口长度）
- 长期记忆：向量库 / 数据库存储的事实与经验
- 摘要压缩：长对话滚动摘要，防止上下文溢出

### 第 5 步：护栏与安全
- 输入/输出过滤，防止提示注入（Prompt Injection）
- 工具权限分级，高风险操作需人工确认（Human-in-the-loop）
- 设置最大步数、超时、成本上限，防止失控循环
- 敏感数据与密钥隔离

### 第 6 步：可观测性与评估
- 记录完整 Trace（思考、工具调用、观察、结果）
- 工具：LangSmith、Langfuse
- 建立任务成功率、步数、成本等指标
- 参考 `~/.workbuddy/skills/llm-evaluation/SKILL.md` 做系统评测

## 常见故障

| 现象 | 原因 | 对策 |
| --- | --- | --- |
| 不调用工具 | 工具描述不清 / 提示弱 | 优化描述与示例，明确何时用 |
| 循环不停 | 缺少终止条件 | 设最大步数与停止提示 |
| 选错工具 | 工具太多 / 描述相似 | 精简工具、分层路由 |
| 提示注入 | 未隔离不可信输入 | 输入过滤、权限控制 |

## 框架选型提示

- LangChain / LangGraph：生态全、灵活，适合复杂编排
- LlamaIndex：数据密集场景强
- OpenAI Agents / Claude Tool Use：官方 SDK，简单直接
- MCP：标准化工具接入协议，便于复用工具生态

## 资源

- `references/agent_architecture.md`：架构模式对比与选择
- `references/tool_design_guide.md`：工具定义最佳实践
- `references/safety_guardrails.md`：安全护栏清单
