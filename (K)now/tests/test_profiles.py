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


def test_내보내기_가져오기(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    with TestClient(app) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        with db.connect() as conn:
            cat = conn.execute("SELECT id FROM category WHERE name='세럼'").fetchone()["id"]
            conn.execute("INSERT INTO product (profile_id, category_id, name, price, raw_ingredients) VALUES (?,?,?,?,?)",
                         (pid, cat, "비타C 세럼", 25000, "정제수, 나이아신아마이드"))
            conn.commit()
        data = c.get(f"/api/profiles/{pid}/export").json()
        assert data["products"][0]["category"] == "세럼"
        got = c.post("/api/profiles/import", json=data).json()
        assert got["name"] == "나 (2)"  # 이름이 겹치면 덮어쓰지 않는다
        again = c.get(f"/api/profiles/{got['id']}/export").json()
        assert again["products"][0]["name"] == "비타C 세럼"
        assert c.post("/api/profiles/import", json={"x": 1}).status_code == 400
