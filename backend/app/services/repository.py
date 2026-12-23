"""Generic async repository, analogous to MyBatis-Plus IService / JpaRepository.

配置模块三个资源的 CRUD 高度同构，抽公共仓储避免重复造轮子；
具体业务规则（唯一性、外键存在性）仍留在各自的 service 中。
"""

from pydantic import BaseModel
from sqlalchemy import column, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.models import Base


class Repository[ModelT: Base]:
    """Common CRUD operations for a single ORM entity."""

    model: type[ModelT]

    def __init__(self, session: AsyncSession) -> None:
        """Bind the repository to one request-scoped session."""
        self._session = session

    async def get(self, entity_id: int) -> ModelT | None:
        """Fetch an entity by primary key."""
        result = await self._session.execute(select(self.model).where(column("id") == entity_id))
        return result.scalar_one_or_none()

    async def get_by(self, *conditions: ColumnElement[bool]) -> ModelT | None:
        """Fetch the first entity matching the conditions."""
        stmt = select(self.model)
        for condition in conditions:
            stmt = stmt.where(condition)
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_page(
        self, page: int, page_size: int, *conditions: ColumnElement[bool]
    ) -> tuple[list[ModelT], int]:
        """Return a filtered page and the matching total count."""
        stmt = select(self.model)
        count_stmt = select(func.count()).select_from(self.model)
        for condition in conditions:
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        total = await self._session.scalar(count_stmt)
        # 所有实体都有 id 列，用常量 SQL 片段避免泛型仓储绑定具体实体类型
        result = await self._session.execute(
            stmt.order_by(text("id")).offset((page - 1) * page_size).limit(page_size)
        )
        return list(result.scalars().all()), int(total or 0)

    async def add(self, payload: BaseModel, **extra: object) -> ModelT:
        """Insert an entity built from a DTO plus service-supplied fields."""
        data: dict[str, object] = {**payload.model_dump(exclude_unset=True), **extra}
        entity = self.model(**data)
        self._session.add(entity)
        await self._session.flush()
        # FastAPI 0.106+ 的 yield 依赖退出发生在响应发送之后；写操作在此显式提交，
        # 避免客户端收到 201 后立即查询却读不到刚创建的数据
        await self._session.commit()
        await self._session.refresh(entity)
        return entity

    async def update(
        self, entity: ModelT, payload: BaseModel, *, extra: dict[str, object] | None = None
    ) -> ModelT:
        """Apply only the fields explicitly provided by the client, plus service extras."""
        data = payload.model_dump(exclude_unset=True)
        if extra:
            data.update(extra)
        for key, value in data.items():
            setattr(entity, key, value)
        await self._session.flush()
        await self._session.commit()
        await self._session.refresh(entity)
        return entity

    async def delete(self, entity: ModelT) -> None:
        """Remove an entity within the current transaction."""
        await self._session.delete(entity)
        await self._session.flush()
        await self._session.commit()
