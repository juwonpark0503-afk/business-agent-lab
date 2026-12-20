"""제품 API: 전성분 미리 읽기, 선반에 올리기, 정보 고치기, 선반 보기, 남은 양 조절,
다 썼어요(장부에 비움), 잘못 올렸어요(지우기)."""
import json
import re
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.core import config
from app.core.dictionary import analyze, find
from app.core import overlap
from app.core.overlap import add_months, effect_profile, key_ingredients, product_main_effect
from app.db import connect, latest_skin, load_hero_keywords, load_lookup, load_name_hints, load_roles, load_tags

router = APIRouter(prefix="/api")

# 쓰는 시기 네 가지: 저장하는 값 -> 화면 이름
SKIN_USES = {"very_dry": "아주 건조할 때", "dry": "건조할 때", "all": "피부 상관없이", "oily": "유분 많을 때"}
SEASONS = {"winter": "겨울", "transition": "환절기", "summer": "여름", "all": "연중"}
TIMES = {"am": "아침", "pm": "저녁", "both": "아침저녁"}
SITUATIONS = list(config.SITUATION_EFFECTS)
AVOIDS = list(config.AVOIDS)  # 예민할 때, 각질 정리할 때, 트러블 날 때
CONTAINERS = {"크림": ["단지", "튜브"]}  # 카테고리별로 고를 수 있는 용기. 없으면 기본 모양 하나
EFFECTS = list(load_name_hints())  # 효능 13개(내세우는 효능 버튼에 쓴다)


def clean_name(name: str) -> str:
    """쇼핑몰에서 복사한 제품명의 군더더기를 지운다(2026-12-15).
    예: "[1+1 기획] 다이브인 세럼 50ml+50ml (증정)" -> "다이브인 세럼". 지우고 나서 비면 원래 이름을 쓴다."""
    n = re.sub(r"\[[^\]]*\]", " ", name)                                   # [기획] 같은 대괄호 묶음
    n = re.sub(r"\([^)]*\)", lambda m: " " if re.search(r"기획|증정|세트|\+|\d", m.group()) else m.group(), n)
    n = re.sub(r"\d+(\.\d+)?\s*(ml|g)(\s*[+x×]\s*\d+(\.\d+)?\s*(ml|g)?)*", " ", n, flags=re.I)  # 50ml+50ml
    n = re.sub(r"(?<!\S)(\d+\+\d+|\d+입|기획|증정|세트|단독|한정|대용량|리필|더블|듀오)(?!\S)", " ", n)
    # 붙여 쓴 행사 낱말: "더블기획", "한정기획", "단품/기획", "어워즈", "2026", "30+", 홀로 남은 "/"(2026-12-20 올리브영 목록)
    n = re.sub(r"(?<!\S)\S*(기획|단품)\S*(?!\S)", " ", n)
    n = re.sub(r"(?<!\S)(어워즈|스페셜|20\d\d|\d+\+|/)(?!\S)", " ", n)
    n = re.sub(r"\s+", " ", n).strip()
    return n or name.strip()


def advertise(name: str, picked, items: list[dict], tags: dict) -> dict:
    """제품이 내세우는 효능(2026-12-15).
    후보 = 제품명의 단서 단어(data/name_hints.json) + 사용자가 누른 효능 버튼(B 방식, 선택).
    전성분에 그 효능 성분이 있는 후보만 남긴다(overlap.advertised_effects)."""
    from_name = overlap.name_hints(name, load_name_hints())
    picked = [e for e in (picked or []) if e in EFFECTS]
    effects = overlap.advertised_effects(items, tags, [h["effect"] for h in from_name] + picked)
    return {"effects": effects, "from_name": [h for h in from_name if h["effect"] in effects],
            "picked": [e for e in picked if e in effects], "name_has_hint": bool(from_name)}


def josa(word: str, pair: str) -> str:
    """받침에 따라 조사를 붙인다. pair 예: "와/과", "은/는", "이/가", "을/를"
    한글로 끝나지 않으면(영문·숫자) 받침 없는 쪽을 쓴다."""
    core = word.rstrip().rstrip("'\")」")  # 따옴표·괄호 안의 마지막 글자를 본다. 예: '흔적' -> 과
    last = core[-1:]
    has = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 != 0
    # 조사마다 (받침 없을 때, 받침 있을 때)
    table = {"와/과": ("와", "과"), "은/는": ("는", "은"), "이/가": ("가", "이"), "을/를": ("를", "을")}
    without, with_ = table[pair]
    return word + (with_ if has else without)


