"""정답 입력(제안서 합격 기준 1): 쌍 목록에 앱의 판정은 없고, 고른 정답은 파일에 저장된다."""
import json

from tests.test_products import client


def test_정답_입력(tmp_path, monkeypatch):
    import app.routes.golden as golden
    import app.routes.catalog as catalog
    txt = tmp_path / "products.txt"
    txt.write_text("#출처: https://example.com/1 / 받은 날짜: 2026-12-20\n수분 세럼 30ml|가|세럼||정제수, 글리세린, 소듐하이알루로네이트\n"
                   "#출처: https://example.com/2 / 받은 날짜: 2026-12-20\n수분 앰플|나|앰플||정제수, 글리세린, 판테놀\n", encoding="utf-8")
    monkeypatch.setattr(catalog, "PRODUCTS_TXT", txt)
    catalog.load_products_txt.cache_clear()
    gj = tmp_path / "golden.json"
    gj.write_text(json.dumps([{"id": 1, "group": "같은 단계·같은 기능", "a": "가 수분 세럼", "b": "나 수분 앰플",
                               "split": "test", "label": None}]), encoding="utf-8")
    monkeypatch.setattr(golden, "GOLDEN_JSON", gj)
    with client(tmp_path, monkeypatch) as c:
        [p] = c.get("/api/golden").json()
        assert p["a"]["name"] == "수분 세럼" and "verdict" not in json.dumps(p) and "split" not in p
        assert c.post("/api/golden/1", json={"label": "Maybe"}).status_code == 400
        assert c.post("/api/golden/1", json={"label": "No"}).status_code == 200
    catalog.load_products_txt.cache_clear()
    assert json.loads(gj.read_text(encoding="utf-8"))[0]["label"] == "No"
