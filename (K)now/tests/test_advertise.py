"""내세우는 효능(제품명 단서, B 방식 버튼)과 제품명 정리 테스트(2026-12-15)."""
from app.routes.products import clean_name
from tests.test_check import client, setup

# 메디힐 마데카소사이드 더마 세럼과 비슷한 짜임: 수분 성분 + 나이아신아마이드(미백 고시) + 마데카소사이드
MEDI = "정제수, 글리세린, 나이아신아마이드, 소듐하이알루로네이트, 마데카소사이드, 판테놀, 페녹시에탄올"


def test_쇼핑몰_제품명_군더더기를_지운다():
    assert clean_name("[1+1 기획] 다이브인 세럼 50ml+50ml (증정)") == "다이브인 세럼"
    assert clean_name("블루 100 앰플 30mL 기획") == "블루 100 앰플"
    assert clean_name("넘버즈인 5번 (리뉴얼)") == "넘버즈인 5번 (리뉴얼)"
    assert clean_name("[기획]") == "[기획]"  # 지우고 나서 비면 원래 이름


def test_이름에_단서가_없으면_성분으로_버튼을_누르면_그_효능(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        me, _ = setup(c)
        plain = c.post("/api/products/preview", json={"text": MEDI, "name": "마데카소사이드 더마 세럼"}).json()
        assert plain["name_has_hint"] is False and plain["advertised"] is None
        picked = c.post("/api/products/preview", json={"text": MEDI, "name": "마데카소사이드 더마 세럼",
                                                       "claimed_effects": ["수분", "흔적", "진정"]}).json()
        assert picked["main_effect"] in ("수분", "흔적", "진정")
        assert "미백·톤" not in [s["name"] for s in picked["shares"]]  # 나이아신아마이드를 흔적으로만 센다
        # 전성분에 없는 효능 버튼은 쓰지 않는다
        none = c.post("/api/products/preview", json={"text": MEDI, "name": "더마 세럼", "claimed_effects": ["각질"]}).json()
        assert none["advertised"] is None
        # 버튼은 제품에 저장되고, 확인하기 '샀어요'면 제품으로 옮겨진다
        r = c.post(f"/api/profiles/{me}/check", json={"name": "더마 세럼", "category": "세럼", "raw_ingredients": MEDI,
                                                     "claimed_effects": ["흔적"]}).json()
        assert r["new"]["main_effect"] == "흔적" and r["explain"]["advertised"] == "흔적"
        pid = c.post(f"/api/checks/{r['id']}/decision", json={"decision": "샀어요"}).json()["product_id"]
        assert c.get(f"/api/products/{pid}").json()["claimed_effects"] == ["흔적"]


def test_이름의_단서는_성분이_있을_때만(tmp_path, monkeypatch):
    with client(tmp_path, monkeypatch) as c:
        d = c.post("/api/products/preview", json={"text": MEDI, "name": "잡티 세럼"}).json()
        assert d["advertised"] == "미백·톤" and "'잡티'" in d["why"]
        d = c.post("/api/products/preview", json={"text": "정제수, 글리세린, 페녹시에탄올", "name": "퍼밍 크림"}).json()
        assert d["advertised"] is None and d["name_has_hint"] is True