def repr_words(words: list[str]) -> str:
    return ", ".join(f"'{w}'" for w in words)


def explain(items: list[dict], tags: dict, profile: dict, adv: dict, main: str | None) -> dict:
    """제품 상세·확인 결과에 쓰는 설명: 내세우는 효능, 성분이 하는 일(효능 비율), 그렇게 정한 이유."""
    shares = overlap.effect_shares(profile)
    advertised = main if adv["effects"] else None
    backing = overlap.backing_ingredient(items, tags, main) if main else None
    backing_name = _plain(backing["raw_name"]) if backing else None
    words = next((h["words"] for h in adv["from_name"] if h["effect"] == main), None)
    if advertised and words:
        why = f"이름의 {josa(repr_words(words), '와/과')} 전성분의 {josa(backing_name, '을/를')} 보고 정했어요."
    elif advertised:
        why = f"고르신 효능 {josa(repr_words([main]), '와/과')} 전성분의 {josa(backing_name, '을/를')} 보고 정했어요."
    elif adv["name_has_hint"]:
        why = "이름에 효능 단어가 있지만 그 효능 성분이 전성분에 없어서, 성분으로 정했어요."
    else:
        why = "이름에 효능을 말하는 단어가 없어서 성분으로 정했어요."
    return {"advertised": advertised, "advertised_all": adv["effects"], "picked": adv["picked"],
            "shares": shares, "top_effect": shares[0]["name"] if shares else None, "why": why}


def _sorted_effects(profile: dict[str, float]) -> list[dict]:
    return [{"name": e, "weight": w} for e, w in sorted(profile.items(), key=lambda x: -x[1])]


class Text(BaseModel):
    text: str
    name: str = ""                   # 제품명(내세우는 효능 단서를 찾는다)
    claimed_effects: list[str] = []  # 사용자가 누른 내세우는 효능 버튼(B 방식)


@router.get("/name-hints")
def name_hints():
    """제품명 단서 단어 표(화면에서 이름에 단서가 있는지 바로 보려고). {효능: [단어, ...]}"""
    return load_name_hints()


@router.post("/products/preview")
def preview(body: Text):
    """등록 전에 전성분을 읽어 보여준다(저장하지 않음). 쓰는 시기 네 가지 추천도 여기서 한다."""
    with connect() as conn:
        lookup, preservatives = load_lookup(conn)
        tags = load_tags(conn)
        items = analyze(body.text, lookup, preservatives)
        if not items:
            raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
        adv = advertise(clean_name(body.name), body.claimed_effects, items, tags)
        profile = effect_profile(items, tags, adv["effects"])
        use = recommend_use(conn, items, tags, adv["effects"], clean_name(body.name))
    main = product_main_effect(items, tags, profile, adv["effects"])
    return {
        "count": len(items),
        "unknown": sum(1 for it in items if it["ingredient_id"] is None),
        "main_effect": main,
        "name_has_hint": adv["name_has_hint"],  # 이름에 단서가 있으면 B 방식 버튼을 감춘다
        "all_effects": EFFECTS,
        **explain(items, tags, profile, adv, main),
        "effects": _sorted_effects(profile),
        "use": use,
        # 핵심 성분 농도를 고를 때 쓸 이름(사전에서 찾은 성분만)
        "known_names": [it["raw_name"] for it in items if it["ingredient_id"] is not None],
    }


def _ids(conn, names: list[str]) -> set[int]:
    """성분 이름 목록(config)을 사전 id 집합으로 바꾼다."""
    marks = ",".join("?" * len(names))
    return {r["id"] for r in conn.execute(f"SELECT id FROM ingredient WHERE name_ko IN ({marks})", names)}


