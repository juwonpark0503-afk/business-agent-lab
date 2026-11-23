"""프로필 API: 목록 보기, 만들기. 비밀번호 없는 프로필이다."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.db import connect

router = APIRouter(prefix="/api/profiles")


class NewProfile(BaseModel):
    name: str


@router.get("")
def list_profiles():
    with connect() as conn:
        return [dict(r) for r in conn.execute("SELECT id, name FROM profile ORDER BY id")]


@router.post("")
def create_profile(body: NewProfile):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "프로필 이름을 입력해 주세요.")
    with connect() as conn:
        if conn.execute("SELECT 1 FROM profile WHERE name = ?", (name,)).fetchone():
            raise HTTPException(409, "같은 이름의 프로필이 이미 있어요. 다른 이름을 입력해 주세요.")
        cur = conn.execute("INSERT INTO profile (name) VALUES (?)", (name,))
        conn.commit()
        return {"id": cur.lastrowid, "name": name}


# ---- 내보내기 / 가져오기 (JSON 파일) ----
# 제품은 카테고리를 id가 아니라 이름으로 저장한다. 다른 컴퓨터의 DB에서도 읽히게 하기 위해서다.
# 성분 분해(product_ingredient)는 전성분 원문에서 다시 만들 수 있으므로 원문만 담는다.
PRODUCT_FIELDS = ["name", "brand", "price", "volume", "opened_on", "expires_on", "raw_ingredients",
                  "skin_use", "season", "time_of_day", "situations",
                  "remaining_pct", "remaining_set_on", "container", "pao_months"]
# 장부는 제품 id 없이 내용만 담는다(가져온 쪽 DB에서는 id가 달라지므로).
LEDGER_FIELDS = ["entry_on", "kind", "product_name", "amount"]


@router.get("/{profile_id}/export")
def export_profile(profile_id: int):
    with connect() as conn:
        p = conn.execute("SELECT name FROM profile WHERE id = ?", (profile_id,)).fetchone()
        if not p:
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        products = [
            dict(r) for r in conn.execute(
                "SELECT c.name AS category, p." + ", p.".join(PRODUCT_FIELDS) +
                " FROM product p JOIN category c ON c.id = p.category_id WHERE p.profile_id = ?",
                (profile_id,))
        ]
        skin = [dict(r) for r in conn.execute(
            "SELECT recorded_on, skin_type FROM skin_record WHERE profile_id = ? ORDER BY recorded_on", (profile_id,))]
        ledger = [dict(r) for r in conn.execute(
            "SELECT " + ", ".join(LEDGER_FIELDS) + " FROM ledger_entry WHERE profile_id = ? ORDER BY entry_on, id",
            (profile_id,))]
    return {"format": "know-profile", "version": 2, "name": p["name"],
            "products": products, "skin_records": skin, "ledger": ledger}


@router.post("/import")
def import_profile(data: dict):
    if data.get("format") != "know-profile":
        raise HTTPException(400, "(K)now에서 내보낸 파일이 아니에요. 내보내기로 만든 JSON 파일을 선택해 주세요.")
    name = str(data.get("name", "")).strip() or "가져온 프로필"
    with connect() as conn:
        # 이름이 겹치면 기존 프로필을 덮어쓰지 않고 새 이름으로 만든다.
        base, n = name, 1
        while conn.execute("SELECT 1 FROM profile WHERE name = ?", (name,)).fetchone():
            n += 1
            name = f"{base} ({n})"
        pid = conn.execute("INSERT INTO profile (name) VALUES (?)", (name,)).lastrowid
        for pr in data.get("products", []):
            if "skin_use" not in pr:  # 옛 파일: 쓰는 시기가 season_use 하나뿐이었다
                pr = {**pr, "skin_use": pr.get("season_use", "all"), "season": "all", "time_of_day": "both", "situations": ""}
            cat = conn.execute("SELECT id FROM category WHERE name = ?", (pr.get("category"),)).fetchone()
            if not cat:
                raise HTTPException(400, f"카테고리 '{pr.get('category')}'를 알 수 없어요. 파일을 확인해 주세요.")
            conn.execute(
                "INSERT INTO product (profile_id, category_id, " + ", ".join(PRODUCT_FIELDS) + ") VALUES (?,?," +
                ",".join("?" * len(PRODUCT_FIELDS)) + ")",
                (pid, cat["id"], *[pr.get(f, "" if f == "raw_ingredients" else None) for f in PRODUCT_FIELDS]))
        for s in data.get("skin_records", []):
            conn.execute("INSERT INTO skin_record (profile_id, recorded_on, skin_type) VALUES (?,?,?)",
                         (pid, s["recorded_on"], s["skin_type"]))
        ledger = list(data.get("ledger", []))
        # 버전 1 파일의 '참은 돈'은 장부의 '참음'으로 옮긴다.
        for m in data.get("saved_money", []):
            ledger.append({"entry_on": m["checked_on"], "kind": "참음", "product_name": m["product_name"], "amount": m["price"]})
        for e in ledger:
            conn.execute("INSERT INTO ledger_entry (profile_id, " + ", ".join(LEDGER_FIELDS) + ") VALUES (?,?,?,?,?)",
                         (pid, *[e.get(f) for f in LEDGER_FIELDS]))
        conn.commit()
    return {"id": pid, "name": name}
