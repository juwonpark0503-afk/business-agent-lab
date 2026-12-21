"""확인하기 API: 사려는 제품을 내 선반과 비교해 No / Know / Now로 판정하고, 결정(안 사기로 함 / 샀어요)을 기록한다.

계산은 app/core/overlap.py(순수 함수), 기준값은 app/core/config.py에 있다.
"""
import json
from datetime import date

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import config, overlap
from app.core.dictionary import analyze
from app.core.parser import labeled_percent
from app.db import connect, load_hero_keywords, load_lookup, load_roles, load_tags
from app.routes.products import (CONTAINERS, EFFECTS, SEASONS, SKIN_USES, TIMES, NewProduct, _save, _split, advertise,
                                 clean_name, clean_volume, explain, josa, key_ingredient_lines, load_owned, recommend_use)

router = APIRouter(prefix="/api")

SENTENCES = {  # 명세: 판정에 따라 켜지는 글자와 문장
    "No": "이미 가진 제품과 용도가 겹쳐요",
    "Know": "일부 겹쳐요. 차이를 알고 사세요",
    "Now": "선반에 없는 용도예요",
}


class CheckInput(BaseModel):
    name: str
    price: int | None = None
    brand: str | None = ""     # 브랜드(선반에 올릴 때와 같음). '샀어요'면 제품으로 옮긴다
    volume: str | None = ""    # 용량(예: 50 -> 50ml). 아는 경우만
    container: str | None = None  # 크림이면 '단지'/'튜브'(윤곽선 병 모양). '샀어요'면 제품으로 옮긴다
    category: str
    raw_ingredients: str
    claimed_effects: list[str] = []  # 내세우는 효능 버튼(B 방식, 선택). '샀어요'면 제품으로 옮긴다


def _owned_for_compare(p: dict) -> dict:
    """load_owned()의 보유 제품을 overlap.compare()에 넘길 모양으로."""
    return {"items": p["items"], "category": p["category"], "skin_use": p["skin_use"], "advertised": p["advertised_effects"],
            "heroes": p["heroes"]}


def _month_phrase(d: date) -> str:
    """날짜를 '2월 중순'처럼 말한다(명세 예: "2월 중순쯤 바닥나요")."""
    part = "초" if d.day <= 10 else ("중순" if d.day <= 20 else "말")
    return f"{d.month}월 {part}" if part != "초" else f"{d.month}월 초"


def _won(n: int) -> str:
    """금액을 '18만 원'처럼 읽기 쉽게(만 원 단위로 떨어질 때). 아니면 '25,500원'."""
    if n >= 10000 and n % 10000 == 0:
        return f"{n // 10000}만 원"
    return f"{n:,}원"


def _display_items(items: list[dict], names: dict[int, str], tags: dict) -> list[dict]:
    """성분 겹쳐보기에 쓸 성분 목록: 이름, 가중치, 1% 이하 여부, 자극 주의·향료 표시."""
    out = []
    for it in items:
        t = tags.get(it["ingredient_id"], {}) if it["ingredient_id"] is not None else {}
        out.append({
            "position": it["position"], "name": it["raw_name"],
            "key": overlap.ingredient_key(it),
            "weight": overlap.weight(it["position"], it["below_1pct"]),
            "below_1pct": bool(it["below_1pct"]),
            "irritant": "자극 주의" in t.get("특성", []),
            "fragrance": "향료" in t.get("특성", []),
            "known": it["ingredient_id"] is not None,
        })
    return out


def _amounts(items: list[dict], conc: dict[int, float]) -> dict[str, float]:
    """성분별로 아는 함량(%): 직접 입력한 농도, 없으면 성분표 괄호에 적힌 함량."""
    out = {}
    for it in items:
        pct = conc.get(it["ingredient_id"]) if it["ingredient_id"] is not None else None
        if pct is None:
            pct = labeled_percent(it["raw_name"])
        if pct is not None:
            out[overlap.ingredient_key(it)] = pct
    return out