def recommend_use(conn, items: list[dict], tags: dict, advertised=(), name: str = "") -> dict:
    """쓰는 시기 네 가지 추천과 그 이유. 계산은 app/core/overlap.py, 기준은 app/core/config.py.
    advertised: 내세우는 효능(주력 효능을 정하는 데 쓴다)."""
    skin = overlap.recommend_skin(items, tags, advertised)
    pm_any, pm_acid, am = _ids(conn, config.PM_ANYWHERE), _ids(conn, config.PM_ABOVE_1PCT), _ids(conn, config.AM_INGREDIENTS)
    use = {
        "skin_use": skin,
        "season": overlap.recommend_season(skin),
        "time_of_day": overlap.recommend_time(items, pm_any, pm_acid, am),
        "situations": overlap.recommend_situations(items, tags, advertised),
        "avoid": overlap.recommend_avoid(items, tags),
    }
    # 이름으로 미는 상황(예: '모공결' -> 각질 정리할 때). 피할 때와 겹치면 넣지 않는다
    by_name = overlap.situation_name_hints(name)
    for situation in by_name:
        if situation not in use["situations"] and situation not in use["avoid"]:
            use["situations"].append(situation)
    use["reasons"] = use_reasons(items, tags, use, pm_any | pm_acid, am, advertised, by_name)
    return use


def _plain(name: str) -> str:
    """화면용 성분 이름: 괄호 속 함량 표기를 뺀다. 예: 나이아신아마이드(50,000 ppm) -> 나이아신아마이드"""
    return re.sub(r"\s*[(\[].*?[)\]]", "", name).strip()


def use_reasons(items: list[dict], tags: dict, use: dict, pm_ids: set[int], am_ids: set[int], advertised=(),
                by_name: dict | None = None) -> dict:
    """쓰는 시기 추천 이유를 성분을 모르는 사람도 알 수 있는 문장으로 만든다(2026-12-10 사용자 요청).
    추천 규칙과 같은 근거(앞쪽 유분 성분, 저녁·아침 성분, 효능 비율)를 그대로 말한다."""
    oils = [_plain(it["raw_name"]) for it in items
            if it["position"] <= config.OIL_FRONT and overlap.has_trait(it, tags, "유분·밀폐")]
    skin = {
        "very_dry": f"앞쪽에 유분 성분({', '.join(oils)})이 많아 리치해요. 피부가 아주 건조할 때 좋아요.",
        "dry": f"앞쪽에 유분 성분({', '.join(oils)})이 있어 촉촉해요. 건조할 때 좋아요.",
        "oily": f"{overlap.product_main_effect(items, tags, advertised=advertised)} 제품이고 무거운 유분이 없어요. 피부에 유분이 많을 때 좋아요.",
        "all": "앞쪽에 무거운 유분 성분이 없어서 피부 상태와 상관없이 쓸 수 있어요.",
    }[use["skin_use"]]
    season = {"winter": "리치한 제품이라 겨울에 잘 맞아요.", "transition": "적당히 촉촉해서 환절기에 잘 맞아요.",
              "summer": "산뜻해서 여름에 잘 맞아요.", "all": "계절과 상관없이 일 년 내내 써도 돼요."}[use["season"]]
    if use["time_of_day"] == "pm":
        name = next(_plain(it["raw_name"]) for it in items if it["ingredient_id"] in pm_ids)
        time = f"{name} 성분이 들어 있어 저녁에 쓰세요. 피부가 햇빛에 예민해질 수 있어요."
    elif use["time_of_day"] == "am":
        name = next(_plain(it["raw_name"]) for it in items if it["ingredient_id"] in am_ids)
        time = f"비타민C 성분({name})이 들어 있어 아침에 쓰면 낮 동안 항산화를 도와요."
    else:
        time = "밤에만 써야 하는 성분이 없어서 아침저녁 언제든 써도 돼요."
    why = {"예민할 때": "진정·장벽 성분이 많아 피부가 예민할 때도 좋아요.",
           "각질 정리할 때": "각질 성분이 많아 각질을 정리할 때 좋아요.",
           "트러블 날 때": "트러블 성분이 많아 트러블이 났을 때 좋아요."}
    by_name = by_name or {}
    def name_reason(situation: str) -> str:
        words = "·".join(f"'{w}'" for w in by_name[situation])
        return f"이름에 {josa(words, '이/가')} 있어 {situation} 쓰라고 내세우는 제품이에요."
    situations = [name_reason(x) if x in by_name else why[x] for x in use["situations"]]
    return {"skin_use": skin, "season": season, "time_of_day": time,
            "situations": " ".join(situations) or "특별히 맞춰 쓸 상황은 없어요.",
            "avoid": avoid_reason(items, tags)}


def irritant_names(items: list[dict], tags: dict) -> list[str]:
    """1% 기준선 위 자극 주의 성분의 화면용 이름."""
    return [_plain(it["raw_name"]) for it in overlap.irritants_above_line(items, tags)]


