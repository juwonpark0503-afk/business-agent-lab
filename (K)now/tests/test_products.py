from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app

SERUM = "정제수, 나이아신아마이드, 글리세린, 부틸렌글라이콜, 페녹시에탄올, 향료"


def client(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    return TestClient(app)


def test_미리_읽기(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        data = c.post("/api/products/preview", json={"text": SERUM}).json()
        assert data["count"] == 6
        assert data["season"] in ("dry", "oily", "all")
        assert data["main_effect"] is not None
        assert c.post("/api/products/preview", json={"text": "  "}).status_code == 400


def test_올리기_목록_남은양_내리기(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        opened = (date.today() - timedelta(days=30)).isoformat()
        expires = (date.today() + timedelta(days=30)).isoformat()
        body = {"category": "크림", "name": "장벽 크림", "price": 30000, "container": "튜브",
                "opened_on": opened, "expires_on": expires, "season_use": "dry", "raw_ingredients": SERUM,
                "concentrations": [{"ingredient": "나이아신아마이드", "percent": 5}]}
        r = c.post(f"/api/profiles/{pid}/products", json=body)
        assert r.status_code == 200, r.text
        [p] = c.get(f"/api/profiles/{pid}/products").json()
        assert p["container"] == "튜브"
        # 개봉 30일, 기한까지 30일 → 절반쯤 남았다고 추정
        assert p["remaining_estimated"] and 45 <= p["remaining"] <= 55
        assert p["expiry_soon"] and p["days_left"] == 30

        assert c.patch(f"/api/products/{p['id']}/remaining", json={"pct": 80}).status_code == 200
        [p] = c.get(f"/api/profiles/{pid}/products").json()
        assert p["remaining"] == 80 and not p["remaining_estimated"]

        assert c.delete(f"/api/products/{p['id']}").status_code == 200
        assert c.get(f"/api/profiles/{pid}/products").json() == []


def test_잘못된_입력은_고칠_방법을_알려준다(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        base = {"category": "세럼", "name": "세럼", "raw_ingredients": SERUM}
        assert c.post(f"/api/profiles/{pid}/products", json={**base, "name": " "}).status_code == 400
        assert c.post(f"/api/profiles/{pid}/products", json={**base, "raw_ingredients": ""}).status_code == 400
        r = c.post(f"/api/profiles/{pid}/products",
                   json={**base, "concentrations": [{"ingredient": "레티놀", "percent": 1}]})
        assert r.status_code == 400 and "전성분" in r.json()["detail"]
        # 세럼에는 용기 선택이 없으므로 무시된다
        c.post(f"/api/profiles/{pid}/products", json={**base, "container": "튜브"})
        assert c.get(f"/api/profiles/{pid}/products").json()[0]["container"] is None
