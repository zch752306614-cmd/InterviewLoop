---
name: llm-rag-build
display_name: 大模型接入-RAG搭建技能包
display_name_en: LLM Integration & RAG Build Pack
version: 1.0.0
description_zh: >-
  大模型应用落地的工程技能包：API 接入、提示词工程、RAG 检索增强（切分/向量化/重排）、评测与成本管控，对接大模型API与向量库连接器。
description_en: >-
  Engineering pack for LLM apps: API access, prompt engineering, RAG (chunk/embed/rerank), evaluation and cost control; integrates LLM API and vector-DB connectors.
agent_created: true
---

# 大模型接入-RAG 搭建技能包

## 一句话定位

想让大模型"懂你公司的知识"，光调 API 不够。它把接入、提示词、RAG 检索增强、评测、成本管控一条龙讲清，对接大模型 API 与向量库连接器，让 Demo 真正能上线。

## 模块

1. **接入**：选模型（引用 108 大模型API-推理平台）、鉴权、重试/限流、fallback。
2. **提示词**：角色/上下文/输出约束/少样本，含版本管理。
3. **RAG**：文档切分策略、向量化（引用 109 向量数据库）、召回→重排→生成。
4. **评测**：准确率/幻觉率/拒答率，构建黄金集。
5. **成本**：token 预算、缓存、用量监控。

## 输出

`RAG方案与评测报告.md`：架构图 + 切分参数 + 评测指标 + 成本估算。

## 护栏

- 不编造评测指标；黄金集需人工标注。
- 成本估算引用实际单价，标注日期。
- 涉及企业数据需脱敏，合规由 070 AI 出海合规把关。

## 关联资产

- 上游：065 大模型-智能体研发专家、066 AI应用工程专家
- 下游：108 大模型API、109 向量数据库、110 论文模型库
