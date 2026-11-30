from fastapi.testclient import TestClient

from rag_be.api import app

client = TestClient(app)


def test_health_repond_ok():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
