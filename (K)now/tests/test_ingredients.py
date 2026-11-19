from fastapi.testclient import TestClient

from app.main import app


def _client(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    return TestClient(app)


def test_사전_시드가_들어간다(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as c:
        items = c.get("/api/ingredients").json()
    assert len(items) >= 200
    nia = next(i for i in items if i["name_ko"] == "나이아신아마이드")
    assert "미백·톤" in nia["tags"] and "나이아신아미드" in nia["aliases"]
    assert next(i for i in items if i["name_ko"] == "페녹시에탄올")["is_preservative"] == 1


def test_확인과_메모는_다시_시드해도_남는다(tmp_path, monkeypatch):
    import app.db as db
    with _client(tmp_path, monkeypatch) as c:
        ing = c.get("/api/ingredients").json()[0]
        assert c.post(f"/api/ingredients/{ing['id']}/review", json={"confirmed": True, "note": "태그 확인"}).json()["ok"]
        db.init_db()  # 서버를 다시 켠 것과 같다
        again = next(i for i in c.get("/api/ingredients").json() if i["id"] == ing["id"])
    assert again["confirmed"] == 1 and again["review_note"] == "태그 확인"


def test_전성분_읽기(tmp_path, monkeypatch):
    with _client(tmp_path, monkeypatch) as c:
        got = c.post("/api/ingredients/analyze", json={"text": "정제수(Water), 나이아신아미드, 페녹시에탄올, 이상한성분"}).json()
        assert [g["name_ko"] for g in got] == ["정제수", "나이아신아마이드", "페녹시에탄올", None]
        assert [g["below_1pct"] for g in got] == [False, False, False, True]
        assert c.post("/api/ingredients/analyze", json={"text": " , "}).status_code == 400
