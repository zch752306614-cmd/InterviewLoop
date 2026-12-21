"""Generic pagination DTO and shared LLM output normalizers."""

from pydantic import BaseModel, Field


class Page[T](BaseModel):
    """A single page of results plus the total count (PEP 695 generic)."""

    items: list[T] = Field(description="当前页数据")
    total: int = Field(ge=0, description="总记录数")
    page: int = Field(ge=1, description="页码，从 1 开始")
    page_size: int = Field(ge=1, description="每页条数")


def as_string_list(value: object) -> object:
    """Normalize LLM lists that may contain objects, or arrive as a single string."""
    if isinstance(value, str):
        return [value] if value.strip() else []
    if not isinstance(value, list):
        return value
    normalized: list[str] = []
    for item in value:
        if isinstance(item, str):
            normalized.append(item)
        elif isinstance(item, dict):
            picked = next(
                (
                    str(item[key])
                    for key in ("name", "title", "description", "skill", "text")
                    if key in item
                ),
                "",
            )
            if picked:
                normalized.append(picked)
    return normalized