def avoid_reason(items: list[dict], tags: dict) -> str:
    names = irritant_names(items, tags)
    if names:
        return f"자극이 될 수 있는 성분({', '.join(names[:3])})이 1%보다 많이 들어 있을 수 있어요. 예민할 때는 피하세요."
    return "자극 주의 성분이 많이 들어 있지 않아요."


def _split(text: str | None) -> list[str]:
    return [x for x in (text or "").split(",") if x]


class Concentration(BaseModel):
    ingredient: str   # 성분 이름(전성분에 적힌 그대로나 사전 이름)
    percent: float


class NewProduct(BaseModel):
    category: str
    name: str
    brand: str | None = ""
    price: int | None = None          # 내가 산 가격
    volume: str | None = ""
    opened_on: str | None = None      # 비워 두면 미개봉
    expires_on: str | None = None     # 용기에 적힌 사용 기한(안 뜯어도 넣을 수 있음)
    pao_months: int | None = None     # 개봉 후 사용기간(개월). 용기의 열린 뚜껑 그림 옆 "12M"
    remaining_pct: int | None = None  # 고칠 때 None이면 원래 값을 그대로 둔다
    skin_use: str = "all"
    season: str = "all"
    time_of_day: str = "both"
    situations: list[str] = []
    avoid: list[str] | None = None   # 피할 때. None이면(옛 화면·확인하기 '샀어요') 전성분으로 추천한 값
    container: str | None = None
    raw_ingredients: str
    concentrations: list[Concentration] = []
    claimed_effects: list[str] = []  # 내세우는 효능 버튼(B 방식, 선택)


def clean_volume(value: str | None) -> str | None:
    """용량: 숫자만 적으면 ml를 붙인다(예: "50" -> "50ml"). "30g"처럼 단위를 적었으면 그대로."""
    v = (value or "").strip().replace(" ", "")
    if not v:
        return None
    try:
        float(v)
        return v + "ml"
    except ValueError:
        return v


def _check_date(value: str | None, label: str) -> str | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise HTTPException(400, f"{label}을 읽지 못했어요. 날짜를 달력에서 골라 주세요.")


def deadlines(opened_on, expires_on, pao_months) -> dict:
    """사용 기한(용기 표기)과 개봉 후 기한 중 더 이른 날을 '이 날까지 쓰세요'로 정한다."""
    after_open = (add_months(date.fromisoformat(opened_on), pao_months)
                  if opened_on and pao_months else None)
    printed = date.fromisoformat(expires_on) if expires_on else None
    candidates = [d for d in (printed, after_open) if d]
    use_by = min(candidates) if candidates else None
    return {"after_open": after_open, "use_by": use_by}


