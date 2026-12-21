"""Centralized settings, analogous to Spring @ConfigurationProperties.

pydantic-settings 会按优先级读取：环境变量 > .env 文件 > 字段默认值。
敏感字段统一使用 SecretStr，避免 repr / 日志意外泄露凭据。
"""

from functools import lru_cache

from pydantic import SecretStr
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
    # ---------- 应用基础 ----------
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

    # ---------- 认证 ----------
    jwt_secret_key: SecretStr = SecretStr("")
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120

    # ---------- 管理员初始化 ----------
    # 仅供 scripts/seed_admin.py 使用；注册接口永远不接受 admin 角色
    seed_admin_username: str = ""
    seed_admin_email: str = ""
    seed_admin_password: SecretStr = SecretStr("")

    # ---------- 简历 ----------
    resume_max_file_size_mb: int = 5
    resume_max_pages: int = 20
    resume_max_text_length: int = 20000

    # ---------- 面试上下文（M6 动态提问与追问） ----------
    interview_context_max_messages: int = 12
    interview_context_max_chars: int = 6000
    interview_max_followup_depth: int = 2

    # ---------- 面试评估（M7a） ----------
    evaluation_max_history_chars: int = 12000

    # ---------- RAG 题库参考池（M7b，软参考不阻断面试） ----------
    rag_index_name: str = "il_question_vectors"
    rag_top_k: int = 3
    rag_min_score: float = 0.35
    # 同行业题余弦分数天然偏低，单独放宽阈值，避免行业题被全局阈值过滤掉
    rag_category_min_score: float = 0.25
    rag_rerank_enabled: bool = True
    rag_rerank_candidate_multiplier: int = 3
    rag_rerank_timeout_seconds: float = 8.0

    # ---------- LLM 供应商（OpenAI 兼容协议） ----------
    deepseek_api_key: SecretStr = SecretStr("")
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    zhipu_api_key: SecretStr = SecretStr("")
    zhipu_base_url: str = "https://open.bigmodel.cn/api/paas/v4/"
    zhipu_free_model: str = "GLM-4.7-Flash"
    zhipu_free_model_legacy: str = "GLM-4-Flash"
    zhipu_disable_thinking: bool = True

    siliconflow_api_key: SecretStr = SecretStr("")
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1"
    siliconflow_chat_model: str = "THUDM/GLM-4-9B-0414"
    siliconflow_embed_model: str = "BAAI/bge-m3"
    siliconflow_rerank_model: str = "BAAI/bge-reranker-v2-m3"

    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_llm_model: str = "qwen3:8b"
    ollama_embed_model: str = "nomic-embed-text"

    embedding_provider: str = "siliconflow"

    # ---------- 基础设施 ----------
    redis_host: str = ""
    redis_port: int = 6379
    redis_db: int = 20
    redis_password: SecretStr = SecretStr("")

    mysql_host: str = ""
    mysql_port: int = 3306
    mysql_db: str = ""
    mysql_user: str = ""
    mysql_password: SecretStr = SecretStr("")

    elasticsearch_uris: str = ""
    elasticsearch_username: str = ""
    elasticsearch_password: SecretStr = SecretStr("")

    mongodb_uri: SecretStr = SecretStr("")
    mongodb_bucket_name: str = ""


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings singleton, analogous to a Spring @Bean."""
    return Settings()


settings = get_settings()
