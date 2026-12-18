"""Generic pagination DTO, analogous to MyBatis-Plus IPage<T>."""

from pydantic import BaseModel, Field


class Page[T](BaseModel):
    """A single page of results plus the total count (PEP 695 generic)."""

    items: list[T] = Field(description="当前页数据")
    total: int = Field(ge=0, description="总记录数")
    page: int = Field(ge=1, description="页码，从 1 开始")
    page_size: int = Field(ge=1, description="每页条数")
