"""5차 시험용 새 10쌍(2026-12-21). data/golden_pairs.json 끝에 split "test5"로 붙인다.
4차 뒤 규칙 두 가지를 고치고(레티노이드 = 주름, 단계가 달라도 이름의 핵심 성분이 같으면 Know) 커밋해 고정한 뒤 만든다.

정답 기준(docs/정답-기준.md)과 규칙(config.VERDICT_RULE = "guide")을 먼저 커밋해 고정한 뒤 만든다.
앱 판정은 보지 않고 제품 이름만 보고 골랐다. 장바구니 2차에서 사전에 없는 성분이 많은 제품이 '보류'가 된 일이 있어
인식률이 RECOGNITION_MIN(70%) 이상인 제품만 쓴다. 앞의 50쌍과 겹치지 않는다. 사용자는 정답 기준대로, 성분까지 보고 답한다.
구성: 이름으로 겹쳐 보이는 쌍 4 / 같은 단계·이름으로 다른 기능 3 / 크림·바르는 단계가 다른 쌍 3.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import analyze_catalog, load_golden, save_golden  # noqa: E402

# (무리, 가진 것, 살 것)
PAIRS = [
    ("겹쳐 보이는 쌍", "메디힐 마데카소사이드 더마 세럼", "아비브 어성초 테카 캡슐 세럼 카밍 드롭"),
    ("겹쳐 보이는 쌍", "넘버즈인 5번 글루타치온C 흔적 앰플", "이지듀 기미잡티앰플"),
    ("겹쳐 보이는 쌍", "에스트라 아토베리어365 크림", "피지오겔 DMT 페이셜 크림"),
    ("겹쳐 보이는 쌍", "차앤박 프로폴리스 에너지 액티브 앰플", "셀리맥스 더 리얼 노니 에너지 앰플"),
    ("같은 단계·다른 기능", "구달 청귤 비타C 잡티케어 세럼 알파", "토리든 다이브인 저분자 히알루론산 세럼"),
    ("같은 단계·다른 기능", "VT 피디알엔 에센스 100", "세포랩 바이오제닉 에센스 90%"),
    ("같은 단계·다른 기능", "닥터지 블랙 스네일 글로우 퍼밍 크림", "닥터지 레드블레미쉬 클리어 수딩크림 EX"),
    ("크림·다른 단계", "더마팩토리 나이아신아마이드 20% 세럼", "아누아 피디알엔 히알루론산 100 수분 크림"),
    ("크림·다른 단계", "스킨1004 마다가스카르 센텔라 앰플", "토리든 다이브인 저분자 히알루론산 수딩 크림"),
    ("크림·다른 단계", "이니스프리 그린티 세라마이드 밀크 에센스", "에스트라 아토베리어365 크림"),
]


def main():
    init_db()
    pairs = load_golden()
    if any(p["split"] == "test5" for p in pairs):
        sys.exit("5차 쌍이 이미 있어요.")
    seen = {frozenset((p["a"], p["b"])) for p in pairs}
    with connect() as conn:
        info = analyze_catalog(conn)
    next_id = max(p["id"] for p in pairs) + 1
    for group, a, b in PAIRS:
        assert frozenset((a, b)) not in seen, (a, b)
        for k in (a, b):
            assert info[k]["recognition"] >= config.RECOGNITION_MIN, k
        pairs.append({"id": next_id, "group": f"5차·{group}", "a": a, "b": b, "split": "test5", "label": None})
        next_id += 1
    save_golden(pairs)
    print(f"5차 {len(PAIRS)}쌍을 붙였어요. /golden.html에서 답해 주세요.")


if __name__ == "__main__":
    main()
