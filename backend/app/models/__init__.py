"""ORM base and central entity registration.

Java 类比：等价于 JPA 的 @MappedSuperclass。集中导入实体，保证
Alembic autogenerate 能通过 Base.metadata 发现全部业务表。
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""


# 未导入的实体不会出现在 Base.metadata 中，也就不会进入迁移脚本
from app.models import (  # noqa: E402, F401
    interview_evaluation,
    interview_message,
    interview_plan,
    interview_question,
    interview_session,
    interview_template,
    interview_turn,
    job_catalog,
    job_position,
    prompt_template,
    resume,
    resume_profile,
    user,
)
