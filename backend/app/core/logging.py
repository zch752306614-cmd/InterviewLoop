"""Logging bootstrap, analogous to a global logback-spring.xml pattern."""

import logging

from app.core.config import settings


def setup_logging() -> None:
    """Configure the root logger once at application startup."""
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        force=True,
    )
    # 第三方 SDK 的逐请求 INFO 日志会淹没业务日志，仅保留告警及以上
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpcore2").setLevel(logging.WARNING)
    logging.getLogger("elasticsearch").setLevel(logging.WARNING)
