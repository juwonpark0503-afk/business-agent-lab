from fastapi.testclient import TestClient

from app.main import app


def test_프로필_만들기와_목록(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    with TestClient(app) as c:
        assert c.get("/api/profiles").json() == []
        assert c.post("/api/profiles", json={"name": "나"}).status_code == 200
        assert c.post("/api/profiles", json={"name": "나"}).status_code == 409
        assert c.post("/api/profiles", json={"name": "  "}).status_code == 400
        assert [p["name"] for p in c.get("/api/profiles").json()] == ["나"]
