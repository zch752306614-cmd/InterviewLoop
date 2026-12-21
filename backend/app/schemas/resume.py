"""Resume and job catalog DTOs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["text", "pdf"]


class ResumeTextCreate(BaseModel):
    """Payload for a pasted plain-text resume."""

    title: str = Field(default="", max_length=128)
    raw_text: str = Field(min_length=20, max_length=20000)


class ResumeRead(BaseModel):
    """Resume list view, never returning the full text."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    source_type: SourceType
    title: str
    file_name: str
    file_size: int
    page_count: int
    text_length: int
    created_at: datetime


class ResumeDetail(ResumeRead):
    """Resume detail view including normalized text."""

    raw_text: str


class JobCatalogRead(BaseModel):
    """Standard catalog entry for the cascading selector."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    category_l1: str
    category_l2: str
    tech_stack: list[str]
    sort_no: int
    status: Literal["active", "archived"]
