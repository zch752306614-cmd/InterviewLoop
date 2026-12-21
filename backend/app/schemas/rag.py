"""DTOs for the M7b RAG reference preview."""

from pydantic import BaseModel, Field


class ReferenceQuestionRead(BaseModel):
    """One semantically retrieved bank question."""

    question_id: int
    question_text: str
    category: str
    difficulty: str
    score: float = Field(description="余弦相似度，-1 到 1")


class ReferencePreviewRead(BaseModel):
    """Preview of the questions the current session context would reference."""

    session_id: int
    degraded: bool = Field(description="检索是否降级（基础设施不可用时为 true）")
    questions: list[ReferenceQuestionRead]
