"""장바구니 심사(제안서 합격 기준 2): 선반과 비교 + 장바구니 안에서도 비교, 기록은 남기지 않는다."""
from tests.test_check import HYDRA, RICH, client, setup

CICA = "정제수, 병풀추출물, 마데카소사이드, 판테놀, 알란토인, 페녹시에탄올"


def test_장바구니_심사(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        c.post(f"/api/profiles/{me}/products", json={"category": "세럼", "name": "가진 수분 세럼", "raw_ingredients": HYDRA,
                                                      "skin_use": "all"})
        cart = [
            {"name": "수분 앰플", "category": "앰플", "price": 30000, "raw_ingredients": HYDRA},     # 선반과 겹침 → No
            {"name": "리치 크림", "category": "크림", "price": 40000, "raw_ingredients": RICH},      # 선반에 없음
            {"name": "리치 크림 2", "category": "크림", "price": 35000, "raw_ingredients": RICH},    # 장바구니의 리치 크림과 겹침
            {"name": "낯선 세럼", "category": "세럼", "raw_ingredients": "정제수, 가나다추출물, 라마바추출물, 사아자추출물"},
        ]
        r = c.post(f"/api/profiles/{me}/cart", json={"items": cart}).json()
        finals = [x["final"] for x in r["items"]]
        assert finals[0] == "No" and finals[1] in ("Now", "Know") and finals[2] == "No" and finals[3] == "보류"
        assert r["items"][2]["in_cart"]["with"] == "리치 크림" and "장바구니" in r["items"][2]["why"]
        assert r["summary"]["skip"] == 2 and r["summary"]["saved"] == 65000 and r["summary"]["hold"] == 1
        assert c.get(f"/api/profiles/{me}/thinking").json() == []  # 기록은 남기지 않는다
        assert c.post(f"/api/profiles/{me}/cart", json={"items": []}).status_code == 400
