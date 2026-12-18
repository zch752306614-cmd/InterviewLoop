"""pytest 共享 fixtures：类比 Spring 的 @TestConfiguration 统一装配测试上下文。"""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
