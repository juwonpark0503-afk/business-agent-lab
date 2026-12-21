"""6차 시험용 새 10쌍(2026-12-21). data/golden_pairs.json 끝에 split "test6"으로 붙인다.
5차 통과 뒤 사용자 지적(나이아신아마이드가 47% 제품의 대표 성분이라 판정을 끌고 감)으로 대표 성분을 '하는 일에 맞는 성분'으로
바꾸고(B) 커밋해 고정한 뒤 만든다. 나이아신아마이드가 걸린 짝을 일부러 섞었다.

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
    ("겹쳐 보이는 쌍", "구달 청귤 비타C 잡티케어 세럼 알파", "디오디너리 나이아신아마이드 10% + 징크 1%"),
    ("겹쳐 보이는 쌍", "메디힐 마데카소사이드 더마 세럼", "페이보릿 수분조 세럼"),
    ("겹쳐 보이는 쌍", "아누아 피디알엔 히알루론산 캡슐 100 세럼", "에스트라 아토베리어365 세라-히알 속수분 앰플"),
    ("겹쳐 보이는 쌍", "이니스프리 그린티 세라마이드 밀크 에센스", "일리윤 멀티베리어 페이셜 부스터 에센스"),
    ("같은 단계·다른 기능", "넘버즈인 3번 보들보들 모공결세럼", "디오디너리 나이아신아마이드 10% + 징크 1%"),
    ("같은 단계·다른 기능", "토리든 다이브인 저분자 히알루론산 세럼", "아벤느 이드랑스 수분 에센스-인-로션"),
    ("같은 단계·다른 기능", "차앤박 프로폴리스 트리트먼트 앰플 에센스", "셀리맥스 더 리얼 노니 에너지 앰플"),
    ("크림·다른 단계", "닥터지 블랙 스네일 글로우 퍼밍 크림", "셀리맥스 더 비타 A 레티날 샷 타이트닝 듀얼 크림"),
    ("크림·다른 단계", "제로이드 인텐시브 크림", "에스트라 아토베리어365 하이드로 수딩크림"),
    ("크림·다른 단계", "메디큐브 PDRN 핑크 펩타이드 앰플", "메디큐브 PDRN 핑크 콜라겐 캡슐크림"),
]


def main():
    init_db()
    pairs = load_golden()
    if any(p["split"] == "test6" for p in pairs):
        sys.exit("6차 쌍이 이미 있어요.")
    seen = {frozenset((p["a"], p["b"])) for p in pairs}
    with connect() as conn:
        info = analyze_catalog(conn)
    next_id = max(p["id"] for p in pairs) + 1
    for group, a, b in PAIRS:
        assert frozenset((a, b)) not in seen, (a, b)
        for k in (a, b):
            assert info[k]["recognition"] >= config.RECOGNITION_MIN, k
        pairs.append({"id": next_id, "group": f"6차·{group}", "a": a, "b": b, "split": "test6", "label": None})
        next_id += 1
    save_golden(pairs)
    print(f"6차 {len(PAIRS)}쌍을 붙였어요. /golden.html에서 답해 주세요.")


if __name__ == "__main__":
    main()