def _fmt_pct(p: float) -> str:
    return f"{p:g}%" if p >= 0.01 else f"{p * 10000:g}ppm"


def evaluate(conn, profile_id: int, body: CheckInput) -> dict:
    """사려는 제품 하나를 선반과 비교한다(기록하지 않음). 확인하기·장바구니 심사·에이전트가 함께 쓴다.
    인식률이 낮으면 verdict가 '보류'인 짧은 결과를 돌려준다. 입력이 잘못되면 HTTPException."""
    name = clean_name(body.name)
    if not name:
        raise HTTPException(400, "제품명을 입력해 주세요.")
    # 고를 수 있는 용기가 아니면(크림이 아닌데 튜브 등) 기본 모양
    container = body.container if body.container in CONTAINERS.get(body.category, []) else None
    if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
        raise HTTPException(404, "프로필을 찾지 못했어요.")
    cat = conn.execute("SELECT id FROM category WHERE name = ?", (body.category,)).fetchone()
    if not cat:
        raise HTTPException(400, "카테고리를 골라 주세요.")
    lookup, preservatives = load_lookup(conn)
    tags = load_tags(conn)
    names = {r["id"]: r["name_ko"] for r in conn.execute("SELECT id, name_ko FROM ingredient")}
    roles = load_roles(conn)
    items = analyze(body.raw_ingredients, lookup, preservatives)
    if not items:
        raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
    # 인식률이 낮으면 판정을 보류하고 전성분을 다시 받는다(제안서 위험 대응: 70% 미만 보류). 기록은 남기지 않는다.
    rate = overlap.recognition(items)
    if rate < config.RECOGNITION_MIN:
        unknown = [it["raw_name"] for it in items if it["ingredient_id"] is None]
        return {"verdict": "보류", "recognition": round(rate * 100), "unknown": unknown,
                "sentence": f"전성분 중 아는 성분이 {round(rate * 100)}%뿐이라 판정을 보류해요 "
                            f"(기준 {round(config.RECOGNITION_MIN * 100)}%). 성분 이름이 잘려 있거나 다른 글이 섞였는지 "
                            f"확인하고 다시 붙여 넣어 주세요."}

    # 사려는 제품: 쓰는 시기는 전성분으로 추천한 값을 쓴다(사용자 결정 3A)
    # 내세우는 효능: 제품명 단서 + 누른 버튼 중 성분으로 뒷받침되는 것(2026-12-15)
    adv = advertise(name, body.claimed_effects, items, tags)
    use = recommend_use(conn, items, tags, adv["effects"], name)
    profile = overlap.effect_profile(items, tags, adv["effects"])
    new_main = overlap.product_main_effect(items, tags, profile, adv["effects"])
    new = {"items": items, "category": body.category, "skin_use": use["skin_use"], "tags_of": tags,
           "advertised": adv["effects"], "heroes": overlap.name_heroes(name, load_hero_keywords())}

    # 내 선반의 제품 하나하나와 비교
    owned = load_owned(conn, profile_id)
    comparisons = []
    for p in owned:
        c = overlap.compare(new, _owned_for_compare(p))
        comparisons.append((p, c))
    # 가장 강한 판정, 그 안에서 가장 비슷한 제품
    comparisons.sort(key=lambda pc: (overlap.VERDICT_ORDER[pc[1]["verdict"]], pc[1]["similarity"]), reverse=True)
    result = comparisons[0][1]["verdict"] if comparisons else "Now"
    closest, closest_cmp = comparisons[0] if comparisons else (None, None)

    # 요약 문장: "용도 중복: 수분 제품 2개 보유 중, ○○와 유사도 78%" (같은 제품이라고 단정하지 않는다)
    same_main = [p for p in owned if new_main and p["main_effect"] == new_main]
    summary = []
    if new_main and same_main:
        summary.append(f"용도 중복: {new_main} 제품 {len(same_main)}개 보유 중")
    elif new_main:
        summary.append(f"선반에 {new_main} 제품은 없어요")
    if closest:
        label = f"{closest['brand']} {closest['name']}" if closest["brand"] else closest["name"]
        summary.append(f"{josa(label, '와/과')} 유사도 {round(closest_cmp['similarity'] * 100)}%")
    # 광고 vs 실제(2026-12-21 사용자): 이름이 내세우는 효능과, 이름을 빼고 성분만으로 본 효능 비율 1위가 다르면 알린다.
    # 예: "이름은 주름을 내세우지만, 성분이 하는 일은 수분(20%)이 더 커요. 주름은 14%예요"
    real = overlap.effect_profile(items, tags)
    total = sum(real.values())
    if adv["effects"] and new_main and total:
        top = max(real, key=real.get)
        if top != new_main and real[top] - real.get(new_main, 0) >= 0.05 * total:   # 5%p 이상 차이날 때만
            line = (f"이름은 {josa(new_main, '을/를')} 내세우지만, 성분이 하는 일은 {top}({round(real[top] / total * 100)}%)이 더 커요. "
                    f"{josa(new_main, '은/는')} {round(real.get(new_main, 0) / total * 100)}%예요")
            summary.insert(len(summary) - 1 if closest else len(summary), line)
    # 이름에 내세운 핵심 성분이 1% 이하로 추정되면 알린다(예: 이름의 콜라겐이 23번째)
    for h in overlap.hero_in_formula(new["heroes"], items):
        if h["position"] is None:
            line = f"이름에 내세운 성분 {h['hero']}: 전성분에서 찾지 못했어요"
        elif h["below_1pct"]:
            line = f"이름에 내세운 성분 {h['hero']}: 전성분 {h['position']}번째, 1% 이하로 추정돼요"
        else:
            continue
        summary.insert(len(summary) - 1 if closest else len(summary), line)
    # 판정 이유 한 줄: 판정은 유사도가 아니라 주력 효능·종류·계절·대표 성분으로 정한다(overlap.verdict)
    why = None
    if closest:
        why = closest_cmp["why"]
        shared_names = [names.get(int(k[3:]), k) for k in closest_cmp["key_shared"] if k.startswith("id:")]
        if shared_names and closest_cmp["verdict"] == "No" and "핵심 성분" in why:
            why += f"({', '.join(shared_names)})"
    # 같은 일을 하는 제품을 이미 충분히 가졌으면 No(짝 비교에서 대표 성분이 달라도). 2026-12-21 장바구니 4차 뒤.
    if result != "No" and overlap.enough_owned(new_main, body.category, owned):
        same_job = overlap.same_job_owned(new_main, body.category, owned)
        job = "보습" if new_main in config.BASIC_EFFECTS else new_main
        kind = "크림" if body.category == "크림" else "세럼·앰플·에센스"
        result = "No"
        why = (f"선반에 {josa(f'{job} {kind}', '이/가')} 이미 {len(same_job)}개 있어요"
               f"({', '.join(p['name'] for p in same_job[:3])}{' 외' if len(same_job) > 3 else ''}). 더 사도 다 쓰기 어려워요")

    # 농도 차이: 두 제품 모두 함량을 아는 겹친 성분만(명세: 농도를 아는 경우에만)
    conc_diffs = []
    if closest:
        conc = {r["ingredient_id"]: r["percent"] for r in conn.execute(
            "SELECT ingredient_id, percent FROM product_concentration WHERE product_id = ?", (closest["id"],))}
        a, b = _amounts(items, {}), _amounts(closest["items"], conc)
        for s in closest_cmp["shared"]:
            if s["key"] in a and s["key"] in b:
                nm = next(it["raw_name"] for it in items if overlap.ingredient_key(it) == s["key"])
                nm = names.get(int(s["key"][3:]), nm) if s["key"].startswith("id:") else nm
                conc_diffs.append(f"{nm}: 사려는 제품 {_fmt_pct(a[s['key']])} · 보유 제품 {_fmt_pct(b[s['key']])}")

    # 살 시점(명세 기능 7): No일 때, 겹치는 보유 제품들의 예상 소진일 중 가장 늦은 날
    revisit = None
    if result == "No":
        # 짝 비교로 No인 제품. 없으면('같은 일 제품이 충분해서' No) 같은 일을 하는 선반 제품
        overlapping = ([p for p, c in comparisons if c["verdict"] == "No"]
                       or overlap.same_job_owned(new_main, body.category, owned))
        dates = [p["empty_on"] for p in overlapping]
        what = f"지금 가진 {new_main} 제품" if new_main else "겹치는 제품"
        if all(dates):
            last = max(date.fromisoformat(d) for d in dates)
            revisit = {"date": last.isoformat(),
                       "text": f"{josa(what, '은/는')} {_month_phrase(last)}쯤 바닥나요. 그때 다시 확인하세요."}
        else:
            unknown = [p["name"] for p, d in zip(overlapping, dates) if not d]
            revisit = {"date": None,
                       "text": f"{josa(', '.join(unknown), '이/가')} 언제 바닥날지 몰라요. 병을 눌러 개봉일과 남은 양을 넣어 주세요."}

    # 같은 효능 제품에 쓴 돈(명세 기능 8). 2026-12-19 사용자 결정으로 '묶인 돈' 대신 '산 금액'으로 말한다.
    # 제품 가격은 주력 효능(병 색) 한 곳에만 센다. 선반에 같은 효능 제품이 없으면 문장 없음.
    money = None
    if new_main and same_main:
        priced = [p for p in same_main if p["price"] is not None]
        before = sum(p["price"] for p in priced)
        missing = len(same_main) - len(priced)
        text = f"선반의 {new_main} 제품 {len(same_main)}개에 {_won(before)}을 썼어요."
        if body.price is not None:
            text += f" 이 제품을 사면 {len(same_main) + 1}개, {josa(_won(before + body.price), '이/가')} 돼요."
        if missing:
            text += f" (가격을 모르는 제품 {missing}개는 빼고 셌어요)"
        money = {"effect": new_main, "before": before, "after": before + (body.price or 0), "text": text}

    # 친구 선반(명세: 다른 프로필이 같거나 비슷한 제품을 갖고 있으면 함께 알려준다)
    friends = []
    for f in conn.execute("SELECT id, name FROM profile WHERE id != ?", (profile_id,)).fetchall():
        best = None
        for p in load_owned(conn, f["id"]):
            c = overlap.compare(new, _owned_for_compare(p))
            if c["similarity"] >= config.FRIEND_SIMILAR and (best is None or c["similarity"] > best[1]):
                best = (p, c["similarity"])
        if best:
            friends.append({"profile": f["name"], "product": best[0]["name"], "similarity": round(best[1] * 100)})

    # 선반 한 단: 가장 비슷한 제품과 같은 용도 묶음의 보유 제품들(사려는 제품을 그 옆에 세운다)
    shelf_row = []
    if closest:
        shelf_row = [{k: p[k] for k in ("id", "name", "brand", "category", "container", "main_effect", "remaining")}
                     for p in owned if overlap.same_purpose(p["category"], closest["category"])]

    detail = {
        "summary": summary, "why": why, "recognition": round(rate * 100),
        "scores": ({"ingredient": round(closest_cmp["ingredient_score"] * 100),
                    "effect": round(closest_cmp["effect_score"] * 100)} if closest else None),
        "shared": [s["key"] for s in closest_cmp["shared"]] if closest else [],
        "use": use, "main_effect": new_main, "explain": explain(items, tags, profile, adv, new_main),
        "revisit": revisit, "money": money, "friends": friends, "conc_diffs": conc_diffs,
    }
    return {
        "verdict": result, "sentence": SENTENCES[result], **detail,
        "_compare": new,  # 장바구니 심사에서 장바구니 제품끼리 비교할 때 쓴다(응답에서는 뺀다)
        "_record": {"name": name, "container": container, "category_id": cat["id"], "detail": detail,
                    "similarity": closest_cmp["similarity"] if closest else None,
                    "closest_id": closest["id"] if closest else None},
        "use_labels": {"skin_use": SKIN_USES[use["skin_use"]], "season": SEASONS[use["season"]],
                       "time_of_day": TIMES[use["time_of_day"]], "situations": use["situations"],
                       "avoid": use["avoid"], "avoid_reason": use["reasons"]["avoid"]},
        "new": {"name": name, "brand": (body.brand or "").strip() or None, "category": body.category, "container": container,
                "price": body.price, "main_effect": new_main,
                "effects": [{"name": e, "weight": w} for e, w in sorted(profile.items(), key=lambda x: -x[1])][:3],
                "items": _display_items(items, names, tags),
                "key_ingredients": key_ingredient_lines(items, tags, roles)},
        "closest": ({"id": closest["id"], "name": closest["name"], "brand": closest["brand"],
                     "category": closest["category"], "main_effect": closest["main_effect"],
                     "items": _display_items(closest["items"], names, tags)} if closest else None),
        "shelf_row": shelf_row,
        "shared_weights": {s["key"]: s["weight_new"] + s["weight_owned"] for s in closest_cmp["shared"]} if closest else {},
    }


