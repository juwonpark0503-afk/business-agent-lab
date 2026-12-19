"""제품 찾기: 어느 프로필이든 한 번 넣은 제품은 이름으로 찾아 전성분을 불러온다."""
from tests.test_check import HYDRA, client, setup


def test_다른_프로필이_올린_제품도_찾는다(tmp_path, monkeypatch):
    import app.routes.catalog as catalog
    monkeypatch.setattr(catalog, "load_products_txt", lambda: [])  # 제품 전성분 목록은 아래 시험에서 따로 본다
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


def test_제품_전성분_목록에서도_찾는다(tmp_path, monkeypatch):
    """data/products.txt(2026-12-20 사용자가 준 올리브영 전성분 목록)도 찾는다. 앱에 없는 카테고리(예: 마스크)는 뺀다."""
    import app.routes.catalog as catalog
    txt = tmp_path / "products.txt"
    txt.write_text("#출처: https://example.com/1 / 받은 날짜: 2026-12-20\n"
                   "[어워즈] 시카 크림 50ml 더블기획|가나|크림||정제수, 글리세린, 판테놀\n"
                   "#출처: https://example.com/2 / 받은 날짜: 2026-12-20\n"
                   "시카 마스크 10매|가나|마스크||정제수, 판테놀\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "PRODUCTS_TXT", txt)
    catalog.load_products_txt.cache_clear()
    with client(tmp_path, monkeypatch) as c:
        r = c.get("/api/catalog", params={"q": "가나 시카"}).json()
    catalog.load_products_txt.cache_clear()
    assert [(p["name"], p["volume"], p["category"]) for p in r] == [("시카 크림", "50ml", "크림")]
    assert r[0]["raw_ingredients"] == "정제수, 글리세린, 판테놀"
