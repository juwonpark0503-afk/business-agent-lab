"""합격 기준 2: 장바구니 심사. "장바구니 5개의 정답과 에이전트 결과가 어긋나는 경우 0건."

실행: .venv/bin/python scripts/eval_criterion2.py
정답: data/cart_cases.json(사용자가 /cart-answer.html에서 성분까지 보고 고름). 앱 결과: app/routes/cart.py의 review()
(장바구니 화면과 에이전트가 함께 쓰는 함수)에 담은 순서대로 넣은 최종 판정. 기록은 남기지 않는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db import connect, init_db  # noqa: E402
from app.routes.cart import review  # noqa: E402
from app.routes.check import CheckInput  # noqa: E402
from app.routes.golden import analyze_catalog, load_cart_cases  # noqa: E402


def main():
    init_db()
    # --round2: 두 번째 장바구니(data/cart_cases_round2.json).
    # --round3: 세 번째(cart_cases_round3.json, 2026-12-21 정답 기준 규칙을 고정한 뒤 만든 공식 시험)
    # --round4: 네 번째(2026-12-21, 4차 뒤 규칙 두 가지를 고쳐 고정한 뒤 만든 공식 시험)
    rnd = 6 if "--round6" in sys.argv else 5 if "--round5" in sys.argv else 4 if "--round4" in sys.argv else 3 if "--round3" in sys.argv else 2 if "--round2" in sys.argv else 1
    d = load_cart_cases(rnd)
    print(f"장바구니 {rnd}차")
    if any(not it["label"] for it in d["items"]):
        sys.exit("정답이 빈 제품이 있어요. /cart-answer.html에서 먼저 골라 주세요.")
    with connect() as conn:
        info = analyze_catalog(conn)
        shelf = sorted(r["name"] for r in conn.execute("SELECT name FROM product WHERE profile_id = ?", (d["profile_id"],)))
        if d.get("shelf_at_answer") and shelf != d["shelf_at_answer"]:
            print("주의: 정답을 고른 뒤 선반이 바뀌었어요.")
        items = [CheckInput(name=info[it["key"]]["name"], brand=info[it["key"]]["brand"],
                            category=info[it["key"]]["category"], raw_ingredients=info[it["key"]]["raw_ingredients"])
                 for it in d["items"]]
        out = review(conn, d["profile_id"], items)
    miss = 0
    print(f"선반: 프로필 {d['profile_id']}, 제품 {len(shelf)}개\n")
    for it, r in zip(d["items"], out["items"]):
        ok = r["final"] == it["label"]
        miss += not ok
        print(f"  {'O' if ok else 'X'} 정답 {it['label']:4} 앱 {r['final']:4} {r['name']}\n      이유: {r['why']}")
    if rnd >= 4:   # 보조 채점(4차를 풀기 전에 정함): '사지 마(No)인지 아닌지'만 보고 어긋난 수
        miss_no = sum((r["final"] == "No") != (it["label"] == "No") for it, r in zip(d["items"], out["items"]))
        print(f"\n보조: '사지 마인지 아닌지'로 어긋난 경우 {miss_no}건")
    print(f"\n어긋난 경우 {miss}건 → {'통과' if miss == 0 else '미달'} (기준 0건)")


if __name__ == "__main__":
    main()
