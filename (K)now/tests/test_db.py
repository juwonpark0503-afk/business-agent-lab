from fastapi.testclient import TestClient

from app.main import app


def test_health_seeds_categories_and_tags():
    with TestClient(app) as client:  # with 블록이 lifespan(init_db)을 실행한다
        data = client.get("/api/health").json()
    assert data["ok"] is True
    assert data["categories"] == ["세럼", "앰플", "에센스", "크림", "토너"]
    assert data["tag_count"] == 15  # 효능 12 + 특성 3
