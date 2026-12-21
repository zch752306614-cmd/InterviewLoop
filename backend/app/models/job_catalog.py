"""Standard job catalog ORM entity (system-owned, read-only for users).

Java 类比：数据字典 / CodeList 表，与用户自建的 il_job_positions 语义分离。
创建面试只能引用本表，避免自由填写岗位导致出题范围失控。
字典面向全行业；tech_stack 为历史字段名，实际语义是「岗位核心能力域」，
技术岗是技术栈，非技术岗是专业知识、业务流程、资质与方法论。
"""

from datetime import datetime

from sqlalchemy import JSON, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models import Base
from app.models.types import PKType


class JobCatalog(Base):
    """A curated position from the built-in standard catalog."""

    __tablename__ = "il_job_catalog"

    id: Mapped[int] = mapped_column(PKType, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    category_l1: Mapped[str] = mapped_column(String(64), nullable=False)
    category_l2: Mapped[str] = mapped_column(String(64), nullable=False)
    tech_stack: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    sort_no: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False, server_default=func.now(), onupdate=func.now()
    )
