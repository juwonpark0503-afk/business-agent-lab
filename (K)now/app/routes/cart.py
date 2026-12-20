"""장바구니 심사(제출한 제안서: "장바구니에 담은 제품은 한꺼번에 심사", 합격 기준 2).

장바구니의 제품마다
1) 내 선반과 비교한다(확인하기와 같은 판정 함수 check.evaluate).
2) 장바구니의 다른 제품과도 비교한다. 장바구니 안에서 둘이 No로 겹치면 뒤에 담은 제품을 '장바구니 안에서 겹침'으로 본다
   (먼저 담은 제품을 남긴다. 둘 다 사면 같은 기능을 두 번 사는 것이라서).
3) 최종 판정 = 선반 판정과 장바구니 안 판정 중 더 강한 것(No > Know > Now). 인식률이 낮으면 '보류'.
숫자(유사도·금액)는 모두 파이썬 함수가 계산한다. 기록은 남기지 않는다(심사만).
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import overlap
from app.db import connect
from app.routes.check import CheckInput, evaluate

router = APIRouter(prefix="/api")

ADVICE = {"No": "사지 마세요", "Know": "차이를 알고 사세요", "Now": "사도 돼요", "보류": "전성분을 다시 넣어 주세요"}
MAX_ITEMS = 10


class Cart(BaseModel):
    items: list[CheckInput]


def label_of(body: CheckInput) -> str:
    return f"{body.brand} {body.name}".strip() if body.brand else body.name


def review(conn, profile_id: int, items: list[CheckInput]) -> dict:
    """장바구니를 심사한다. 반환: 제품별 결과와 요약(살 것·안 살 것·아낄 수 있는 돈)."""
    if not items:
        raise HTTPException(400, "장바구니에 제품을 하나 이상 담아 주세요.")
    if len(items) > MAX_ITEMS:
        raise HTTPException(400, f"장바구니는 한 번에 {MAX_ITEMS}개까지 심사해요.")
    results = []
    for i, body in enumerate(items):
        out = evaluate(conn, profile_id, body)
        row = {"index": i, "name": label_of(body), "category": body.category, "price": body.price,
               "shelf_verdict": out["verdict"], "recognition": out.get("recognition"),
               "why": out.get("why") or out.get("sentence"),
               "closest": out["closest"]["name"] if out.get("closest") else None,
               "in_cart": None, "_compare": out.get("_compare")}
        # 앞에 담은 장바구니 제품과 비교: 가장 강한 판정 하나
        if row["_compare"]:
            for prev in results:
                if not prev["_compare"]:
                    continue
                c = overlap.compare(row["_compare"], prev["_compare"])
                if row["in_cart"] is None or overlap.VERDICT_ORDER[c["verdict"]] > overlap.VERDICT_ORDER[row["in_cart"]["verdict"]]:
                    row["in_cart"] = {"verdict": c["verdict"], "with": prev["name"],
                                      "similarity": round(c["similarity"] * 100), "why": c["why"]}
        # 최종 판정: 선반 판정과 장바구니 안 판정 중 강한 쪽
        final = row["shelf_verdict"]
        if final != "보류" and row["in_cart"] and \
                overlap.VERDICT_ORDER[row["in_cart"]["verdict"]] > overlap.VERDICT_ORDER[final]:
            final = row["in_cart"]["verdict"]
            row["why"] = f"장바구니의 {row['in_cart']['with']}와(과) 겹쳐요. {row['in_cart']['why']}"
        elif final != "보류" and row["in_cart"] and row["in_cart"]["verdict"] == "No":
            row["why"] = f"{row['why']} 장바구니의 {row['in_cart']['with']}와(과)도 겹쳐요."
        row["final"] = final
        row["advice"] = ADVICE[final]
        results.append(row)
    for r in results:
        r.pop("_compare")
    buy = [r for r in results if r["final"] in ("Now", "Know")]
    skip = [r for r in results if r["final"] == "No"]
    return {"items": results, "summary": {
        "buy": len(buy), "skip": len(skip), "hold": sum(r["final"] == "보류" for r in results),
        "saved": sum(r["price"] or 0 for r in skip),  # '사지 마세요' 제품 가격 합 = 아낄 수 있는 돈
        "unpriced_skip": sum(r["price"] is None for r in skip)}}


@router.post("/profiles/{profile_id}/cart")
def review_cart(profile_id: int, cart: Cart):
    """장바구니 심사 화면: 담은 제품을 한꺼번에 판정한다(기록하지 않는다)."""
    with connect() as conn:
        return review(conn, profile_id, cart.items)
