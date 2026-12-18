"""健康检查集成测试：TestClient 类比 Spring 的 MockMvc / @SpringBootTest。"""

from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["app"] == "InterviewLoop"
    assert "version" in body and "env" in body


def test_openapi_schema_available(client: TestClient) -> None:
    assert client.get("/api/v1/openapi.json").status_code == 200
