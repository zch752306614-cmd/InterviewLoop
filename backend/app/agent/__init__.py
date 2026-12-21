"""Agent 编排层：LLM 驱动的上下文组装、动态提问与智能追问.

只依赖 models / core 与 services 暴露的读能力，不反向依赖 api 层；
确定性约束（归属、状态、进度、追问上限）留在 service，LLM 只负责生成内容。
"""
