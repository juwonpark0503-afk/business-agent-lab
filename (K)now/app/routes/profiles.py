"""프로필 API: 목록 보기, 만들기, 피부 상태 기록, 내보내기·가져오기. 비밀번호 없는 프로필이다."""
import json
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import config
from app.core.config import SKIN_TYPES
from app.db import backfill_ledger, connect, latest_skin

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


# ---- 피부 상태 기록 (명세 기능 5) ----
# 피부 타입은 계절 따라 바뀌므로 날짜별로 쌓는다. 모든 분석(휴면 판단 등)은 가장 최근 기록을 쓴다.


class SkinRecord(BaseModel):
    skin_type: str
    conditions: dict[str, str] = {}  # 지금 피부 상태 -> 정도. 예: {"트러블": "조금"}. 없으면 비움


def _skin_out(r) -> dict:
    conditions = json.loads(r["conditions"]) if r["conditions"] else {}
    return {"recorded_on": r["recorded_on"], "skin_type": r["skin_type"], "conditions": conditions,
            # 상태에 맞는 한 줄 도움말(선반 맨 위). 예: 따갑고 건조함 -> 속건조엔 수분 먼저
            "tips": [config.CONDITION_TIPS[c] for c in conditions if c in config.CONDITION_TIPS]}


@router.get("/{profile_id}/skin")
def get_skin(profile_id: int):
    """가장 최근 피부 기록. 기록이 없으면 null."""
    with connect() as conn:
        r = latest_skin(conn, profile_id)
    return _skin_out(r) if r else None


@router.post("/{profile_id}/skin")
def add_skin(profile_id: int, body: SkinRecord):
    """오늘 피부 타입과 지금 피부 상태(정도 포함)를 기록한다. 같은 날 다시 고르면 그날 기록을 바꾼다(하루에 하나)."""
    if body.skin_type not in SKIN_TYPES:
        raise HTTPException(400, "피부 타입은 건성, 복합성, 지성 중에서 골라 주세요.")
    for name, level in body.conditions.items():
        if name not in config.SKIN_CONDITIONS or level not in config.CONDITION_LEVELS:
            raise HTTPException(400, "피부 상태는 목록에서 고르고, 정도는 조금·보통·심함 중에서 골라 주세요.")
    # 목록 순서대로 저장한다(화면에 늘 같은 순서로 보이게)
    conditions = json.dumps({k: body.conditions[k] for k in config.SKIN_CONDITIONS if k in body.conditions},
                            ensure_ascii=False) if body.conditions else None
    today = date.today().isoformat()
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        cur = conn.execute("UPDATE skin_record SET skin_type = ?, conditions = ? WHERE profile_id = ? AND recorded_on = ?",
                           (body.skin_type, conditions, profile_id, today))
        if cur.rowcount == 0:
            conn.execute("INSERT INTO skin_record (profile_id, recorded_on, skin_type, conditions) VALUES (?,?,?,?)",
                         (profile_id, today, body.skin_type, conditions))
        conn.commit()
        return _skin_out(latest_skin(conn, profile_id))


# ---- 내보내기 / 가져오기 (JSON 파일) ----
# 제품은 카테고리를 id가 아니라 이름으로 저장한다. 다른 컴퓨터의 DB에서도 읽히게 하기 위해서다.
# 성분 분해(product_ingredient)는 전성분 원문에서 다시 만들 수 있으므로 원문만 담는다.
PRODUCT_FIELDS = ["name", "brand", "price", "volume", "opened_on", "expires_on", "raw_ingredients",
                  "skin_use", "season", "time_of_day", "situations", "avoid",
                  "remaining_pct", "remaining_set_on", "container", "pao_months", "created_on", "claimed_effects"]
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
            "SELECT recorded_on, skin_type, conditions FROM skin_record WHERE profile_id = ? ORDER BY recorded_on", (profile_id,))]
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
        by_name: dict[str, list[int]] = {}  # 제품 이름 -> 새로 만든 제품 id(장부의 '들임'을 이어 주려고)
        for pr in data.get("products", []):
            if "skin_use" not in pr:  # 옛 파일: 쓰는 시기가 season_use 하나뿐이었다
                pr = {**pr, "skin_use": pr.get("season_use", "all"), "season": "all", "time_of_day": "both", "situations": ""}
            cat = conn.execute("SELECT id FROM category WHERE name = ?", (pr.get("category"),)).fetchone()
            if not cat:
                raise HTTPException(400, f"카테고리 '{pr.get('category')}'를 알 수 없어요. 파일을 확인해 주세요.")
            if not pr.get("created_on"):  # 옛 파일: 선반에 올린 날이 없다 -> 가져온 날
                pr = {**pr, "created_on": date.today().isoformat()}
            new_id = conn.execute(
                "INSERT INTO product (profile_id, category_id, " + ", ".join(PRODUCT_FIELDS) + ") VALUES (?,?," +
                ",".join("?" * len(PRODUCT_FIELDS)) + ")",
                (pid, cat["id"], *[pr.get(f, "" if f == "raw_ingredients" else None) for f in PRODUCT_FIELDS])).lastrowid
            by_name.setdefault(pr.get("name"), []).append(new_id)
        for s in data.get("skin_records", []):
            conn.execute("INSERT INTO skin_record (profile_id, recorded_on, skin_type, conditions) VALUES (?,?,?,?)",
                         (pid, s["recorded_on"], s["skin_type"], s.get("conditions")))
        ledger = list(data.get("ledger", []))
        # 버전 1 파일의 '참은 돈'은 장부의 '참음'으로 옮긴다.
        for m in data.get("saved_money", []):
            ledger.append({"entry_on": m["checked_on"], "kind": "참음", "product_name": m["product_name"], "amount": m["price"]})
        for e in ledger:
            # '들임'은 같은 이름의 선반 제품과 잇는다(파일에는 제품 id가 없다). 이미 다 쓴 제품이면 잇지 않는다.
            same = by_name.get(e.get("product_name")) if e.get("kind") == "들임" else None
            product_id = same.pop(0) if same else None
            conn.execute("INSERT INTO ledger_entry (profile_id, " + ", ".join(LEDGER_FIELDS) + ", product_id)"
                         " VALUES (?,?,?,?,?,?)", (pid, *[e.get(f) for f in LEDGER_FIELDS], product_id))
        backfill_ledger(conn)  # 장부에 '들임'이 없던 제품(옛 파일)은 선반에 올린 날로 채운다
        conn.commit()
    return {"id": pid, "name": name}
