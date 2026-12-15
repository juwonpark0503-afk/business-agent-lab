from fastapi.testclient import TestClient

from app.main import app


def test_health_seeds_categories_and_tags():
    with TestClient(app) as client:  # with 블록이 lifespan(init_db)을 실행한다
        data = client.get("/api/health").json()
    assert data["ok"] is True
    assert data["categories"] == ["세럼", "앰플", "에센스", "크림"]
    assert data["tag_count"] == 16  # 효능 13 + 특성 3
