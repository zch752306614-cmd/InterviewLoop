"""ORM base for future business entities.

第三阶段仅建立基类骨架，第四阶段才定义具体表结构与迁移。
Java 类比：等价于 JPA 的 @MappedSuperclass / MyBatis 的公共基类。
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base shared by all ORM models."""