def _save(conn, profile_id: int, body: NewProduct, product_id: int | None = None) -> int:
    """제품을 새로 올리거나(product_id 없음) 고친다. 전성분은 매번 다시 읽어 성분 표를 새로 만든다."""
    name = clean_name(body.name)
    if not name:
        raise HTTPException(400, "제품명을 입력해 주세요.")
    if body.skin_use not in SKIN_USES or body.season not in SEASONS or body.time_of_day not in TIMES:
        raise HTTPException(400, "쓰는 시기(피부 상태, 계절, 하루 중)를 하나씩 골라 주세요.")
    if any(x not in SITUATIONS for x in body.situations):
        raise HTTPException(400, "상황은 목록에 있는 것만 골라 주세요.")
    if body.avoid and any(x not in AVOIDS for x in body.avoid):
        raise HTTPException(400, "피할 때는 목록에 있는 것만 골라 주세요.")
    if body.remaining_pct is not None and not 0 <= body.remaining_pct <= 100:
        raise HTTPException(400, "남은 양은 0에서 100 사이로 정해 주세요.")
    if body.pao_months is not None and not 1 <= body.pao_months <= 60:
        raise HTTPException(400, "개봉 후 사용기간은 1에서 60개월 사이로 적어 주세요. 용기의 열린 뚜껑 그림 옆 숫자예요.")
    if body.price is not None and body.price < 0:
        raise HTTPException(400, "산 가격은 0원 이상으로 적어 주세요.")
    container = body.container if body.container in CONTAINERS.get(body.category, []) else None
    opened = _check_date(body.opened_on, "개봉일")
    expires = _check_date(body.expires_on, "사용 기한")
    if opened and date.fromisoformat(opened) > date.today():
        raise HTTPException(400, "개봉일이 오늘보다 뒤예요. 아직 안 뜯었다면 개봉일을 비워 두세요.")

    cat = conn.execute("SELECT id FROM category WHERE name = ?", (body.category,)).fetchone()
    if not cat:
        raise HTTPException(400, "카테고리를 골라 주세요.")
    lookup, preservatives = load_lookup(conn)
    items = analyze(body.raw_ingredients, lookup, preservatives)
    if not items:
        raise HTTPException(400, "전성분을 읽지 못했어요. 쉼표로 구분된 성분 목록을 붙여넣어 주세요.")
    conc_ids = []
    for c in body.concentrations:  # 핵심 성분 농도(아는 경우만): 이 제품 전성분에 있는 성분만
        ing = find(lookup, c.ingredient)
        if ing is None or ing not in {it["ingredient_id"] for it in items}:
            raise HTTPException(400, f"'{c.ingredient}'을 전성분에서 찾지 못했어요. 전성분에 적힌 이름으로 골라 주세요.")
        conc_ids.append((ing, c.percent))
    avoid = body.avoid if body.avoid is not None else overlap.recommend_avoid(items, load_tags(conn))
    # '예민할 때 쓰기'와 '예민할 때 피하기'는 함께 고를 수 없다: 피하기가 앞선다
    situations = [x for x in body.situations if x not in avoid]

    fields = {"category_id": cat["id"], "name": name, "brand": (body.brand or "").strip() or None, "price": body.price,
              "volume": clean_volume(body.volume), "opened_on": opened, "expires_on": expires,
              "pao_months": body.pao_months, "skin_use": body.skin_use, "season": body.season,
              "time_of_day": body.time_of_day, "situations": ",".join(situations),
              "avoid": ",".join(avoid), "raw_ingredients": body.raw_ingredients, "container": container,
              "claimed_effects": ",".join(e for e in body.claimed_effects if e in EFFECTS)}
    if body.remaining_pct is not None:
        fields["remaining_pct"] = body.remaining_pct
        fields["remaining_set_on"] = date.today().isoformat()

    if product_id is None:
        fields["profile_id"] = profile_id
        fields["created_on"] = date.today().isoformat()
        product_id = conn.execute(
            f"INSERT INTO product ({', '.join(fields)}) VALUES ({', '.join('?' * len(fields))})",
            list(fields.values())).lastrowid
    else:
        conn.execute(f"UPDATE product SET {', '.join(k + ' = ?' for k in fields)} WHERE id = ?",
                     [*fields.values(), product_id])
        conn.execute("DELETE FROM product_ingredient WHERE product_id = ?", (product_id,))
        conn.execute("DELETE FROM product_concentration WHERE product_id = ?", (product_id,))
    conn.executemany(
        "INSERT INTO product_ingredient (product_id, position, raw_name, ingredient_id, below_1pct) VALUES (?,?,?,?,?)",
        [(product_id, it["position"], it["raw_name"], it["ingredient_id"], int(it["below_1pct"])) for it in items])
    conn.executemany("INSERT INTO product_concentration (product_id, ingredient_id, percent) VALUES (?,?,?)",
                     [(product_id, ing, pct) for ing, pct in conc_ids])
    return product_id


@router.post("/profiles/{profile_id}/products")
def create_product(profile_id: int, body: NewProduct):
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM profile WHERE id = ?", (profile_id,)).fetchone():
            raise HTTPException(404, "프로필을 찾지 못했어요.")
        pid = _save(conn, profile_id, body)
        # 직접 올린 제품도 장부에 '들임'으로 쌓는다(2026-12-10 사용자 결정). 가격을 모르면 0원.
        conn.execute("INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount, product_id)"
                     " VALUES (?,?,?,?,?,?)", (profile_id, date.today().isoformat(), "들임", clean_name(body.name),
                                                body.price or 0, pid))
        conn.commit()
    return {"id": pid}


@router.put("/products/{product_id}")
def update_product(product_id: int, body: NewProduct):
    """제품 상세의 '정보 고치기'."""
    with connect() as conn:
        row = conn.execute("SELECT profile_id FROM product WHERE id = ?", (product_id,)).fetchone()
        if not row:
            raise HTTPException(404, "제품을 찾지 못했어요.")
        _save(conn, row["profile_id"], body, product_id)
        # 이름이나 가격을 고치면 장부의 '들임' 줄도 맞춘다(선반 총액이 실제 선반과 같게)
        conn.execute("UPDATE ledger_entry SET product_name = ?, amount = ? WHERE product_id = ? AND kind = '들임'",
                     (clean_name(body.name), body.price or 0, product_id))
        conn.commit()
    return {"id": product_id}


