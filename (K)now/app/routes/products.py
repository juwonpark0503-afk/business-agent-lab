"""제품 API: 전성분 미리 읽기, 선반에 올리기, 선반 보기, 남은 양 조절, 선반에서 내리기."""
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import config
from app.core.dictionary import analyze, find
from app.core.overlap import effect_profile, main_effect, recommend_season
from app.db import connect, load_lookup, load_tags

router = APIRouter(prefix="/api")

SEASONS = {"dry": "건조할 때용", "oily": "유분 많을 때용", "all": "연중"}
CONTAINERS = {"크림": ["단지", "튜브"]}  # 카테고리별로 고를 수 있는 용기. 없으면 기본 모양 하나


def _read(conn, text: str):
    """전성분 텍스트를 읽어 성분 목록, 효능 분포, 주력 효능, 쓰는 시기 추천을 만든다."""
    lookup, preservatives = load_lookup(conn)
    tags = load_tags(conn)
    items = analyze(text, lookup, preservatives)
    profile = effect_profile(items, tags)
    return items, tags, profile


def _sorted_effects(profile: dict[str, float]) -> list[dict]:
    return [{"name": e, "weight": w} for e, w in sorted(profile.items(), key=lambda x: -x[1])]


class Text(BaseModel):
    text: str


@router.post("/products/preview")
def preview(body: Text):
    """등록 전에 전성분을 읽어 보여준다(저장하지 않음). 쓰는 시기 추천도 여기서 한다."""
    with connect() as conn:
        items, tags, profile = _read(conn, body.text)
    if not items:
        raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
    return {
        "count": len(items),
        "unknown": sum(1 for it in items if it["ingredient_id"] is None),
        "main_effect": main_effect(profile),
        "effects": _sorted_effects(profile),
        "season": recommend_season(items, tags),
        # 핵심 성분 농도를 고를 때 쓸 이름(사전에서 찾은 성분만)
        "known_names": [it["raw_name"] for it in items if it["ingredient_id"] is not None],
    }


class Concentration(BaseModel):
    ingredient: str   # 성분 이름(전성분에 적힌 그대로나 사전 이름)
    percent: float


class NewProduct(BaseModel):
    category: str
    name: str
    brand: str = ""
    price: int | None = None
    volume: str = ""
    opened_on: str | None = None
    expires_on: str | None = None
    remaining_pct: int | None = None
    season_use: str = "all"
    container: str | None = None
    raw_ingredients: str
    concentrations: list[Concentration] = []


def _check_date(value: str | None, label: str) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(400, f"{label}을 읽지 못했어요. 날짜를 달력에서 골라 주세요.")


@router.post("/profiles/{profile_id}/products")
def create_product(profile_id: int, body: NewProduct):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "제품명을 입력해 주세요.")
    if body.season_use not in SEASONS:
        raise HTTPException(400, "쓰는 시기를 골라 주세요.")
    if body.remaining_pct is not None and not 0 <= body.remaining_pct <= 100:
        raise HTTPException(400, "남은 양은 0에서 100 사이로 정해 주세요.")
    container = body.container if body.container in CONTAINERS.get(body.category, []) else None
    opened = _check_date(body.opened_on, "개봉일")
    expires = _check_date(body.expires_on, "사용 기한")
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        cat = conn.execute("SELECT id FROM category WHERE name = ?", (body.category,)).fetchone()
        if not cat:
            raise HTTPException(400, "카테고리를 골라 주세요.")
        lookup, preservatives = load_lookup(conn)
        items = analyze(body.raw_ingredients, lookup, preservatives)
        if not items:
            raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
        pid = conn.execute(
            "INSERT INTO product (profile_id, category_id, name, brand, price, volume, opened_on, expires_on,"
            " season_use, raw_ingredients, remaining_pct, remaining_set_on, container)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (profile_id, cat["id"], name, body.brand.strip() or None, body.price, body.volume.strip() or None,
             opened, expires, body.season_use, body.raw_ingredients,
             body.remaining_pct, date.today().isoformat() if body.remaining_pct is not None else None, container),
        ).lastrowid
        conn.executemany(
            "INSERT INTO product_ingredient (product_id, position, raw_name, ingredient_id, below_1pct) VALUES (?,?,?,?,?)",
            [(pid, it["position"], it["raw_name"], it["ingredient_id"], int(it["below_1pct"])) for it in items])
        # 핵심 성분 농도(아는 경우만): 이 제품 전성분에 있는 성분만 저장한다
        for c in body.concentrations:
            ing = find(lookup, c.ingredient)
            if ing is None or ing not in {it["ingredient_id"] for it in items}:
                raise HTTPException(400, f"'{c.ingredient}'을 전성분에서 찾지 못했어요. 전성분에 적힌 이름으로 골라 주세요.")
            conn.execute("INSERT INTO product_concentration (product_id, ingredient_id, percent) VALUES (?,?,?)",
                         (pid, ing, c.percent))
        conn.commit()
    return {"id": pid}


