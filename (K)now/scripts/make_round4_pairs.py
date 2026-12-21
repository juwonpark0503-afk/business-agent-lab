"""4차 시험용 새 10쌍(2026-12-21). data/golden_pairs.json 끝에 split "test4"로 붙인다.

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
    ("겹쳐 보이는 쌍", "리덴스 톤앤스팟 코렉터 앰플", "이지듀 기미잡티앰플"),
    ("겹쳐 보이는 쌍", "웰라쥬 리얼 히알루로닉 블루 100 앰플", "페이보릿 수분조 세럼"),
    ("겹쳐 보이는 쌍", "아비브 어성초 테카 캡슐 세럼 카밍 드롭", "스킨1004 마다가스카르 센텔라 앰플"),
    ("겹쳐 보이는 쌍", "프리메라 오가니언스 워터리 에센스", "아벤느 이드랑스 수분 에센스-인-로션"),
    ("같은 단계·다른 기능", "넘버즈인 3번 보들보들 모공결세럼", "아이오페 레티놀 레티젝션 세럼"),
    ("같은 단계·다른 기능", "앰플엔 세라마이드샷 보습장벽 앰플", "셀리맥스 더 리얼 노니 에너지 앰플"),
    ("같은 단계·다른 기능", "라운드랩 자작나무 수분 크림", "닥터엘시아 345 릴리프 크림"),
    ("크림·다른 단계", "제로이드 수딩 크림", "닥터지 레드블레미쉬 클리어 수딩크림 EX"),
    ("크림·다른 단계", "아누아 피디알엔 히알루론산 100 수분 크림", "메디큐브 PDRN 핑크 펩타이드 앰플"),
    ("크림·다른 단계", "아이오페 레티놀 레티젝션 세럼", "셀리맥스 더 비타 A 레티날 샷 타이트닝 듀얼 크림"),
]


def main():
    init_db()
    pairs = load_golden()
    if any(p["split"] == "test4" for p in pairs):
        sys.exit("4차 쌍이 이미 있어요.")
    seen = {frozenset((p["a"], p["b"])) for p in pairs}
    with connect() as conn:
        info = analyze_catalog(conn)
    next_id = max(p["id"] for p in pairs) + 1
    for group, a, b in PAIRS:
        assert frozenset((a, b)) not in seen, (a, b)
        for k in (a, b):
            assert info[k]["recognition"] >= config.RECOGNITION_MIN, k
        pairs.append({"id": next_id, "group": f"4차·{group}", "a": a, "b": b, "split": "test4", "label": None})
        next_id += 1
    save_golden(pairs)
    print(f"4차 {len(PAIRS)}쌍을 붙였어요. /golden.html에서 답해 주세요.")


if __name__ == "__main__":
    main()