@router.get("/products/{product_id}")
def get_product(product_id: int):
    """고치기 화면에 채워 넣을 원래 값."""
    with connect() as conn:
        r = conn.execute("SELECT p.*, c.name AS category FROM product p JOIN category c ON c.id = p.category_id"
                         " WHERE p.id = ?", (product_id,)).fetchone()
        if not r:
            raise HTTPException(404, "제품을 찾지 못했어요.")
        conc = [{"ingredient": x["name_ko"], "percent": x["percent"]} for x in conn.execute(
            "SELECT i.name_ko, pc.percent FROM product_concentration pc JOIN ingredient i ON i.id = pc.ingredient_id"
            " WHERE pc.product_id = ?", (product_id,))]
    keys = ["id", "category", "name", "brand", "price", "volume", "opened_on", "expires_on", "pao_months",
            "remaining_pct", "skin_use", "season", "time_of_day", "container", "raw_ingredients"]
    return {**{k: r[k] for k in keys}, "situations": _split(r["situations"]), "avoid": _split(r["avoid"]),
            "concentrations": conc,
            "claimed_effects": _split(r["claimed_effects"])}


def estimate_remaining(row, today: date, use_by: date | None) -> tuple[int, bool]:
    """남은 양(%)과 추정 여부. 직접 조절한 값이 있으면 그 값,
    없으면 개봉일부터 '이 날까지 쓰세요'까지 지난 날만큼 줄었다고 추정한다. 미개봉이거나 모르면 가득(100)."""
    if row["remaining_pct"] is not None:
        return row["remaining_pct"], False
    if row["opened_on"] and use_by:
        start = date.fromisoformat(row["opened_on"])
        if use_by > start:
            used = (today - start).days / (use_by - start).days
            return max(0, min(100, round(100 * (1 - used)))), True
    return 100, True


def expected_empty(row, use_by: date | None) -> date | None:
    """예상 소진일(명세 기능 7). 개봉일부터 남은 양을 조절한 날까지 줄어든 양으로 하루 사용량을 구하고,
    남은 양을 그 사용량으로 나눠 바닥나는 날을 구한다. 조절한 기록이 없으면 '이 날까지 쓰세요'를 대신 쓴다."""
    if row["remaining_pct"] is not None and row["remaining_set_on"] and row["opened_on"]:
        set_on, opened = date.fromisoformat(row["remaining_set_on"]), date.fromisoformat(row["opened_on"])
        days, used = (set_on - opened).days, 100 - row["remaining_pct"]
        if days > 0 and used > 0:
            per_day = used / days
            return set_on + timedelta(days=round(row["remaining_pct"] / per_day))
    return use_by


def last_touched(row) -> date | None:
    """마지막으로 손댄 날: 남은 양을 바꾼 날, 없으면 개봉일, 미개봉이면 선반에 올린 날."""
    for key in ("remaining_set_on", "opened_on", "created_on"):
        if row[key]:
            return date.fromisoformat(row[key])
    return None


def key_ingredient_lines(items: list[dict], tags: dict, roles: dict[int, str]) -> list[dict]:
    """화면에 보여줄 대표 성분: 전성분에 적힌 이름, 하는 일 한 줄, 기능성 고시 성분인지."""
    return [{"name": k["raw_name"], "role": roles.get(k["ingredient_id"], ""), "claimed": k["claimed"]}
            for k in key_ingredients(items, tags)]


def _active_ids(conn) -> dict[str, set[int]]:
    """레티놀(조금만 있어도), 산·비타민C(1% 기준선 위일 때만)의 사전 id.
    비타민C는 성분표 끝에 아주 조금(예: 1 ppb) 넣는 경우가 많아 1% 위일 때만 센다."""
    return {"anywhere": _ids(conn, config.PM_ANYWHERE),
            "above": _ids(conn, config.PM_ABOVE_1PCT) | _ids(conn, config.AM_INGREDIENTS)}


