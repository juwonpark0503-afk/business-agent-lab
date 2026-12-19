"""장부 API(명세 기능 6·8): 들임·비움·참음 내역과 요약.

돈은 모두 '산 가격 그대로' 센다(2026-12-10 사용자 결정. 남은 양 비율로 깎지 않는다).
2026-12-19 사용자 결정으로 정리: '묶인 돈' 대신 '산 금액'(지금 선반 제품의 산 가격 합, 다 써서 내린 제품은 빠짐),
참은 돈은 '아낀 돈', 효능별로는 제품 목록(제품은 주력 효능 한 곳에만), 내역의 '선반 총액' 칸은 뺌.
"""
from fastapi import APIRouter, HTTPException

from app.core import config
from app.db import connect
from app.routes.products import load_owned

router = APIRouter(prefix="/api")

def summarize(products: list[dict], entries: list[dict]) -> dict:
    """장부 맨 위 요약: 산 금액, 잠자는 제품, 아낀 돈, 효능별 제품, 사용 기한 임박."""
    priced = [p for p in products if p["price"] is not None]
    asleep = [p for p in products if p["asleep"]]
    # 효능별 제품(기능 8): 제품은 주력 효능(병 색) 한 곳에만 넣는다(사용자: "3번 세럼을 수분관리 하려고 사는 사람은 없어").
    # 금액은 가격을 아는 제품만 더한다. 제품이 많은 효능부터
    groups: dict[str | None, dict] = {}
    for p in products:
        g = groups.setdefault(p["main_effect"], {"effect": p["main_effect"], "count": 0, "amount": 0, "products": []})
        g["count"] += 1
        g["amount"] += p["price"] or 0
        g["products"].append({"id": p["id"], "name": p["name"], "brand": p["brand"]})
    soon = sorted((p for p in products if p["expiry_soon"]), key=lambda p: p["days_left"])
    return {
        "bought": sum(p["price"] for p in priced),
        "unpriced": len(products) - len(priced),          # 가격을 몰라서 빼고 센 제품 수
        "asleep_count": len(asleep),
        "asleep_amount": sum(p["price"] or 0 for p in asleep),
        "saved": sum(e["amount"] for e in entries if e["kind"] == "참음"),
        "saved_count": sum(1 for e in entries if e["kind"] == "참음"),
        "by_effect": sorted(groups.values(), key=lambda g: (-g["count"], -g["amount"])),
        "expiring": [{"name": p["name"], "brand": p["brand"], "use_by": p["use_by"], "days_left": p["days_left"]}
                     for p in soon],
        "expiry_soon_days": config.EXPIRY_SOON_DAYS,
    }


@router.get("/profiles/{profile_id}/ledger")
def ledger(profile_id: int):
    """장부 화면: 요약과 내역(최근 것이 위)."""
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        entries = [dict(r) for r in conn.execute(
            "SELECT id, entry_on, kind, product_name, amount FROM ledger_entry WHERE profile_id = ?"
            " ORDER BY entry_on, id", (profile_id,))]
        products = load_owned(conn, profile_id)
    return {"summary": summarize(products, entries), "entries": list(reversed(entries))}
