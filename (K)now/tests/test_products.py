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
        assert set(data["use"]) == {"skin_use", "season", "time_of_day", "situations", "avoid", "reasons"}
        # 성분을 모르는 사람도 알 수 있게 네 가지 모두 이유 문장을 준다
        assert all(data["use"]["reasons"][k] for k in ("skin_use", "season", "time_of_day", "situations", "avoid"))
        retinol = c.post("/api/products/preview", json={"text": "정제수, 시어버터, 스쿠알란, 글리세린, 레티놀, 페녹시에탄올"}).json()
        assert retinol["use"]["time_of_day"] == "pm" and "레티놀" in retinol["use"]["reasons"]["time_of_day"]
        assert "시어버터" in retinol["use"]["reasons"]["skin_use"]
        assert data["main_effect"] is not None
        assert c.post("/api/products/preview", json={"text": "  "}).status_code == 400


def test_올리기_목록_남은양_내리기(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        opened = (date.today() - timedelta(days=30)).isoformat()
        expires = (date.today() + timedelta(days=30)).isoformat()
        body = {"category": "크림", "name": "장벽 크림", "price": 30000, "container": "튜브",
                "opened_on": opened, "expires_on": expires, "skin_use": "dry", "season": "winter",
                "time_of_day": "pm", "situations": ["예민할 때"], "raw_ingredients": SERUM,
                "concentrations": [{"ingredient": "나이아신아마이드", "percent": 5}]}
        r = c.post(f"/api/profiles/{pid}/products", json=body)
        assert r.status_code == 200, r.text
        [p] = c.get(f"/api/profiles/{pid}/products").json()
        assert p["container"] == "튜브"
        assert (p["skin_label"], p["season_label"], p["time_label"], p["situations"]) == ("건조할 때", "겨울", "저녁", ["예민할 때"])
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


def test_기한_계산():
    from app.core.overlap import add_months
    from app.routes.products import deadlines
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)  # 2월에는 31일이 없다
    assert add_months(date(2026, 11, 23), 12) == date(2027, 11, 23)
    # 개봉 후 12개월이 용기 표기 기한보다 이르면 그 날까지
    d = deadlines("2026-11-01", "2028-01-01", 12)
    assert d["after_open"] == date(2027, 11, 1) and d["use_by"] == date(2027, 11, 1)
    # 미개봉이면 용기 표기 기한만
    assert deadlines(None, "2027-05-01", 12)["use_by"] == date(2027, 5, 1)
    assert deadlines(None, None, 12)["use_by"] is None


