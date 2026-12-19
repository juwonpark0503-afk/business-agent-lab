"""정답 데이터(제안서 합격 기준 1: 판정 정확도).

정답 30쌍은 data/golden_pairs.json에 있다. 쌍은 scripts/make_golden_pairs.py가 data/products.txt(올리브영 전성분 목록)에서
제안서 구성대로 고르고, 20쌍(tune, 기준값 조정용)과 10쌍(test, 검증용)으로 미리 나눈다.
정답은 사용자가 /golden.html에서 쌍마다 "안 살 것 같아(No) / 차이 알고 살 수도(Know) / 살 것 같아(Now)"로 고른다.
사용자가 답을 고를 때 앱의 판정·유사도는 보여 주지 않는다(정답이 앱 쪽으로 끌려가지 않게).
"""
import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import overlap
from app.core.dictionary import analyze
from app.db import connect, load_hero_keywords, load_lookup, load_roles, load_tags
from app.routes.catalog import load_products_txt
from app.routes.products import advertise, key_ingredient_lines, recommend_use

router = APIRouter(prefix="/api")

GOLDEN_JSON = Path(__file__).resolve().parents[2] / "data" / "golden_pairs.json"
LABELS = ("No", "Know", "Now")


def catalog_key(p: dict) -> str:
    """제품 전성분 목록에서 제품을 가리키는 열쇠: '브랜드 제품명'(정리한 이름)."""
    return f"{p['brand']} {p['name']}"


def analyze_catalog(conn) -> dict[str, dict]:
    """제품 전성분 목록의 제품마다 비교(overlap.compare)와 화면에 필요한 내용을 계산한다. 열쇠는 catalog_key."""
    lookup, preservatives = load_lookup(conn)
    tags, roles = load_tags(conn), load_roles(conn)
    heroes = load_hero_keywords()
    out = {}
    for p in load_products_txt():
        items = analyze(p["raw_ingredients"], lookup, preservatives)
        if not items:
            continue
        adv = advertise(p["name"], [], items, tags)
        profile = overlap.effect_profile(items, tags, adv["effects"])
        use = recommend_use(conn, items, tags, adv["effects"], p["name"])
        out[catalog_key(p)] = {
            "brand": p["brand"], "name": p["name"], "category": p["category"], "source": p.get("source"),
            "raw_ingredients": p["raw_ingredients"], "heroes": overlap.name_heroes(p["name"], heroes),
            "items": items, "tags_of": tags, "skin_use": use["skin_use"], "advertised": adv["effects"],
            "main_effect": overlap.product_main_effect(items, tags, profile, adv["effects"]),
            "recognition": overlap.recognition(items),
            "key_ingredients": [k["name"] for k in key_ingredient_lines(items, tags, roles)][:3],
        }
    return out


def load_golden() -> list[dict]:
    return json.loads(GOLDEN_JSON.read_text(encoding="utf-8")) if GOLDEN_JSON.exists() else []


def save_golden(pairs: list[dict]) -> None:
    GOLDEN_JSON.write_text(json.dumps(pairs, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


@router.get("/golden")
def list_golden():
    """정답 입력 화면: 쌍마다 두 제품의 이름·카테고리·주력 효능·대표 성분과 지금 고른 정답. 앱의 판정은 주지 않는다."""
    with connect() as conn:
        info = analyze_catalog(conn)
    show = lambda k: {key: info[k][key] for key in ("brand", "name", "category", "main_effect", "key_ingredients",
                                                     "raw_ingredients", "source")}
    return [{"id": g["id"], "a": show(g["a"]), "b": show(g["b"]), "label": g.get("label")}
            for g in load_golden() if g["a"] in info and g["b"] in info]


class Label(BaseModel):
    label: str | None  # "No" / "Know" / "Now", 지우려면 None


@router.post("/golden/{pair_id}")
def set_label(pair_id: int, body: Label):
    """정답 하나를 저장한다(파일 data/golden_pairs.json)."""
    if body.label is not None and body.label not in LABELS:
        raise HTTPException(400, "정답은 No, Know, Now 중 하나예요.")
    pairs = load_golden()
    for g in pairs:
        if g["id"] == pair_id:
            g["label"] = body.label
            save_golden(pairs)
            return {"ok": True}
    raise HTTPException(404, "그 쌍을 찾지 못했어요.")
