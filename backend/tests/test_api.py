from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_create_analysis_job() -> None:
    response = client.post(
        "/api/analyze",
        json={"text": "某醫師證實每天喝檸檬水可以完全預防癌症，醫院都不敢說，快轉給家人。"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "queued"
