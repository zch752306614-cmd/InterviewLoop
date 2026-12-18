"""Elasticsearch client factory for the 7.17 cluster.

7.17 仅支持 dense_vector + script_score 暴力检索；_knn_search / HNSW 需 8.0+。
本模块只做连接封装，检索能力在第五阶段 RAG 中实现。
"""

from functools import lru_cache
from typing import Any

from elasticsearch import Elasticsearch

from app.core.config import settings


@lru_cache
def get_es_client() -> Elasticsearch:
    """Return a cached ES 7.x client matching the 7.17 server."""
    uris = [uri.strip() for uri in settings.elasticsearch_uris.split(",") if uri.strip()]
    return Elasticsearch(
        uris,
        http_auth=(
            settings.elasticsearch_username,
            settings.elasticsearch_password.get_secret_value(),
        ),
        timeout=10,
        max_retries=2,
    )


def ping_elasticsearch() -> dict[str, str]:
    """Check ES connectivity and return version information."""
    info: dict[str, Any] = get_es_client().info()
    version: dict[str, Any] = info.get("version", {})
    return {
        "number": str(version.get("number", "")),
        "lucene": str(version.get("lucene_version", "")),
        "cluster": str(info.get("cluster_name", "")),
    }
