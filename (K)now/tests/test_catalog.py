"""제품 찾기: 어느 프로필이든 한 번 넣은 제품은 이름으로 찾아 전성분을 불러온다."""
from tests.test_check import HYDRA, client, setup


def test_다른_프로필이_올린_제품도_찾는다(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        me, friend = setup(c)
        c.post(f"/api/profiles/{friend}/products", json={
            "category": "세럼", "name": "3번 보들보들 모공결세럼", "brand": "넘버즈인", "price": 13450,
            "raw_ingredients": HYDRA})
        c.post(f"/api/profiles/{me}/check", json={"name": "수분 앰플", "brand": "토리든", "category": "앰플",
                                                 "raw_ingredients": HYDRA})
        # 브랜드와 이름에 나뉜 낱말, 띄어쓰기 차이도 찾는다
        r = c.get("/api/catalog", params={"q": "넘버즈인 모공 결"}).json()
        assert [p["name"] for p in r] == ["3번 보들보들 모공결세럼"]
        assert r[0]["raw_ingredients"] == HYDRA and "price" not in r[0]  # 가격은 돌려주지 않는다
        # 확인하기만 한 제품도 찾는다
        assert [p["name"] for p in c.get("/api/catalog", params={"q": "토리든"}).json()] == ["수분 앰플"]
        assert c.get("/api/catalog", params={"q": "없는제품"}).json() == []
        assert c.get("/api/catalog", params={"q": " "}).json() == []
