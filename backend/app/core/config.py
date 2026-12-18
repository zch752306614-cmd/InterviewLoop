"""Centralized settings, analogous to Spring @ConfigurationProperties.

pydantic-settings 会按优先级读取：环境变量 > .env 文件 > 字段默认值。
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # 字段按 PEP 8 用 snake_case；case_sensitive=False 下 pydantic-settings
    # 自动把环境变量 APP_NAME 映射到 app_name，故 .env 仍保持大写。
    app_name: str = "InterviewLoop"
    app_version: str = "0.1.0"
    env: str = "development"
    debug: bool = True
    api_v1_prefix: str = "/api/v1"
    log_level: str = "INFO"
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings singleton, analogous to a Spring @Bean."""
    return Settings()


settings = get_settings()
