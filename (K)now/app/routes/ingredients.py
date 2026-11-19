"""성분 사전 API: 사전 보기, 항목별 확인 남기기, 전성분 읽기 시험."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core.dictionary import analyze
from app.db import connect, load_lookup

router = APIRouter(prefix="/api/ingredients")


@router.get("")
def list_ingredients():
    """사전 전체. 태그·별칭을 함께 담는다."""
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(
            "SELECT id, name_ko, name_en, source, is_uncertain, is_preservative, confirmed, review_note"
            " FROM ingredient ORDER BY id")]
        tags: dict[int, list[str]] = {}
        for r in conn.execute("SELECT it.ingredient_id, t.name FROM ingredient_tag it JOIN tag t ON t.id = it.tag_id"
                              " ORDER BY t.id"):
            tags.setdefault(r["ingredient_id"], []).append(r["name"])
        aliases: dict[int, list[str]] = {}
        for r in conn.execute("SELECT ingredient_id, alias FROM ingredient_alias"):
            aliases.setdefault(r["ingredient_id"], []).append(r["alias"])
    for row in rows:
        row["tags"] = tags.get(row["id"], [])
        row["aliases"] = aliases.get(row["id"], [])
    return rows


class Review(BaseModel):
    confirmed: bool
    note: str = ""


@router.post("/{ingredient_id}/review")
def review(ingredient_id: int, body: Review):
    """사용자가 항목을 확인했는지, 고칠 점이 있는지 남긴다."""
    with connect() as conn:
        cur = conn.execute("UPDATE ingredient SET confirmed = ?, review_note = ? WHERE id = ?",
                           (int(body.confirmed), body.note.strip() or None, ingredient_id))
        if cur.rowcount == 0:
            raise HTTPException(404, "성분을 찾지 못했어요.")
        conn.commit()
    return {"ok": True}


class Text(BaseModel):
    text: str


@router.post("/analyze")
def analyze_text(body: Text):
    """전성분 텍스트를 읽어 사전과 맞춰 본다(저장하지 않음)."""
    with connect() as conn:
        lookup, preservatives = load_lookup(conn)
        names = {r["id"]: r["name_ko"] for r in conn.execute("SELECT id, name_ko FROM ingredient")}
    items = analyze(body.text, lookup, preservatives)
    if not items:
        raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
    for it in items:
        it["name_ko"] = names.get(it["ingredient_id"])  # None이면 미분류
    return items