@router.post("/profiles/{profile_id}/check")
def check(profile_id: int, body: CheckInput):
    """확인하기: 판정하고(evaluate) 확인 기록(check_result)에 남긴다. 보류면 남기지 않는다."""
    with connect() as conn:
        out = evaluate(conn, profile_id, body)
        if out["verdict"] == "보류":
            return out
        out.pop("_compare")
        rec = out.pop("_record")
        out["id"] = conn.execute(
            "INSERT INTO check_result (profile_id, checked_on, product_name, brand, category_id, price, volume, container,"
            " claimed_effects, raw_ingredients, verdict, similarity, closest_product_id, detail_json)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (profile_id, date.today().isoformat(), rec["name"], (body.brand or "").strip() or None, rec["category_id"],
             body.price, clean_volume(body.volume), rec["container"],
             ",".join(e for e in body.claimed_effects if e in EFFECTS), body.raw_ingredients, out["verdict"],
             rec["similarity"], rec["closest_id"], json.dumps(rec["detail"], ensure_ascii=False))).lastrowid
        conn.commit()
    return out


class Decision(BaseModel):
    decision: str  # "안 사기로 함", "샀어요", "고민해 볼게요"


@router.post("/checks/{check_id}/decision")
def decide(check_id: int, body: Decision):
    """확인 후 결정을 장부에 남긴다.
    - 안 사기로 함: 장부에 '참음', 다시 볼 날짜가 있으면 저장(선반 위 '다시 볼 때가 된 제품')
    - 샀어요: 선반에 올리고 장부에 '들임'
    - 고민해 볼게요: 장부에는 남기지 않고 선반 위 '고민 중인 제품'에 띄운다(2026-12-10 사용자 요청)
    """
    if body.decision not in ("안 사기로 함", "샀어요", "고민해 볼게요"):
        raise HTTPException(400, "'안 사기로 함', '샀어요', '고민해 볼게요' 중 하나를 골라 주세요.")
    with connect() as conn:
        c = conn.execute("SELECT cr.*, cat.name AS category FROM check_result cr"
                         " LEFT JOIN category cat ON cat.id = cr.category_id WHERE cr.id = ?", (check_id,)).fetchone()
        if not c:
            raise HTTPException(404, "확인 기록을 찾지 못했어요. 다시 확인해 주세요.")
        if c["decision"]:
            raise HTTPException(409, f"이미 '{c['decision']}'(으)로 기록했어요.")
        if body.decision == "고민해 볼게요":
            conn.execute("UPDATE check_result SET thinking = 1 WHERE id = ?", (check_id,))
            conn.commit()
            return {"ok": True, "product_id": None}
        conn.execute("UPDATE check_result SET thinking = 0 WHERE id = ?", (check_id,))  # 결정했으면 고민 끝
        detail = json.loads(c["detail_json"])
        today = date.today().isoformat()
        product_id = None
        if body.decision == "안 사기로 함":
            revisit_on = (detail.get("revisit") or {}).get("date")
            conn.execute("UPDATE check_result SET decision = ?, revisit_on = ? WHERE id = ?",
                         (body.decision, revisit_on, check_id))
            conn.execute("INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount, check_id)"
                         " VALUES (?,?,?,?,?,?)", (c["profile_id"], today, "참음", c["product_name"], c["price"] or 0, check_id))
        else:
            use = detail["use"]
            product_id = _save(conn, c["profile_id"], NewProduct(
                category=c["category"], name=c["product_name"], brand=c["brand"], price=c["price"], volume=c["volume"], container=c["container"],
                raw_ingredients=c["raw_ingredients"],
                skin_use=use["skin_use"], season=use["season"], time_of_day=use["time_of_day"],
                situations=use["situations"], avoid=use.get("avoid"), claimed_effects=_split(c["claimed_effects"])))
            conn.execute("UPDATE check_result SET decision = ? WHERE id = ?", (body.decision, check_id))
            conn.execute("INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount, product_id, check_id)"
                         " VALUES (?,?,?,?,?,?,?)",
                         (c["profile_id"], today, "들임", c["product_name"], c["price"] or 0, product_id, check_id))
        conn.commit()
    return {"ok": True, "product_id": product_id}


