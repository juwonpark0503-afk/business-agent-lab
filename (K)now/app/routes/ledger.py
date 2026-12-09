"""장부 API(명세 기능 6·8): 들임·비움·참음 내역과 요약.

돈은 모두 '산 가격 그대로' 센다(2026-12-10 사용자 결정). 남은 양이 절반이어도 선반에 있는 동안은 산 가격 전체가
묶여 있다고 보고, 들임이면 선반 총액이 그만큼 늘고 비움이면 그만큼 준다. 참음은 선반 총액과 상관없다.
"""
from fastapi import APIRouter, HTTPException

from app.core import config
from app.db import connect
from app.routes.products import load_owned

router = APIRouter(prefix="/api")

# 장부 한 줄이 선반 총액을 바꾸는 방향
BALANCE_SIGN = {"들임": 1, "비움": -1, "참음": 0}


def running_balance(entries: list[dict]) -> list[dict]:
    """날짜순(오래된 것부터) 장부 줄마다 그때의 선반 총액을 붙인다."""
    total = 0
    result = []
    for e in entries:
        total += BALANCE_SIGN[e["kind"]] * e["amount"]
        result.append({**e, "balance": total})
    return result


def summarize(products: list[dict], entries: list[dict]) -> dict:
    """장부 맨 위 요약: 묶인 돈, 잠자는 자산, 참은 돈, 효능별 편중, 사용 기한 임박."""
    priced = [p for p in products if p["price"] is not None]
    asleep = [p for p in products if p["asleep"]]
    # 효능별 묶인 돈(기능 8): 제품 가격을 주력 효능에 귀속. 금액이 큰 효능부터
    by_effect: dict[str | None, int] = {}
    for p in priced:
        by_effect[p["main_effect"]] = by_effect.get(p["main_effect"], 0) + p["price"]
    soon = sorted((p for p in products if p["expiry_soon"]), key=lambda p: p["days_left"])
    return {
        "tied": sum(p["price"] for p in priced),
        "unpriced": len(products) - len(priced),          # 가격을 몰라서 빼고 센 제품 수
        "asleep_count": len(asleep),
        "asleep_amount": sum(p["price"] or 0 for p in asleep),
        "saved": sum(e["amount"] for e in entries if e["kind"] == "참음"),
        "saved_count": sum(1 for e in entries if e["kind"] == "참음"),
        "by_effect": [{"effect": k, "amount": v} for k, v in sorted(by_effect.items(), key=lambda x: -x[1]) if v > 0],
        "expiring": [{"name": p["name"], "brand": p["brand"], "use_by": p["use_by"], "days_left": p["days_left"]}
                     for p in soon],
        "expiry_soon_days": config.EXPIRY_SOON_DAYS,
    }


@router.get("/profiles/{profile_id}/ledger")
def ledger(profile_id: int):
    """장부 화면: 요약과 내역(최근 것이 위). 각 줄에 그때의 선반 총액을 붙인다."""
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        entries = [dict(r) for r in conn.execute(
            "SELECT id, entry_on, kind, product_name, amount FROM ledger_entry WHERE profile_id = ?"
            " ORDER BY entry_on, id", (profile_id,))]
        products = load_owned(conn, profile_id)
    return {"summary": summarize(products, entries), "entries": list(reversed(running_balance(entries)))}