def test_정보_고치기(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        body = {"category": "세럼", "name": "세럼", "raw_ingredients": SERUM, "remaining_pct": 40}
        prod = c.post(f"/api/profiles/{pid}/products", json=body).json()["id"]
        # 가격·개봉일·개봉 후 기간을 나중에 넣는다. 남은 양을 안 보내면 원래 값(40)이 남는다.
        opened = (date.today() - timedelta(days=10)).isoformat()
        r = c.put(f"/api/products/{prod}", json={**body, "remaining_pct": None, "price": 25000,
                                                  "opened_on": opened, "pao_months": 6})
        assert r.status_code == 200, r.text
        got = c.get(f"/api/products/{prod}").json()
        # 받은 값을 그대로 다시 보내도(브랜드 등이 비어 null이어도) 저장된다
        assert c.put(f"/api/products/{prod}", json={**got, "remaining_pct": None}).status_code == 200
        assert got["price"] == 25000 and got["pao_months"] == 6 and got["remaining_pct"] == 40
        [p] = c.get(f"/api/profiles/{pid}/products").json()
        assert p["use_by"] == p["after_open"] and p["remaining"] == 40
        # 개봉일이 미래면 고칠 방법을 알려준다
        future = (date.today() + timedelta(days=3)).isoformat()
        r = c.put(f"/api/products/{prod}", json={**body, "opened_on": future})
        assert r.status_code == 400 and "비워" in r.json()["detail"]


def test_피부_기록과_휴면_잠자는_자산(tmp_path, monkeypatch):
    import sqlite3
    import app.db as db
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        assert c.get(f"/api/profiles/{pid}/skin").json() is None
        base = {"category": "크림", "raw_ingredients": SERUM, "season": "winter", "time_of_day": "both"}
        c.post(f"/api/profiles/{pid}/products", json={**base, "name": "리치 크림", "skin_use": "very_dry"})
        c.post(f"/api/profiles/{pid}/products", json={**base, "name": "아무 크림", "skin_use": "all"})
        # 피부 기록 전: 휴면 없음. 미개봉은 올린 날(오늘) 기준이라 잠자는 자산도 아님
        assert not any(p["dormant"] or p["asleep"] for p in c.get(f"/api/profiles/{pid}/products").json())

        assert c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "중성"}).status_code == 400
        c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "건성"})
        c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "지성"})  # 같은 날 다시 고르면 바뀜
        assert c.get(f"/api/profiles/{pid}/skin").json()["skin_type"] == "지성"
        # 지금 피부 상태와 정도(2026-12-16): 목록 순서로 저장, 목록에 없는 상태·정도는 거절
        r = c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "지성",
                                                    "conditions": {"트러블": "조금", "붉고 화끈거림": "심함"}}).json()
        assert list(r["conditions"].items()) == [("붉고 화끈거림", "심함"), ("트러블", "조금")]
        assert c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "지성", "conditions": {"트러블": "아주"}}).status_code == 400
        assert c.get(f"/api/profiles/{pid}/skin").json()["conditions"] == {"붉고 화끈거림": "심함", "트러블": "조금"}
        # 붉고 화끈거림(심함)이면 '아주 건조할 때' 리치 크림은 오늘은 쉬어 간다(병에 ✕)
        rest = {p["name"]: p["rest"] for p in c.get(f"/api/profiles/{pid}/products").json()}
        assert "리치한 크림" in rest["리치 크림"][0] and "리치한 크림" not in rest["아무 크림"][0]
        assert "나이아신아마이드" in rest["아무 크림"][0]  # 앞쪽(2번째)의 기능성 성분
        c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "지성", "conditions": {"따갑고 건조함": "조금"}})
        assert c.get(f"/api/profiles/{pid}/skin").json()["tips"] == ["속건조엔 수분 제품을 먼저 바르고, 크림은 얇게 덮어 주세요."]
        c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "지성", "conditions": {"트러블": "조금", "붉고 화끈거림": "심함"}})
        with sqlite3.connect(db.DB_PATH) as conn:
            assert conn.execute("SELECT COUNT(*) FROM skin_record").fetchone()[0] == 1
            # 7개월 전에 올리고 손대지 않은 제품으로 만든다
            old = (date.today() - timedelta(days=215)).isoformat()
            conn.execute("UPDATE product SET created_on = ?", (old,))
        rich, plain = c.get(f"/api/profiles/{pid}/products").json()
        assert rich["dormant"] and not rich["asleep"]          # 지성에 '아주 건조할 때' -> 휴면(잠자는 자산에서 제외)
        assert not plain["dormant"] and plain["asleep"]
        c.patch(f"/api/products/{plain['id']}/remaining", json={"pct": 80})  # 남은 양을 바꾸면 깨어남
        assert not c.get(f"/api/profiles/{pid}/products").json()[1]["asleep"]


def test_용량은_숫자만_적으면_ml():
    from app.routes.products import clean_volume
    assert clean_volume("50") == "50ml" and clean_volume(" 7.5 ") == "7.5ml"
    assert clean_volume("30g") == "30g" and clean_volume("50ml") == "50ml"
    assert clean_volume("") is None and clean_volume(None) is None


def test_지금_필요한_제품_API(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        c.post(f"/api/profiles/{pid}/products", json={"category": "크림", "name": "아무 크림", "raw_ingredients": SERUM,
                                                       "skin_use": "all"})
        got = c.get(f"/api/profiles/{pid}/needs").json()
        assert [n["label"] for n in got] == ["수분", "보습·장벽"] and got[1]["have"] == ["아무 크림"]
        c.post(f"/api/profiles/{pid}/skin", json={"skin_type": "복합성", "conditions": {"붉고 화끈거림": "조금"}})
        got = c.get(f"/api/profiles/{pid}/needs").json()
        assert got[-1]["condition"] == "붉고 화끈거림" and got[-1]["label"] == "진정"
