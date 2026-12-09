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
            conn.execute("INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount) VALUES (?,?,?,?,?)",
                         (pid, "2026-11-19", "참음", "토너", 18000))
            conn.commit()
        data = c.get(f"/api/profiles/{pid}/export").json()
        assert data["products"][0]["category"] == "세럼"
        got = c.post("/api/profiles/import", json=data).json()
        assert got["name"] == "나 (2)"  # 이름이 겹치면 덮어쓰지 않는다
        again = c.get(f"/api/profiles/{got['id']}/export").json()
        assert again["products"][0]["name"] == "비타C 세럼"
        # 장부에 들임이 없던 제품은 가져올 때 선반에 올린 날(모르면 오늘)로 들임을 채운다
        assert again["ledger"][0] == {"entry_on": "2026-11-19", "kind": "참음", "product_name": "토너", "amount": 18000}
        assert [(e["kind"], e["product_name"], e["amount"]) for e in again["ledger"][1:]] == [("들임", "비타C 세럼", 25000)]
        # 버전 1 파일의 참은 돈은 장부의 '참음'으로 들어온다
        old = {"format": "know-profile", "version": 1, "name": "옛날", "products": [], "skin_records": [],
               "saved_money": [{"checked_on": "2026-11-01", "product_name": "크림", "price": 30000}]}
        oid = c.post("/api/profiles/import", json=old).json()["id"]
        assert c.get(f"/api/profiles/{oid}/export").json()["ledger"][0]["kind"] == "참음"
        assert c.post("/api/profiles/import", json={"x": 1}).status_code == 400