def rest_facts(items: list[dict], tags: dict, active_ids: dict, row, main: str | None) -> dict:
    """overlap.rest_reasons에 넘길 제품의 사실들."""
    actives = [_plain(it["raw_name"]) for it in items
               if it["ingredient_id"] in active_ids["anywhere"]
               or (it["ingredient_id"] in active_ids["above"] and not it["below_1pct"])]
    front = [_plain(it["raw_name"]) for it in items
             if it["position"] <= config.FRONT_CLAIMED_POSITION and tags.get(it["ingredient_id"], {}).get("고시")]
    return {"avoid": _split(row["avoid"]), "irritants": irritant_names(items, tags), "actives": actives,
            "front_claimed": front, "skin_use": row["skin_use"], "main_effect": main,
            "category": row["category"], "situations": _split(row["situations"])}


def load_owned(conn, profile_id: int) -> list[dict]:
    """프로필의 보유 제품을 비교·표시에 필요한 내용과 함께 읽는다(선반과 확인하기가 함께 쓴다)."""
    today = date.today()
    skin = latest_skin(conn, profile_id)
    skin_type = skin["skin_type"] if skin else None
    conditions = json.loads(skin["conditions"]) if skin and skin["conditions"] else {}
    tags = load_tags(conn)
    roles = load_roles(conn)
    active_ids = _active_ids(conn)
    rows = conn.execute(
        "SELECT p.*, c.name AS category FROM product p JOIN category c ON c.id = p.category_id"
        " WHERE p.profile_id = ? ORDER BY c.id, p.id", (profile_id,)).fetchall()
    result = []
    for r in rows:
        items = [dict(x) for x in conn.execute(
            "SELECT position, raw_name, ingredient_id, below_1pct FROM product_ingredient WHERE product_id = ?"
            " ORDER BY position", (r["id"],))]
        adv = advertise(r["name"], _split(r["claimed_effects"]), items, tags)
        profile = effect_profile(items, tags, adv["effects"])
        main = product_main_effect(items, tags, profile, adv["effects"])
        dl = deadlines(r["opened_on"], r["expires_on"], r["pao_months"])
        remaining, estimated = estimate_remaining(r, today, dl["use_by"])
        days_left = (dl["use_by"] - today).days if dl["use_by"] else None
        empty_on = expected_empty(r, dl["use_by"])
        dormant = overlap.is_dormant(r["skin_use"], skin_type)
        touched = last_touched(r)
        result.append({
            "id": r["id"], "name": r["name"], "brand": r["brand"], "category": r["category"],
            "container": r["container"], "price": r["price"], "volume": r["volume"],
            "opened_on": r["opened_on"], "expires_on": r["expires_on"], "pao_months": r["pao_months"],
            "after_open": dl["after_open"].isoformat() if dl["after_open"] else None,
            "use_by": dl["use_by"].isoformat() if dl["use_by"] else None,
            "empty_on": empty_on.isoformat() if empty_on else None,
            "skin_use": r["skin_use"], "skin_label": SKIN_USES.get(r["skin_use"], ""),
            "season": r["season"], "season_label": SEASONS.get(r["season"], ""),
            "time_of_day": r["time_of_day"], "time_label": TIMES.get(r["time_of_day"], ""),
            "situations": _split(r["situations"]), "avoid": _split(r["avoid"]),
            "irritants": irritant_names(items, tags),                       # 자극 주의 표시
            "main_effect": main, "effects": _sorted_effects(profile)[:3],
            **explain(items, tags, profile, adv, main),
            "remaining": remaining, "remaining_estimated": estimated,
            "days_left": days_left,
            "expiry_soon": days_left is not None and days_left <= config.EXPIRY_SOON_DAYS,
            "dormant": dormant,                                            # 지금 피부와 안 맞음(흐리게)
            "asleep": overlap.is_asleep(touched, today, dormant),           # 6개월 이상 안 씀(먼지 선)
            "last_touched": touched.isoformat() if touched else None,
            "key_ingredients": key_ingredient_lines(items, tags, roles),
            # 지금 피부 상태 때문에 오늘은 쉬어 가는 이유(선반의 병에 큰 ✕). 비어 있으면 써도 됨
            "rest": overlap.rest_reasons(rest_facts(items, tags, active_ids, r, main), conditions),
            "items": items, "advertised_effects": adv["effects"],  # 비교(확인하기)에 쓴다
            "heroes": overlap.name_heroes(r["name"], load_hero_keywords()),
        })
    return result


@router.get("/profiles/{profile_id}/products")
def list_products(profile_id: int):
    """선반에 그릴 제품 목록. 주력 효능(액체 색), 남은 양, 기한, 예상 소진일을 함께 준다."""
    with connect() as conn:
        products = load_owned(conn, profile_id)
    for p in products:
        del p["items"], p["advertised_effects"], p["heroes"]  # 선반에는 필요 없다
    return products


