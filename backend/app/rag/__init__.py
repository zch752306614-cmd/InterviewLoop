"""RAG 参考池：题库向量化与语义检索（第五阶段 M7b）.

只做「软参考」：检索结果注入 Prompt 供 LLM 参考，不强制出题、不阻断面试。
Java 类比：等价于一个独立于业务库的向量检索 Repository，失败走空结果降级。
见 question_index（索引 IO）与 retriever（检索与降级）。
"""