def estimate_remaining(row, today: date) -> tuple[int, bool]:
    """남은 양(%)과 추정 여부. 직접 조절한 값이 있으면 그 값,
    없으면 개봉일~사용 기한 사이에서 지난 날만큼 줄었다고 추정한다. 둘 다 모르면 가득(100)."""
    if row["remaining_pct"] is not None:
        return row["remaining_pct"], False
    if row["opened_on"] and row["expires_on"]:
        start, end = date.fromisoformat(row["opened_on"]), date.fromisoformat(row["expires_on"])
        if end > start:
            used = (today - start).days / (end - start).days
            return max(0, min(100, round(100 * (1 - used)))), True
    return 100, True


@router.get("/profiles/{profile_id}/products")
def list_products(profile_id: int):
    """선반에 그릴 제품 목록. 주력 효능(액체 색), 남은 양, 사용 기한까지 남은 날을 함께 준다."""
    today = date.today()
    with connect() as conn:
        tags = load_tags(conn)
        rows = conn.execute(
            "SELECT p.*, c.name AS category FROM product p JOIN category c ON c.id = p.category_id"
            " WHERE p.profile_id = ? ORDER BY c.id, p.id", (profile_id,)).fetchall()
        result = []
        for r in rows:
            items = [dict(x) for x in conn.execute(
                "SELECT position, ingredient_id, below_1pct FROM product_ingredient WHERE product_id = ? ORDER BY position",
                (r["id"],))]
            profile = effect_profile(items, tags)
            remaining, estimated = estimate_remaining(r, today)
            days_left = (date.fromisoformat(r["expires_on"]) - today).days if r["expires_on"] else None
            result.append({
                "id": r["id"], "name": r["name"], "brand": r["brand"], "category": r["category"],
                "container": r["container"], "price": r["price"], "volume": r["volume"],
                "opened_on": r["opened_on"], "expires_on": r["expires_on"],
                "season_use": r["season_use"], "season_label": SEASONS[r["season_use"]],
                "main_effect": main_effect(profile), "effects": _sorted_effects(profile)[:3],
                "remaining": remaining, "remaining_estimated": estimated,
                "days_left": days_left,
                "expiry_soon": days_left is not None and days_left <= config.EXPIRY_SOON_DAYS,
            })
    return result


class Remaining(BaseModel):
    pct: int


@router.patch("/products/{product_id}/remaining")
def set_remaining(product_id: int, body: Remaining):
    """제품 상세에서 남은 양을 직접 조절한다. 조절한 날짜도 남긴다(예상 소진일 계산에 쓴다)."""
    if not 0 <= body.pct <= 100:
        raise HTTPException(400, "남은 양은 0에서 100 사이로 정해 주세요.")
    with connect() as conn:
        cur = conn.execute("UPDATE product SET remaining_pct = ?, remaining_set_on = ? WHERE id = ?",
                           (body.pct, date.today().isoformat(), product_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "제품을 찾지 못했어요.")
        conn.commit()
    return {"ok": True}


@router.delete("/products/{product_id}")
def delete_product(product_id: int):
    """잘못 올린 제품을 선반에서 내린다. (다 쓴 제품의 '비움' 기록은 장부 단계에서 따로 만든다.)"""
    with connect() as conn:
        conn.execute("DELETE FROM product_ingredient WHERE product_id = ?", (product_id,))
        conn.execute("DELETE FROM product_concentration WHERE product_id = ?", (product_id,))
        conn.execute("UPDATE ledger_entry SET product_id = NULL WHERE product_id = ?", (product_id,))
        conn.execute("UPDATE check_result SET closest_product_id = NULL WHERE closest_product_id = ?", (product_id,))
        cur = conn.execute("DELETE FROM product WHERE id = ?", (product_id,))
        if cur.rowcount == 0:
            raise HTTPException(404, "제품을 찾지 못했어요.")
        conn.commit()
    return {"ok": True}