def routine_shelf(conn, profile_id: int) -> list[dict]:
    """조합 추천(overlap.build_routine)에 넘길 선반: 제품마다 레티노이드·산·비타민C 여부와 지금 쓸 수 있는지."""
    retinoid, acid, vitc = _ids(conn, config.PM_ANYWHERE), _ids(conn, config.PM_ABOVE_1PCT), _ids(conn, config.AM_INGREDIENTS)
    has = lambda items, ids, above: any(it["ingredient_id"] in ids and not (above and it["below_1pct"]) for it in items)
    return [{"name": f"{p['brand']} {p['name']}".strip() if p["brand"] else p["name"], "category": p["category"],
             "main_effect": p["main_effect"], "time_of_day": p["time_of_day"],
             "retinoid": has(p["items"], retinoid, False), "acid": has(p["items"], acid, True), "vitc": has(p["items"], vitc, True),
             "usable": not p["rest"] and not p["dormant"],
             "rest_reason": (p["rest"][0] if p["rest"] else ("지금 피부 타입엔 안 맞아요" if p["dormant"] else None))}
            for p in load_owned(conn, profile_id) if p["main_effect"]]


@router.get("/profiles/{profile_id}/routine")
def get_routine(profile_id: int, concern: str):
    """조합 추천: 피부 고민 하나에 선반 제품으로 아침·저녁 순서. 선반에 없는 효능만 '살 것'(합격 기준 4)."""
    if concern not in config.CONCERNS:
        raise HTTPException(400, f"고민은 {', '.join(config.CONCERNS)} 중 하나예요.")
    with connect() as conn:
        return overlap.build_routine(concern, routine_shelf(conn, profile_id))


@router.get("/profiles/{profile_id}/needs")
def list_needs(profile_id: int):
    """지금 필요한 제품(빈칸 찾기): 기본(수분, 보습·장벽)과 오늘 피부 상태에 맞는 제품이 지금 쓸 수 있게 있는지."""
    with connect() as conn:
        skin = latest_skin(conn, profile_id)
        conditions = json.loads(skin["conditions"]) if skin and skin["conditions"] else {}
        products = load_owned(conn, profile_id)
    return overlap.needs(products, conditions)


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


def _remove(conn, product_id: int) -> None:
    """제품과 그 성분 표를 지운다. 장부·확인 기록은 남기고 제품 연결만 끊는다."""
    conn.execute("DELETE FROM product_ingredient WHERE product_id = ?", (product_id,))
    conn.execute("DELETE FROM product_concentration WHERE product_id = ?", (product_id,))
    conn.execute("UPDATE ledger_entry SET product_id = NULL WHERE product_id = ?", (product_id,))
    conn.execute("UPDATE check_result SET closest_product_id = NULL WHERE closest_product_id = ?", (product_id,))
    conn.execute("DELETE FROM product WHERE id = ?", (product_id,))


@router.post("/products/{product_id}/used-up")
def used_up(product_id: int):
    """'다 썼어요': 장부에 '비움'(산 가격만큼 선반 총액이 줄어듦)을 적고 선반에서 내린다."""
    with connect() as conn:
        p = conn.execute("SELECT profile_id, name, price FROM product WHERE id = ?", (product_id,)).fetchone()
        if not p:
            raise HTTPException(404, "제품을 찾지 못했어요.")
        conn.execute("INSERT INTO ledger_entry (profile_id, entry_on, kind, product_name, amount) VALUES (?,?,?,?,?)",
                     (p["profile_id"], date.today().isoformat(), "비움", p["name"], p["price"] or 0))
        _remove(conn, product_id)
        conn.commit()
    return {"ok": True}


@router.delete("/products/{product_id}")
def delete_product(product_id: int):
    """'잘못 올렸어요': 기록 없이 지운다. 올릴 때 적힌 장부의 '들임'도 함께 지운다."""
    with connect() as conn:
        if not conn.execute("SELECT 1 FROM product WHERE id = ?", (product_id,)).fetchone():
            raise HTTPException(404, "제품을 찾지 못했어요.")
        conn.execute("DELETE FROM ledger_entry WHERE product_id = ? AND kind = '들임'", (product_id,))
        _remove(conn, product_id)
        conn.commit()
    return {"ok": True}
