from fastapi.testclient import TestClient

from app.main import app
from app.routes.ledger import running_balance

SERUM = "정제수, 나이아신아마이드, 글리세린, 부틸렌글라이콜, 페녹시에탄올, 향료"


def client(tmp_path, monkeypatch):
    import app.db as db
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "t.db")
    return TestClient(app)


def product(name, price):
    return {"category": "세럼", "name": name, "price": price, "raw_ingredients": SERUM}


def test_선반_총액_계산():
    rows = running_balance([{"kind": "들임", "amount": 30000}, {"kind": "참음", "amount": 20000},
                            {"kind": "들임", "amount": 10000}, {"kind": "비움", "amount": 30000}])
    assert [r["balance"] for r in rows] == [30000, 30000, 40000, 10000]


def test_들임_비움_잘못올림(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        a = c.post(f"/api/profiles/{pid}/products", json=product("세럼 A", 30000)).json()["id"]
        b = c.post(f"/api/profiles/{pid}/products", json=product("세럼 B", 20000)).json()["id"]
        c.post(f"/api/profiles/{pid}/products", json=product("세럼 C", None))

        # 가격을 고치면 들임 줄도 바뀐다
        body = c.get(f"/api/products/{b}").json()
        c.put(f"/api/products/{b}", json={**body, "price": 25000})
        data = c.get(f"/api/profiles/{pid}/ledger").json()
        assert [(e["kind"], e["amount"]) for e in data["entries"]] == [("들임", 0), ("들임", 25000), ("들임", 30000)]
        assert data["summary"]["tied"] == 55000 and data["summary"]["unpriced"] == 1
        assert data["entries"][0]["balance"] == 55000

        # 다 썼어요 → 비움, 선반 총액이 산 가격만큼 준다
        assert c.post(f"/api/products/{a}/used-up").status_code == 200
        data = c.get(f"/api/profiles/{pid}/ledger").json()
        assert data["entries"][0]["kind"] == "비움" and data["entries"][0]["balance"] == 25000
        assert data["summary"]["tied"] == 25000

        # 잘못 올렸어요 → 기록 없이 지우고 들임도 지운다
        c.delete(f"/api/products/{b}")
        data = c.get(f"/api/profiles/{pid}/ledger").json()
        assert "세럼 B" not in [e["product_name"] for e in data["entries"]]
        assert data["entries"][0]["balance"] == 0
        assert data["summary"]["by_effect"] == []


def test_가져오기에서_들임을_잇고_없는_들임은_채움(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        pid = c.post("/api/profiles", json={"name": "나"}).json()["id"]
        c.post(f"/api/profiles/{pid}/products", json=product("세럼 A", 30000))
        exported = c.get(f"/api/profiles/{pid}/export").json()
        new = c.post("/api/profiles/import", json=exported).json()["id"]
        # 옛 파일처럼 장부가 없어도 들임을 채운다
        old = c.post("/api/profiles/import", json={**exported, "ledger": []}).json()["id"]
        for p in (new, old):
            data = c.get(f"/api/profiles/{p}/ledger").json()
            assert [(e["kind"], e["amount"]) for e in data["entries"]] == [("들임", 30000)]
        # 가져온 제품을 잘못 올렸어요로 지우면 이어진 들임도 지워진다
        [prod] = c.get(f"/api/profiles/{new}/products").json()
        c.delete(f"/api/products/{prod['id']}")
        assert c.get(f"/api/profiles/{new}/ledger").json()["entries"] == []
