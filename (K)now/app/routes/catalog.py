"""제품 찾기(2026-12-19 사용자 요청).

누군가(어느 프로필이든) 한 번 올리거나 확인한 제품은 다음부터 이름으로 찾아 전성분을 불러온다.
쇼핑몰이나 다른 사이트에서 긁어오지 않는다. 이 앱에 사용자가 직접 넣은 데이터만 쓴다.
찾는 곳: 선반 제품(product), 확인 기록(check_result), 제품 전성분 목록(data/products.txt, 2026-12-20 사용자가 준 파일).
가격·날짜 같은 개인 정보는 돌려주지 않는다.
"""
import re
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter

from app.db import connect
from app.routes.products import clean_name

PRODUCTS_TXT = Path(__file__).resolve().parents[2] / "data" / "products.txt"

router = APIRouter(prefix="/api")

LIMIT = 8  # 한 번에 보여줄 후보 수


def _plain(text: str | None) -> str:
    """띄어쓰기와 대소문자를 무시하고 비교한다. 예: "넘버즈인 3번" -> "넘버즈인3번" """
    return (text or "").replace(" ", "").lower()


@lru_cache
def load_products_txt() -> list[dict]:
    """data/products.txt를 읽는다. 형식: '#출처: 주소 / 날짜' 줄 다음에 '제품명|브랜드|카테고리|가격|전성분'.
    앱에 있는 카테고리(세럼·앰플·에센스·크림)만 쓴다(토너는 카테고리를 늘리지 않기로 해서 뺀다)."""
    if not PRODUCTS_TXT.exists():
        return []
    with connect() as conn:
        categories = {r["name"] for r in conn.execute("SELECT name FROM category")}
    found, source = [], None
    for line in PRODUCTS_TXT.read_text(encoding="utf-8").splitlines():
        if line.startswith("#출처:"):
            source = line[len("#출처:"):].split(" / ")[0].strip()
            continue
        if not line.strip() or line.startswith("#"):
            continue
        name, brand, category, price, ingredients = line.split("|", 4)
        if category not in categories:
            continue
        volume = re.search(r"\d+(\.\d+)?\s*(ml|g)", name, re.I)
        found.append({"name": clean_name(name), "brand": brand, "category": category, "container": None,
                      "volume": volume.group().replace(" ", "") if volume else "", "raw_ingredients": ingredients,
                      "claimed_effects": "", "source": source})
    return found


@router.get("/catalog")
def search_catalog(q: str = ""):
    """브랜드나 제품명에 q가 들어 있는 제품. 같은 브랜드+이름은 하나만(선반 제품, 최근 것 먼저)."""
    words = q.split()
    if not words:
        return []
    with connect() as conn:
        rows = conn.execute(
            "SELECT 0 AS kind, p.id, p.name, p.brand, c.name AS category, p.container, p.volume, p.raw_ingredients,"
            " p.claimed_effects FROM product p JOIN category c ON c.id = p.category_id"
            " UNION ALL"
            " SELECT 1, cr.id, cr.product_name, cr.brand, c.name, cr.container, cr.volume, cr.raw_ingredients,"
            " cr.claimed_effects FROM check_result cr JOIN category c ON c.id = cr.category_id"
            " ORDER BY 1, 2 DESC").fetchall()  # 선반 제품 먼저, 최근 것 먼저
    found, seen = [], set()
    for r in [*rows, *load_products_txt()]:  # 이 앱에 넣은 제품 먼저, 그다음 제품 전성분 목록
        whole = _plain(r["brand"]) + _plain(r["name"])
        # 낱말마다 들어 있는지 본다: "넘버즈인 모공"은 브랜드와 이름에 나뉘어 있어도 찾는다
        if not r["raw_ingredients"] or not all(_plain(w) in whole for w in words):
            continue
        # 브랜드와 이름을 붙여서 같은 제품인지 본다: 브랜드 칸이 없던 때 "넘버즈인 5번 …"을 이름에 다 적은 기록도 같은 제품
        if whole in seen:
            continue
        seen.add(whole)
        found.append({"name": r["name"], "brand": r["brand"], "category": r["category"], "container": r["container"],
                      "volume": r["volume"], "raw_ingredients": r["raw_ingredients"],
                      "claimed_effects": [x for x in (r["claimed_effects"] or "").split(",") if x]})
        if len(found) >= LIMIT:
            break
    return found