@router.get("/profiles/{profile_id}/revisits")
def revisits(profile_id: int):
    """다시 볼 때가 된 제품: '안 사기로 함'을 고르고, 다시 볼 날짜가 오늘이거나 지난 것."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT cr.id, cr.product_name, cr.brand, cr.price, cr.volume, cr.container, cr.claimed_effects, cr.revisit_on, cr.raw_ingredients, cat.name AS category"
            " FROM check_result cr LEFT JOIN category cat ON cat.id = cr.category_id"
            " WHERE cr.profile_id = ? AND cr.decision = '안 사기로 함' AND cr.revisit_on IS NOT NULL"
            " AND cr.revisit_on <= ? ORDER BY cr.revisit_on", (profile_id, date.today().isoformat())).fetchall()
    return [dict(r) for r in rows]


@router.get("/profiles/{profile_id}/thinking")
def thinking(profile_id: int):
    """고민 중인 제품: '고민해 볼게요'를 누르고 아직 결정하지 않은 것. 최근 것이 위."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT cr.id, cr.product_name, cr.brand, cr.price, cr.volume, cr.container, cr.claimed_effects, cr.checked_on, cr.verdict, cr.raw_ingredients,"
            " cat.name AS category FROM check_result cr LEFT JOIN category cat ON cat.id = cr.category_id"
            " WHERE cr.profile_id = ? AND cr.thinking = 1 AND cr.decision IS NULL ORDER BY cr.id DESC",
            (profile_id,)).fetchall()
    return [dict(r) for r in rows]


@router.post("/checks/{check_id}/stop-thinking")
def stop_thinking(check_id: int):
    """고민 중 목록에서 내린다(다시 확인하면 새 확인 기록이 생기므로 옛 기록은 내린다)."""
    with connect() as conn:
        conn.execute("UPDATE check_result SET thinking = 0 WHERE id = ?", (check_id,))
        conn.commit()
    return {"ok": True}


@router.post("/checks/{check_id}/revisited")
def revisited(check_id: int):
    """다시 확인했으면 '다시 볼 때가 된 제품'에서 내린다(새 확인 기록이 따로 생긴다)."""
    with connect() as conn:
        conn.execute("UPDATE check_result SET revisit_on = NULL WHERE id = ?", (check_id,))
        conn.commit()
    return {"ok": True}
