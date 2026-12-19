from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.main import app

HYDRA = "정제수, 글리세린, 부틸렌글라이콜, 소듐하이알루로네이트, 판테놀, 베타인, 페녹시에탄올"
RICH = "정제수, 시어버터, 스쿠알란, 세라마이드엔피, 콜레스테롤, 페녹시에탄올"


def client(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    return TestClient(app)


def setup(c):
    me = c.post("/api/profiles", json={"name": "나"}).json()["id"]
    friend = c.post("/api/profiles", json={"name": "친구"}).json()["id"]
    return me, friend


def test_같은_수분_세럼은_No_크림은_다르게(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        me, friend = setup(c)
        opened = (date.today() - timedelta(days=50)).isoformat()
        c.post(f"/api/profiles/{me}/products", json={
            "category": "세럼", "name": "수분 세럼", "price": 20000, "raw_ingredients": HYDRA,
            "opened_on": opened, "remaining_pct": 50, "skin_use": "all"})
        c.post(f"/api/profiles/{friend}/products", json={"category": "앰플", "name": "친구 수분 앰플", "raw_ingredients": HYDRA})
        r = c.post(f"/api/profiles/{me}/check",
                   json={"name": "새 수분 앰플", "price": 30000, "category": "앰플", "raw_ingredients": HYDRA}).json()
        assert r["verdict"] == "No" and r["sentence"] == "이미 가진 제품과 용도가 겹쳐요"
        assert "수분 세럼과 유사도 100%" in r["summary"][1]
        # 살 시점: 개봉 50일에 절반 썼으니 50일 뒤쯤 바닥
        assert r["revisit"]["date"] == (date.today() + timedelta(days=50)).isoformat()
        assert r["money"]["text"] == "선반의 수분 제품 1개에 2만 원을 썼어요. 이 제품을 사면 2개, 5만 원이 돼요."
        assert r["friends"] == [{"profile": "친구", "product": "친구 수분 앰플", "similarity": 100}]
        # 리치 크림은 용도(크림)와 쓰는 시기가 달라 No가 아니다
        r2 = c.post(f"/api/profiles/{me}/check",
                    json={"name": "리치 크림", "category": "크림", "raw_ingredients": RICH}).json()
        assert r2["verdict"] != "No"


def test_선반이_비었으면_Now(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        r = c.post(f"/api/profiles/{me}/check", json={"name": "x", "category": "세럼", "raw_ingredients": HYDRA}).json()
        assert r["verdict"] == "Now" and r["closest"] is None
        assert c.post(f"/api/profiles/{me}/check", json={"name": "x", "category": "세럼", "raw_ingredients": ""}).status_code == 400


def test_안_사기로_함과_샀어요(tmp_path, monkeypatch):
    import app.db as db
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        r = c.post(f"/api/profiles/{me}/check",
                   json={"name": "참을 세럼", "price": 30000, "category": "세럼", "raw_ingredients": HYDRA}).json()
        assert c.post(f"/api/checks/{r['id']}/decision", json={"decision": "안 사기로 함"}).json()["ok"]
        assert c.post(f"/api/checks/{r['id']}/decision", json={"decision": "샀어요"}).status_code == 409  # 두 번 기록 안 됨

        r = c.post(f"/api/profiles/{me}/check",
                   json={"name": "산 세럼", "brand": " 토리든 ", "price": 25000, "volume": "50", "category": "세럼",
                         "raw_ingredients": HYDRA}).json()
        got = c.post(f"/api/checks/{r['id']}/decision", json={"decision": "샀어요"}).json()
        [p] = c.get(f"/api/profiles/{me}/products").json()
        assert p["id"] == got["product_id"] and p["name"] == "산 세럼" and p["price"] == 25000
        # 확인하기에서 넣은 브랜드와 용량이 선반 제품으로 옮겨진다. 숫자만 적은 용량에는 ml가 붙는다
        assert p["volume"] == "50ml" and p["brand"] == "토리든"
        with db.connect() as conn:
            ledger = [(x["kind"], x["product_name"], x["amount"]) for x in conn.execute(
                "SELECT kind, product_name, amount FROM ledger_entry ORDER BY id")]
        assert ledger == [("참음", "참을 세럼", 30000), ("들임", "산 세럼", 25000)]


def test_다시_볼_때가_된_제품(tmp_path, monkeypatch):
    import app.db as db
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        r = c.post(f"/api/profiles/{me}/check", json={"name": "나중에", "category": "세럼", "raw_ingredients": HYDRA}).json()
        c.post(f"/api/checks/{r['id']}/decision", json={"decision": "안 사기로 함"})
        assert c.get(f"/api/profiles/{me}/revisits").json() == []  # 다시 볼 날짜가 없음(선반이 비어 No가 아님)
        with db.connect() as conn:  # 다시 볼 날짜가 오늘이 됐다고 치자
            conn.execute("UPDATE check_result SET revisit_on = ? WHERE id = ?", (date.today().isoformat(), r["id"]))
            conn.commit()
        assert [x["product_name"] for x in c.get(f"/api/profiles/{me}/revisits").json()] == ["나중에"]
        c.post(f"/api/checks/{r['id']}/revisited")
        assert c.get(f"/api/profiles/{me}/revisits").json() == []


def test_고민해_볼게요(tmp_path, monkeypatch):
    import app.db as db
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        r = c.post(f"/api/profiles/{me}/check",
                   json={"name": "고민 세럼", "price": 30000, "category": "세럼", "raw_ingredients": HYDRA}).json()
        assert c.post(f"/api/checks/{r['id']}/decision", json={"decision": "고민해 볼게요"}).json()["ok"]
        [t] = c.get(f"/api/profiles/{me}/thinking").json()
        assert t["product_name"] == "고민 세럼"
        with db.connect() as conn:  # 장부에는 남기지 않는다
            assert conn.execute("SELECT COUNT(*) FROM ledger_entry WHERE product_name = '고민 세럼'").fetchone()[0] == 0
        # 고민하다가 결정하면 목록에서 내려가고 장부에 남는다
        assert c.post(f"/api/checks/{r['id']}/decision", json={"decision": "안 사기로 함"}).json()["ok"]
        assert c.get(f"/api/profiles/{me}/thinking").json() == []
        # 목록에서 빼기
        r = c.post(f"/api/profiles/{me}/check",
                   json={"name": "또 고민", "category": "세럼", "raw_ingredients": HYDRA}).json()
        c.post(f"/api/checks/{r['id']}/decision", json={"decision": "고민해 볼게요"})
        c.post(f"/api/checks/{r['id']}/stop-thinking")
        assert c.get(f"/api/profiles/{me}/thinking").json() == []


def test_인식률이_낮으면_판정_보류(tmp_path, monkeypatch):
    """제안서: 붙여 넣은 성분 중 사전에 있는 비율이 70% 미만이면 판정을 보류하고 기록하지 않는다."""
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        r = c.post(f"/api/profiles/{me}/check", json={"name": "낯선 세럼", "category": "세럼",
                   "raw_ingredients": "정제수, 글리세린, 가나다추출물, 라마바추출물, 사아자추출물"}).json()
        assert r["verdict"] == "보류" and r["recognition"] == 40
        assert r["unknown"] == ["가나다추출물", "라마바추출물", "사아자추출물"]
        assert c.get(f"/api/profiles/{me}/thinking").json() == []
        ok = c.post(f"/api/profiles/{me}/check", json={"name": "수분 세럼", "category": "세럼",
                    "raw_ingredients": HYDRA}).json()
        assert ok["verdict"] != "보류" and ok["recognition"] >= 70
