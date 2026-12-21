"""DTOs for the M7b RAG reference preview."""

from pydantic import BaseModel, Field


class ReferenceQuestionRead(BaseModel):
    """One semantically retrieved bank question."""

    question_id: int
    question_text: str
    category: str
    difficulty: str
    score: float = Field(description="相关性分数（重排后为 rerank 分数，否则为余弦相似度）")


class ReferencePreviewRead(BaseModel):
    """Preview of the questions the current session context would reference."""

    session_id: int
    degraded: bool = Field(description="检索是否降级（基础设施不可用时为 true）")
    reranked: bool = Field(description="是否成功应用重排（失败时回退原检索顺序）")
    questions: list[ReferenceQuestionRead]
