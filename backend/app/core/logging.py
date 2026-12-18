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
