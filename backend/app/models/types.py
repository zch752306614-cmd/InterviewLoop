"""Shared column types for cross-database compatibility.

BigInteger 主键在 MySQL 是 BIGINT AUTO_INCREMENT；SQLite 仅 INTEGER 支持自增，
用 with_variant 在测试库降级，保持同一套模型定义。
"""

from sqlalchemy import BigInteger, Integer

PKType = BigInteger().with_variant(Integer, "sqlite")
