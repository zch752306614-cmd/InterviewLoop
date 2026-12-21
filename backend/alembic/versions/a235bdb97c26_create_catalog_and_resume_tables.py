"""create catalog and resume tables.

Revision ID: a235bdb97c26
Revises: 79780c79496c
Create Date: 2026-12-21 10:46:46.461703

历史会话没有简历与标准岗位，直接加 NOT NULL 列会失败；因此按
「加可空列 → 回填占位数据 → 改 NOT NULL」三步走（类似 Flyway 的多步迁移）。
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a235bdb97c26"
down_revision: str | Sequence[str] | None = "79780c79496c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PK = sa.BigInteger().with_variant(sa.Integer(), "sqlite")
_FK_RESUME = "fk_il_interview_sessions_resume_id"
_FK_CATALOG = "fk_il_interview_sessions_catalog_id"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "il_job_catalog",
        sa.Column("id", _PK, autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("category_l1", sa.String(length=64), nullable=False),
        sa.Column("category_l2", sa.String(length=64), nullable=False),
        sa.Column("tech_stack", sa.JSON(), nullable=False),
        sa.Column("sort_no", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_il_job_catalog_code"), "il_job_catalog", ["code"], unique=True)
    op.create_table(
        "il_resumes",
        sa.Column("id", _PK, autoincrement=True, nullable=False),
        sa.Column("user_id", _PK, nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["il_users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_il_resumes_user_id"), "il_resumes", ["user_id"], unique=False)

    # 第一步：先加可空列，避免存量行触发 NOT NULL 失败
    op.add_column("il_interview_sessions", sa.Column("resume_id", _PK, nullable=True))
    op.add_column("il_interview_sessions", sa.Column("catalog_id", _PK, nullable=True))

    # 第二步：为简历功能上线前的历史会话回填占位数据（岗位设为 archived，用户不可选）
    bind = op.get_bind()
    legacy = bind.execute(
        sa.text("SELECT id, user_id FROM il_interview_sessions WHERE resume_id IS NULL")
    ).fetchall()
    if legacy:
        bind.execute(
            sa.text(
                "INSERT INTO il_job_catalog "
                "(code, name, category_l1, category_l2, tech_stack, sort_no, status) "
                "VALUES ('legacy-unclassified', '历史未分类岗位', '历史数据', '历史数据', "
                "'[]', 0, 'archived')"
            )
        )
        catalog_id = bind.execute(
            sa.text("SELECT id FROM il_job_catalog WHERE code = 'legacy-unclassified'")
        ).scalar_one()
        for session_id, user_id in legacy:
            bind.execute(
                sa.text(
                    "INSERT INTO il_resumes "
                    "(user_id, source_type, title, raw_text, file_name, file_size, page_count) "
                    "VALUES (:user_id, 'text', '历史会话占位简历', "
                    "'历史演示会话创建于简历功能上线前，无简历内容', '', 0, 0)"
                ),
                {"user_id": user_id},
            )
            resume_id = bind.execute(
                sa.text(
                    "SELECT id FROM il_resumes "
                    "WHERE user_id = :user_id AND title = '历史会话占位简历' "
                    "ORDER BY id DESC LIMIT 1"
                ),
                {"user_id": user_id},
            ).scalar_one()
            bind.execute(
                sa.text(
                    "UPDATE il_interview_sessions "
                    "SET resume_id = :resume_id, catalog_id = :catalog_id WHERE id = :session_id"
                ),
                {"resume_id": resume_id, "catalog_id": catalog_id, "session_id": session_id},
            )

    # 第三步：收紧约束并补索引与具名外键
    op.alter_column("il_interview_sessions", "resume_id", existing_type=_PK, nullable=False)
    op.alter_column("il_interview_sessions", "catalog_id", existing_type=_PK, nullable=False)
    op.create_index(
        op.f("ix_il_interview_sessions_resume_id"),
        "il_interview_sessions",
        ["resume_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_il_interview_sessions_catalog_id"),
        "il_interview_sessions",
        ["catalog_id"],
        unique=False,
    )
    op.create_foreign_key(_FK_RESUME, "il_interview_sessions", "il_resumes", ["resume_id"], ["id"])
    op.create_foreign_key(
        _FK_CATALOG, "il_interview_sessions", "il_job_catalog", ["catalog_id"], ["id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(_FK_CATALOG, "il_interview_sessions", type_="foreignkey")
    op.drop_constraint(_FK_RESUME, "il_interview_sessions", type_="foreignkey")
    op.drop_index(op.f("ix_il_interview_sessions_catalog_id"), table_name="il_interview_sessions")
    op.drop_index(op.f("ix_il_interview_sessions_resume_id"), table_name="il_interview_sessions")
    op.drop_column("il_interview_sessions", "catalog_id")
    op.drop_column("il_interview_sessions", "resume_id")
    op.drop_index(op.f("ix_il_resumes_user_id"), table_name="il_resumes")
    op.drop_table("il_resumes")
    op.drop_index(op.f("ix_il_job_catalog_code"), table_name="il_job_catalog")
    op.drop_table("il_job_catalog")
