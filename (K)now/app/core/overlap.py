"""중복도 계산 모듈. DB·웹을 모르는 순수 함수만 둔다(단위 테스트를 쉽게 하기 위해).

- 선반에 쓰는 것: 성분 가중치, 효능 분포, 주력 효능, 쓰는 시기 추천(피부 상태·계절·하루 중·상황),
  휴면 중·잠자는 자산 판단
- 확인하기에 쓰는 것: 두 제품의 성분 점수, 효능 점수, 유사도, No/Know/Now 판정

성분 목록(items)은 app/core/dictionary.analyze()가 돌려주는 모양이다:
    [{"position": 1, "ingredient_id": 3 또는 None, "below_1pct": False}, ...]
태그 표(tags_of)는 {성분 id: {"효능": [...], "특성": [...]}} 모양이다.
(기능성 고시 성분이면 "고시": "미백·톤", 바탕 성분(글라이콜류)이면 "바탕": True가 더 붙는다.)
"""
import math
import re
from datetime import date

from app.core import config
from app.core.parser import normalize


def weight(position: int, below_1pct: bool) -> float:
    """전성분 안 위치로 성분 가중치를 정한다. 앞쪽(함량 많음)일수록 크다."""
    if below_1pct:
        return config.BELOW_1PCT_WEIGHT
    for last_position, w in config.POSITION_WEIGHTS:
        if position <= last_position:
            return w
    return config.DEFAULT_WEIGHT


def effect_profile(items: list[dict], tags_of: dict[int, dict], advertised=()) -> dict[str, float]:
    """효능 태그별 가중치 합. 예: {"수분": 9.0, "진정": 3.5}

    성분 하나에 효능이 여러 개면 각 효능에 그 성분의 가중치를 모두 더한다.
    단, 제품이 내세우는 효능(advertised)과 겹치는 효능이 있으면 그 효능에만 더한다(2026-12-15).
    예: 메디힐 세럼은 '흔적'을 내세우므로 나이아신아마이드(미백·톤, 흔적, 장벽, 피지·모공)를 흔적으로만 센다.
    사전에 없는 성분(미분류)은 효능을 모르므로 넣지 않는다.
    바탕 성분(글라이콜류)은 거의 모든 제품에 들어가는 성분이라 config.BASE_EFFECT_WEIGHT만큼만 넣는다.
    기능성 고시 성분이 1% 기준선 위에 있으면 그 고시 효능만 config.CLAIMED_EFFECT_FACTOR배로 센다
    (제품이 내세우는 효능이 분포에도 드러나게).
    """
    profile: dict[str, float] = {}
    for it in items:
        tags = tags_of.get(it["ingredient_id"]) if it["ingredient_id"] is not None else None
        if not tags:
            continue
        w = weight(it["position"], it["below_1pct"])
        if tags.get("바탕"):
            w *= config.BASE_EFFECT_WEIGHT
            if w == 0:
                continue
        claimed = tags.get("고시") if not it["below_1pct"] else None
        effects = tags.get("효능", [])
        matched = [e for e in effects if e in advertised]
        for effect in matched or effects:
            factor = config.CLAIMED_EFFECT_FACTOR if effect == claimed else 1.0
            profile[effect] = profile.get(effect, 0.0) + w * factor
    return profile


def effect_shares(profile: dict[str, float]) -> list[dict]:
    """효능 분포를 백분율로(큰 순서). 예: [{"name": "수분", "pct": 41}, ...] 합이 100이 되게 맞춘다."""
    total = sum(profile.values())
    if not total:
        return []
    ranked = sorted(profile.items(), key=lambda x: -x[1])
    pcts = [round(w / total * 100) for _, w in ranked]
    pcts[0] += 100 - sum(pcts)  # 반올림 차이는 가장 큰 효능에 넣는다
    return [{"name": e, "pct": p} for (e, _), p in zip(ranked, pcts) if p > 0]


# ---------------- 제품이 내세우는 효능(2026-12-15) ----------------

def name_hints(name: str, hints: dict[str, list[str]]) -> list[dict]:
    """제품명에 들어 있는 단서 단어로 효능 후보를 찾는다. 띄어쓰기·대소문자는 무시한다.
    hints는 data/name_hints.json의 {효능: [단어, ...]}. 반환: [{"effect": "주름", "words": ["퍼밍"]}, ...]"""
    n = re.sub(r"\s", "", name or "").lower()
    found = []
    for effect, words in hints.items():
        hit = [w for w in words if w.lower() in n]
        if hit:
            found.append({"effect": effect, "words": hit})
    return found


def backing_ingredient(items: list[dict], tags_of: dict[int, dict], effect: str) -> dict | None:
    """그 효능 태그가 있는 성분 중 전성분 맨 앞의 것(바탕 성분 제외). 없으면 None."""
    for it in items:
        tags = tags_of.get(it["ingredient_id"]) if it["ingredient_id"] is not None else None
        if tags and not tags.get("바탕") and effect in tags.get("효능", []):
            return it
    return None


def advertised_effects(items: list[dict], tags_of: dict[int, dict], candidates) -> list[str]:
    """내세우는 효능 후보(제품명 단서, 사용자가 누른 버튼) 중 전성분에 그 효능 성분이 하나라도 있는 것만.
    이름이나 버튼만으로 정하지 않고 성분으로 뒷받침되는지 본다."""
    result = []
    for e in candidates:
        if e not in result and backing_ingredient(items, tags_of, e):
            result.append(e)
    return result


def main_effect(profile: dict[str, float]) -> str | None:
    """가중치 합이 가장 큰 효능 = 주력 효능(병 속 액체 색). 같으면 먼저 나온 효능."""
    if not profile:
        return None
    return max(profile, key=lambda e: profile[e])


def key_ingredients(items: list[dict], tags_of: dict[int, dict], count: int | None = None) -> list[dict]:
    """대표 성분: 효능을 내는 성분 중 앞쪽 몇 개(2026-12-10 사용자 결정).

    - 정제수·증점제처럼 효능 태그가 없는 성분, 글라이콜 같은 바탕 성분, 사전에 없는 성분은 뺀다.
    - 1% 기준선 위이면서 전성분 앞쪽(가중치 2 이상, 10번째까지)에 있는 기능성 고시 성분(제품이 내세우는 성분)을
      먼저, 그다음 전성분 앞쪽(많이 든) 순서. (보존제가 없어 기준선이 안 생기는 제품에서 아데노신처럼
      조금 넣는 성분이 맨 앞에 오지 않게 앞쪽 조건을 둔다.)
    """
    count = config.KEY_INGREDIENT_COUNT if count is None else count
    picked = []
    for it in items:
        tags = tags_of.get(it["ingredient_id"]) if it["ingredient_id"] is not None else None
        if not tags or not tags.get("효능") or tags.get("바탕"):
            continue
        claimed = (bool(tags.get("고시")) and not it["below_1pct"]
                   and weight(it["position"], it["below_1pct"]) >= config.POSITION_WEIGHTS[-1][1])
        picked.append({**it, "effects": tags["효능"], "claimed": claimed})
    picked.sort(key=lambda x: (not x["claimed"], x["position"]))  # 고시 성분 먼저, 그다음 앞쪽
    return picked[:count]


def product_main_effect(items: list[dict], tags_of: dict[int, dict], profile: dict[str, float] | None = None,
                        advertised=()) -> str | None:
    """제품의 주력 효능(병 속 액체 색).

    내세우는 효능(advertised_effects로 성분 확인을 거친 것)이 있으면 그중 효능 점수가 큰 것,
    없으면 효능 가중치 합이 가장 큰 효능. (2026-12-15: '고시 성분이 5번째 안이면 그 효능' 규칙은 뺐다.
    메디힐 마데카소사이드 더마 세럼이 나이아신아마이드 때문에 미백이 되던 문제)"""
    if profile is None:
        profile = effect_profile(items, tags_of, advertised)
    if advertised:
        return max(advertised, key=lambda e: profile.get(e, 0.0))
    # 레티노이드는 조금만 넣어도 그 제품의 목적이 주름이다(2026-12-21 4차: 아이오페 레티놀 세럼·셀리맥스 레티날 크림이
    # 보습 성분이 많아 '보습·장벽'으로 나왔고, 사용자는 "레티날을 넣었으니 보습 장벽 같다는 생각은 안 든다").
    if any(tags_of.get(it["ingredient_id"], {}).get("레티노이드") for it in items if it["ingredient_id"] is not None):
        return "주름"
    return main_effect(profile)


def has_trait(it: dict, tags_of: dict[int, dict], trait: str) -> bool:
    return it["ingredient_id"] is not None and trait in tags_of.get(it["ingredient_id"], {}).get("특성", [])


def recommend_skin(items: list[dict], tags_of: dict[int, dict], advertised=()) -> str:
    """피부 상태 추천: 'very_dry'(아주 건조할 때), 'dry'(건조할 때), 'oily'(유분 많을 때), 'all'(피부 상관없이).

    앞쪽 유분·밀폐 성분이 많을수록 리치한 제품이라 건조한 피부용으로 본다.
    유분이 앞쪽에 없고 주력 효능이 피지·모공·트러블이면 유분 많은 피부를 위해 만든 제품이다.
    유분 없는 수분 제품은 건성 피부에도 쓰므로 '피부 상관없이'다.
    """
    oils = sum(1 for it in items if it["position"] <= config.OIL_FRONT and has_trait(it, tags_of, "유분·밀폐"))
    if oils >= config.VERY_DRY_MIN_OILS:
        return "very_dry"
    if oils >= config.DRY_MIN_OILS:
        return "dry"
    if product_main_effect(items, tags_of, advertised=advertised) in config.OILY_SKIN_EFFECTS:
        return "oily"
    return "all"


def recommend_season(skin: str) -> str:
    """계절 추천: 'winter', 'transition'(환절기), 'summer', 'all'(연중). 피부 상태 추천에서 이어진다."""
    return config.SEASON_BY_SKIN[skin]


def recommend_time(items: list[dict], pm_anywhere: set[int], pm_above_1pct: set[int], am_ids: set[int]) -> str:
    """하루 중 추천: 'pm'(저녁), 'am'(아침), 'both'(아침저녁).

    레티노이드는 적게 들어도 저녁, 산 성분은 1% 기준선 위에 있을 때만 저녁. 그 밖에 비타민C가 있으면 아침.
    성분 id 집합은 config의 이름 목록을 DB에서 찾아 넘긴다.
    """
    for it in items:
        if it["ingredient_id"] in pm_anywhere or (it["ingredient_id"] in pm_above_1pct and not it["below_1pct"]):
            return "pm"
    if any(it["ingredient_id"] in am_ids for it in items):
        return "am"
    return "both"


def irritants_above_line(items: list[dict], tags_of: dict[int, dict]) -> list[dict]:
    """1% 기준선 위에 있는 자극 주의 성분(전성분 순서대로)."""
    return [it for it in items if not it["below_1pct"] and has_trait(it, tags_of, "자극 주의")]


def recommend_avoid(items: list[dict], tags_of: dict[int, dict]) -> list[str]:
    """피할 때 추천: 1% 기준선 위에 자극 주의 성분이 있으면 '예민할 때'는 피한다."""
    return ["예민할 때"] if irritants_above_line(items, tags_of) else []


def situation_name_hints(name: str) -> dict[str, list[str]]:
    """제품명에서 찾은 상황 단서: {"각질 정리할 때": ["모공", "결"]}. 띄어쓰기는 무시한다."""
    plain = (name or "").replace(" ", "")
    found = {}
    for situation, words in config.SITUATION_NAME_HINTS.items():
        hit = sorted((w for w in words if w in plain), key=plain.index)  # 이름에 나오는 순서
        if hit:
            found[situation] = hit
    return found


def recommend_situations(items: list[dict], tags_of: dict[int, dict], advertised=()) -> list[str]:
    """상황 추천(여러 개 또는 없음): '예민할 때', '각질 정리할 때', '트러블 날 때'.

    그 상황에 맞는 효능의 가중치가 주력 효능의 SITUATION_RATIO 이상일 때 추천한다.
    """
    profile = effect_profile(items, tags_of, advertised)
    top = main_effect(profile)
    if top is None:
        return []
    irritant = bool(irritants_above_line(items, tags_of))
    result = []
    for situation, effects in config.SITUATION_EFFECTS.items():
        strongest = max(profile.get(e, 0.0) for e in effects)
        if strongest >= profile[top] * config.SITUATION_RATIO:
            if situation == "예민할 때" and irritant:
                continue
            result.append(situation)
    return result


def add_months(d: date, months: int) -> date:
    """날짜에 개월 수를 더한다(빼려면 음수). 그 달에 없는 날(예: 2월 30일)은 그 달 마지막 날로."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(year, month, day)
        except ValueError:
            continue


def rest_reasons(facts: dict, conditions: dict[str, str]) -> list[str]:
    """지금 피부 상태 때문에 오늘은 쉬어 가는 게 좋은 이유들(없으면 빈 목록 = 써도 됨).

    facts: {"avoid": [...], "irritants": [이름], "actives": [이름], "front_claimed": [이름],
            "skin_use": "very_dry" 등, "main_effect": "수분" 등, "category": "크림" 등, "situations": [...]}
    conditions: 피부 기록의 {상태: 정도}. 규칙은 config.CONDITION_RULES.
    제품이 나빠서가 아니라 지금 피부와 안 맞을 수 있다는 뜻이다.
    """
    reasons = []
    for condition, level in conditions.items():
        checks = config.CONDITION_RULES.get(condition, {}).get(level, ())
        if facts.get("main_effect") in config.CONDITION_KEEP_EFFECTS.get(condition, ()):
            continue
        if set(facts.get("situations", [])) & set(config.CONDITION_KEEP_SITUATIONS.get(condition, ())):
            continue
        hits, shown = [], set()  # shown: 이미 적은 성분은 다시 적지 않는다

        def names(key):
            new = [n for n in facts.get(key, []) if n not in shown][:2]
            shown.update(new)
            return new
        if "avoid" in checks and "예민할 때" in facts.get("avoid", []):
            irritants = names("irritants")
            hits.append(f"자극이 될 수 있는 성분({', '.join(irritants)})" if irritants else "예민할 때는 피하기로 한 제품")
        if "actives" in checks and (actives := names("actives")):
            hits.append(f"레티놀·산·비타민C 성분({', '.join(actives)})")
        if "front_claimed" in checks and (front := names("front_claimed")):
            hits.append(f"앞쪽의 기능성 성분({', '.join(front)})")
        if "very_dry" in checks and facts.get("skin_use") == "very_dry":
            hits.append("모공을 막을 수 있는 리치한 크림" if condition == "트러블" else "열을 가둘 수 있는 리치한 크림")
        if "dry_cream" in checks and facts.get("skin_use") == "dry" and facts.get("category") == "크림":
            hits.append("유분이 꽤 있는 촉촉한 크림")
        if hits:
            reasons.append(f"지금 피부가 {condition}({level})이라 오늘은 쉬어 가요: {', '.join(hits)}")
    return reasons


def _fits(p: dict, rule: dict) -> bool:
    """제품 하나가 필요 규칙(config.NEEDS_*)에 맞는지."""
    return (p.get("main_effect") in rule.get("effects", ()) or p.get("category") in rule.get("categories", ())
            or bool(set(p.get("situations", [])) & set(rule.get("situations", ()))))


def needs(products: list[dict], conditions: dict[str, str]) -> list[dict]:
    """지금 필요한 제품(빈칸 찾기). 지금 쓸 수 있는 제품(✕·흐린 병 제외)으로만 센다.

    products: 선반 제품({"name", "brand", "main_effect", "category", "situations", "rest", "dormant"})
    conditions: 오늘 피부 상태 {상태: 정도}
    반환: [{"kind": "base"|"condition", "label": "수분", "condition": None|"트러블", "have": [제품 이름]}]
    have가 비어 있으면 빈칸이다. 사라고 부추기지 않도록 기본 두 가지와 오늘 피부 상태만 본다.
    """
    usable = [p for p in products if not p.get("rest") and not p.get("dormant")]

    def names(rule):
        return [(p["brand"] + " " if p.get("brand") else "") + p["name"] for p in usable if _fits(p, rule)]
    result = [{"kind": "base", "label": label, "condition": None, "have": names(rule)}
              for label, rule in config.NEEDS_BASE.items()]
    for condition in conditions:
        rule = config.NEEDS_BY_CONDITION.get(condition)
        if rule:
            result.append({"kind": "condition", "label": rule["label"], "condition": condition, "have": names(rule)})
    return result


def is_dormant(skin_use: str | None, skin_type: str | None) -> bool:
    """휴면 중인지(명세 기능 5): 가장 최근 피부 기록과 제품의 '피부 상태'가 안 맞으면 휴면.
    예: 지성 기록인데 '아주 건조할 때' 제품. 피부 기록이 없으면 판단하지 않는다(휴면 아님)."""
    return skin_type is not None and skin_use in config.DORMANT_SKIN_USES.get(skin_type, ())


def is_asleep(last_touched: date | None, today: date, dormant: bool) -> bool:
    """잠자는 자산인지: 마지막으로 손댄 날부터 ASLEEP_MONTHS개월이 지났으면.
    휴면 중인 제품은 철이 아니라 안 쓰는 것이므로 빼고 본다(명세 기능 6)."""
    if dormant or last_touched is None:
        return False
    return last_touched <= add_months(today, -config.ASLEEP_MONTHS)


# ---------------- 두 제품 비교 ----------------

def ingredient_key(it: dict) -> str:
    """성분을 비교할 때 쓰는 열쇠. 사전에 있으면 성분 id, 없으면(미분류) 괄호를 뺀 이름을 정리한 것.
    사전에 없는 성분도 이름이 같으면 겹친 것으로 센다(명세: 미분류는 겹침 계산에만 쓴다)."""
    if it["ingredient_id"] is not None:
        return f"id:{it['ingredient_id']}"
    return "raw:" + normalize(re.sub(r"[(\[{][^)\]}]*[)\]}]", "", it["raw_name"]))


def ingredient_weights(items: list[dict]) -> dict[str, float]:
    """제품의 성분별 가중치. 같은 성분이 두 번 적혀 있으면 큰 쪽을 쓴다."""
    weights: dict[str, float] = {}
    for it in items:
        key = ingredient_key(it)
        weights[key] = max(weights.get(key, 0.0), weight(it["position"], it["below_1pct"]))
    return weights


def ingredient_score(a: dict[str, float], b: dict[str, float]) -> float:
    """성분 점수(0~1) = 겹치는 가중치의 합 / 전체 가중치의 합.

    성분마다 두 제품 중 작은 가중치를 '겹친 만큼', 큰 가중치를 '전체'로 보고 모두 더한다.
    같은 성분이 두 제품 모두 앞쪽에 있으면 점수가 크고, 한쪽에만 있거나 한쪽은 뒤쪽이면 작다.
    """
    keys = set(a) | set(b)
    total = sum(max(a.get(k, 0.0), b.get(k, 0.0)) for k in keys)
    if total == 0:
        return 0.0
    return sum(min(a.get(k, 0.0), b.get(k, 0.0)) for k in keys) / total


def effect_score(a: dict[str, float], b: dict[str, float]) -> float:
    """효능 점수(0~1): 두 제품의 효능 분포가 얼마나 비슷한지(코사인 유사도).

    효능별 가중치 합을 화살표(벡터)로 보고 두 화살표의 방향이 얼마나 같은지 잰다.
    양이 많고 적음보다 '어떤 효능이 어떤 비율로 섞였는지'가 같을수록 1에 가깝다.
    """
    dot = sum(a[e] * b.get(e, 0.0) for e in a)
    size = math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    return dot / size if size else 0.0


def same_purpose(category_a: str, category_b: str) -> bool:
    """카테고리 용도가 같은지(세럼·앰플·에센스는 같은 용도, 크림은 따로)."""
    group = config.PURPOSE_GROUPS
    return group.get(category_a, category_a) == group.get(category_b, category_b)


def key_effect_ingredients(items: list[dict], tags_of: dict, effect: str | None) -> list[str]:
    """주력 효능을 맡는 대표 성분(앞에서 KEY_EFFECT_COUNT개, 바탕 성분 제외). 성분 열쇠 목록.
    예: 미백 제품이면 [나이아신아마이드, 트라넥사믹애씨드, ...]. 이것으로 '같은 방식인지'를 본다."""
    keys = []
    for it in items:
        tags = tags_of.get(it["ingredient_id"])
        if effect and tags and not tags.get("바탕") and effect in tags.get("효능", []):
            keys.append(ingredient_key(it))
    return keys[:config.KEY_EFFECT_COUNT]


def seasons_apart(skin_a: str | None, skin_b: str | None) -> bool:
    """쓰는 계절이 다른지: 피부 상태가 SKIN_USE_APART 이상 떨어지면(겨울 리치 크림 ↔ 여름 젤 크림)."""
    order = config.SKIN_USE_ORDER
    if skin_a not in order or skin_b not in order:
        return False
    return abs(order.index(skin_a) - order.index(skin_b)) >= config.SKIN_USE_APART


def recognition(items: list[dict]) -> float:
    """인식률: 붙여 넣은 성분 중 사전에 있는 성분의 비율(0~1). 낮으면 판정이 부정확해서 보류한다."""
    return sum(1 for it in items if it["ingredient_id"] is not None) / len(items) if items else 0.0


def verdict_by_similarity(similarity: float, purpose_same: bool, apart: bool) -> str:
    """제안서 규칙. No는 같은 역할(세럼·앰플·에센스끼리, 크림끼리)이고 쓰는 계절이 멀지 않을 때만.
    - No: 유사도 NO_THRESHOLD 이상 / Know: KNOW_THRESHOLD 이상(또는 No 조건만 못 채움) / Now: 그 외"""
    if similarity >= config.NO_THRESHOLD and purpose_same and not apart:
        return "No"
    if similarity >= config.KNOW_THRESHOLD:
        return "Know"
    return "Now"


def name_heroes(name: str, table: dict[str, list[str]]) -> set[str]:
    """제품명에 적힌 핵심 성분들(띄어쓰기·대소문자 무시). 예: "PDRN 핑크 펩타이드 앰플" -> {"PDRN", "펩타이드"}"""
    n = (name or "").lower().replace(" ", "")
    return {hero for hero, words in table.items() if any(w in n for w in words)}


def verdict_by_hero(similarity: float, purpose_same: bool, apart: bool, hero_shared: bool) -> str:
    """'hero' 규칙(2026-12-20, 정답 조정용 20쌍에서 찾음): 제안서 규칙에 '이름의 핵심 성분'을 더했다.
    사용자는 이름에 같은 핵심 성분(PDRN, 히알루론산 등)이 있으면 "겹치지만 차이를 알고 살 수도"라고 답했다.
    - No: 같은 역할·계절 멀지 않음·유사도 NO_THRESHOLD 이상 (제안서와 같음)
    - Know: 이름의 핵심 성분이 같거나, 유사도 HERO_KNOW_THRESHOLD 이상
    - Now: 그 외"""
    if similarity >= config.NO_THRESHOLD and purpose_same and not apart:
        return "No"
    if hero_shared or similarity >= config.HERO_KNOW_THRESHOLD:
        return "Know"
    return "Now"


def verdict_by_parts(ing: float, eff: float, purpose_same: bool, apart: bool, hero_shared: bool) -> str:
    """'parts' 규칙(2026-12-20 2차, 정답 30쌍 전부로 찾음). 유사도(50:50) 하나로 보지 않고 둘을 따로 본다.
    사용자 답을 보면 효능이 비슷한 건 흔해서(30쌍 대부분 70% 이상) No의 근거가 되지 않고,
    같은 성분이 실제로 많이 겹칠 때만 No였다. 효능이 아주 비슷하거나 이름의 핵심 성분이 같으면 '차이 알고 살 수도'."""
    if ing >= config.PARTS_NO_INGREDIENT and purpose_same and not apart:
        return "No"
    if eff >= config.PARTS_KNOW_EFFECT or hero_shared:
        return "Know"
    return "Now"


def verdict_by_informed(ing: float, eff: float, purpose_same: bool, apart: bool, hero_shared: bool,
                        main_a=None, main_b=None) -> str:
    """'informed' 규칙(2026-12-20 3차). 사용자가 성분까지 보고 답하니, 이름의 핵심 성분이 같은 같은 종류 제품은 '안 살래요'였다.
    바르는 단계가 다르면(세럼 ↔ 크림 등, 2026-12-21): 같은 기능성 주력(미백·주름 등)일 때만 Know, 그 밖에는 Now."""
    if not purpose_same and main_a is not None:
        return "Know" if main_a == main_b and main_a not in config.BASIC_EFFECTS else "Now"
    if purpose_same and not apart and (ing >= config.PARTS_NO_INGREDIENT or hero_shared):
        return "No"
    if eff >= config.PARTS_KNOW_EFFECT:
        return "Know"
    return "Now"


def hero_in_formula(heroes, items: list[dict]) -> list[dict]:
    """이름에 내세운 핵심 성분(name_heroes)이 전성분 몇 번째에 있는지, 1% 이하로 추정되는지.
    반환: [{"hero": "콜라겐", "position": 23, "below_1pct": True}], 전성분에 없으면 position None."""
    out = []
    for hero in heroes:
        words = config.HERO_INGREDIENT_WORDS.get(hero, [hero.lower()])
        hit = next((it for it in items if any(w in it["raw_name"].lower() for w in words)), None)
        out.append({"hero": hero, "position": hit["position"] if hit else None,
                    "below_1pct": bool(hit and hit["below_1pct"])})
    return out


def same_job_owned(new_main, category: str, owned: list[dict]) -> list[dict]:
    """선반에서 사려는 제품과 같은 단계이고 같은 일을 하는 제품. 수분과 보습·장벽은 같은 일(기본 보습)로 센다.
    owned의 제품: name, category, main_effect"""
    if not new_main:
        return []
    basic = config.BASIC_EFFECTS
    return [p for p in owned if same_purpose(category, p["category"])
            and (p["main_effect"] == new_main or (new_main in basic and p["main_effect"] in basic))]


def enough_owned(new_main, category: str, owned: list[dict]) -> bool:
    """같은 일을 하는 제품을 이미 충분히 가졌는지: 세럼·앰플·에센스는 ENOUGH_LIQUID개, 크림은 ENOUGH_CREAM개 이상."""
    limit = config.ENOUGH_CREAM if category == "크림" else config.ENOUGH_LIQUID
    return len(same_job_owned(new_main, category, owned)) >= limit


def signature_ingredients(items: list[dict], tags_of: dict) -> list[str]:
    """guide 판정의 대표 성분: 대표 성분(key_ingredients) 중 흔한 바탕·사용감 성분(config.KEY_COMMON)을 빼고 앞에서
    KEY_SIGNATURE_COUNT개. 성분 열쇠 목록. 예: 아누아 PDRN 수분 크림 -> [나이아신아마이드], 토리든 인텐시브 크림 -> [판테놀]"""
    keys = [ingredient_key(k) for k in key_ingredients(items, tags_of, 99)
            if not tags_of.get(k["ingredient_id"], {}).get("흔함")]
    return keys[:config.KEY_SIGNATURE_COUNT]


def _job(main: str, cream: bool) -> str:
    """'하는 일'. 세럼·앰플·에센스에서는 수분과 보습·장벽을 같은 일(기본 보습)로 본다. 크림에서는 나눈다."""
    return "기본 보습" if main in config.BASIC_EFFECTS and not cream else main


def verdict_by_guide(purpose_same: bool, apart: bool, main_a, main_b, sig_shared: bool, cream: bool,
                     hero_shared: bool = False) -> str:
    """'guide' 규칙(2026-12-21): 정답 기준(docs/정답-기준.md)을 그대로 옮긴 것. 점수 기준값이 없다.
    1) 하는 일(주력 효능)이 다르면 Now. 세럼·앰플·에센스끼리는 수분과 보습·장벽을 같은 일로 본다.
    2) 하는 일이 같으면 대표 성분(signature_ingredients)이 같을 때 No, 다르면 Know.
    3) 크림끼리 수분 ↔ 보습·장벽이면 Know(장벽 크림은 수분 크림 일을 대체로 하지만 반대는 다 못 함).
    4) 바르는 단계가 다르면 같은 기능성이거나 이름의 핵심 성분이 같을 때(PDRN 크림 ↔ PDRN 앰플, 2026-12-21 4차) Know,
       그 밖에는 Now. 쓰는 계절이 멀면 No 대신 Know."""
    if main_a is None or main_b is None:
        return "Now"
    basic = config.BASIC_EFFECTS
    if not purpose_same:
        return "Know" if (main_a == main_b and main_a not in basic) or hero_shared else "Now"
    if cream and main_a != main_b and main_a in basic and main_b in basic:
        return "Know"
    if _job(main_a, cream) != _job(main_b, cream):
        return "Now"
    return "No" if sig_shared and not apart else "Know"


def guide_why(purpose_same: bool, apart: bool, main_a, main_b, sig_shared: bool, cream: bool, sig_name: str = "",
              hero_shared: bool = False) -> str:
    """guide 규칙의 판정 이유 한 줄."""
    basic = config.BASIC_EFFECTS
    if main_a is None or main_b is None:
        return "하는 일을 알 수 없어 겹친다고 보지 않았어요"
    if not purpose_same:
        if main_a == main_b and main_a not in basic:
            return f"바르는 단계는 다르지만 같은 기능({main_a})을 두 번 사는 거예요"
        if hero_shared:
            return "바르는 단계는 다르지만 이름에 내세운 핵심 성분이 같아요"
        return "바르는 단계와 역할이 달라 같이 써도 돼요"
    if cream and main_a != main_b and main_a in basic and main_b in basic:
        return f"둘 다 보습 크림이지만 {main_a} 크림과 {main_b} 크림은 하는 일이 조금 달라요"
    if _job(main_a, cream) != _job(main_b, cream):
        return f"하는 일이 달라요({main_a} / {main_b})"
    job = "보습" if _job(main_a, cream) == "기본 보습" else main_a
    if sig_shared and not apart:
        return f"같은 {job} 제품이고 대표 성분도 같아요" + (f"({sig_name})" if sig_name else "")
    if sig_shared:
        return f"같은 {job} 제품이지만 쓰는 계절이 달라요"
    return f"같은 {job} 제품이지만 대표 성분이 달라요"


def informed_why(ing: float, eff: float, purpose_same: bool, apart: bool, hero_shared: bool,
                 main_a=None, main_b=None) -> str:
    """informed 규칙의 판정 이유 한 줄."""
    i, e = round(ing * 100), round(eff * 100)
    if not purpose_same and main_a is not None:
        if main_a == main_b and main_a not in config.BASIC_EFFECTS:
            return f"바르는 단계는 다르지만 같은 기능({main_a})을 두 번 사는 거예요"
        return "바르는 단계와 역할이 달라 같이 써도 돼요"
    if purpose_same and not apart and ing >= config.PARTS_NO_INGREDIENT:
        return f"같은 종류이고 성분이 {i}% 겹쳐요(기준 {round(config.PARTS_NO_INGREDIENT * 100)}%)"
    if purpose_same and not apart and hero_shared:
        return f"같은 종류이고 이름에 같은 핵심 성분이 있어요. 하는 일은 {e}% 비슷해요"
    if not purpose_same and (ing >= config.PARTS_NO_INGREDIENT or hero_shared):
        return f"성분이 비슷하지만 종류가 달라 바르는 단계가 달라요"
    if apart and (ing >= config.PARTS_NO_INGREDIENT or hero_shared):
        return f"성분이 비슷하지만 쓰는 계절이 달라요"
    if eff >= config.PARTS_KNOW_EFFECT:
        return f"하는 일이 {e}% 비슷하지만 성분은 {i}%만 겹쳐요"
    return f"성분 {i}%, 하는 일 {e}%로 겹치는 게 적어요"


def parts_why(ing: float, eff: float, purpose_same: bool, apart: bool, hero_shared: bool) -> str:
    """parts 규칙의 판정 이유 한 줄."""
    i, e = round(ing * 100), round(eff * 100)
    if ing >= config.PARTS_NO_INGREDIENT:
        if not purpose_same:
            return f"성분이 {i}% 겹치지만 종류가 달라 바르는 단계가 달라요"
        if apart:
            return f"성분이 {i}% 겹치지만 쓰는 계절이 달라요"
        return f"같은 종류이고 성분이 {i}% 겹쳐요(기준 {round(config.PARTS_NO_INGREDIENT * 100)}%)"
    if hero_shared:
        return f"이름에 같은 핵심 성분이 있어요. 성분은 {i}%만 겹쳐요"
    if eff >= config.PARTS_KNOW_EFFECT:
        return f"하는 일이 {e}% 비슷하지만 성분은 {i}%만 겹쳐요"
    return f"성분 {i}%, 하는 일 {e}%로 겹치는 게 적어요"


def verdict_by_effect(main_same: bool, purpose_same: bool, apart: bool, key_shared: bool) -> str:
    """'effect' 규칙(2026-12-19 사용자 결정).

    - Now: 주력 효능(병 색)이 다름
    - Know: 병 색은 같지만 종류가 다르거나(앰플 ↔ 크림), 쓰는 계절이 멀거나,
            대표 성분이 안 겹침(같은 미백이어도 방식이 다름)
    - No: 같은 종류·같은 병 색에 대표 성분도 겹침
    """
    if not main_same:
        return "Now"
    if not purpose_same or apart or not key_shared:
        return "Know"
    return "No"


def similarity_why(sim: float, purpose_same: bool, apart: bool) -> str:
    """제안서 규칙의 판정 이유 한 줄."""
    pct, no, know = round(sim * 100), round(config.NO_THRESHOLD * 100), round(config.KNOW_THRESHOLD * 100)
    if sim >= config.NO_THRESHOLD:
        if not purpose_same:
            return f"유사도 {pct}%로 높지만 종류가 달라 바르는 단계가 달라요"
        if apart:
            return f"유사도 {pct}%로 높지만 쓰는 계절이 달라요"
        return f"같은 종류이고 유사도 {pct}%로 기준({no}%) 이상이에요"
    if sim >= config.KNOW_THRESHOLD:
        return f"유사도 {pct}%로 일부 겹쳐요(기준 {know}~{no}%)"
    return f"유사도 {pct}%로 겹치는 게 적어요"


def verdict_why(main_a, main_b, purpose_same: bool, apart: bool, key_shared: bool) -> str:
    """판정 이유 한 줄(화면에 보여 준다). verdict()와 같은 순서로 본다."""
    if main_a is None or main_a != main_b:
        return "주력 효능이 달라요"
    if not purpose_same:
        return f"같은 {main_a} 제품이지만 종류가 달라 바르는 단계가 달라요"
    if apart:
        return f"같은 {main_a} 제품이지만 쓰는 계절이 달라요"
    if not key_shared:
        return f"같은 {main_a} 제품이지만 대표 성분이 달라요"
    return f"같은 {main_a} 제품이고 대표 성분도 겹쳐요"


VERDICT_ORDER = {"No": 2, "Know": 1, "Now": 0}  # 여러 제품과 비교했을 때 가장 강한 판정을 쓴다


def compare(new: dict, owned: dict) -> dict:
    """사려는 제품(new)과 보유 제품(owned) 하나를 비교한다.

    제품 모양: {"items": [...], "category": "세럼", "skin_use": "all", "advertised": ["수분"](없어도 됨)}
    반환: 성분 점수, 효능 점수, 유사도, 판정, 겹친 성분 열쇠와 가중치
    """
    wa, wb = ingredient_weights(new["items"]), ingredient_weights(owned["items"])
    tags = new["tags_of"]
    adv_a, adv_b = new.get("advertised", ()), owned.get("advertised", ())
    pa, pb = effect_profile(new["items"], tags, adv_a), effect_profile(owned["items"], tags, adv_b)
    ing, eff = ingredient_score(wa, wb), effect_score(pa, pb)
    sim = ing * config.INGREDIENT_RATIO + eff * config.EFFECT_RATIO
    main_a, main_b = product_main_effect(new["items"], tags, pa, adv_a), product_main_effect(owned["items"], tags, pb, adv_b)
    keys_a = key_effect_ingredients(new["items"], tags, main_a)
    keys_b = key_effect_ingredients(owned["items"], tags, main_b)
    key_shared = bool(set(keys_a) & set(keys_b))
    purpose_same = same_purpose(new["category"], owned["category"])
    apart = seasons_apart(new["skin_use"], owned["skin_use"])
    # 두 규칙을 모두 계산해 둔다(정답 데이터로 비교). 화면에 쓰는 판정은 config.VERDICT_RULE
    hero_shared = bool(set(new.get("heroes", ())) & set(owned.get("heroes", ())))
    # guide 규칙: 대표 성분(흔한 성분 뺌)이 같은지, 둘 다 크림인지
    sig_a, sig_b = signature_ingredients(new["items"], tags), signature_ingredients(owned["items"], tags)
    sig_shared = bool(set(sig_a) & set(sig_b))
    sig_name = next((it["raw_name"] for it in new["items"] if ingredient_key(it) in set(sig_a) & set(sig_b)), "")
    sig_name = re.sub(r"\s*[(\[{][^)\]}]*[)\]}]", "", sig_name)
    cream = new["category"] == "크림" and owned["category"] == "크림"
    verdicts = {"similarity": verdict_by_similarity(sim, purpose_same, apart),
                "effect": verdict_by_effect(main_a is not None and main_a == main_b, purpose_same, apart, key_shared),
                "hero": verdict_by_hero(sim, purpose_same, apart, hero_shared),
                "parts": verdict_by_parts(ing, eff, purpose_same, apart, hero_shared),
                "informed": verdict_by_informed(ing, eff, purpose_same, apart, hero_shared, main_a, main_b),
                "guide": verdict_by_guide(purpose_same, apart, main_a, main_b, sig_shared, cream, hero_shared)}
    result = verdicts[config.VERDICT_RULE]
    # 겹친 성분: 가중치가 큰 순서, 같으면 사려는 제품의 전성분 순서
    shared = sorted(((k, wa[k], wb[k]) for k in wa if k in wb), key=lambda x: -(x[1] + x[2]))
    return {"ingredient_score": ing, "effect_score": eff, "similarity": sim, "verdict": result,
            "verdicts": verdicts,
            "why": {"similarity": lambda: similarity_why(sim, purpose_same, apart),
                    "hero": lambda: similarity_why(sim, purpose_same, apart),
                    "parts": lambda: parts_why(ing, eff, purpose_same, apart, hero_shared),
                    "guide": lambda: guide_why(purpose_same, apart, main_a, main_b, sig_shared, cream, sig_name, hero_shared),
                    "informed": lambda: informed_why(ing, eff, purpose_same, apart, hero_shared, main_a, main_b),
                    "effect": lambda: verdict_why(main_a, main_b, purpose_same, apart, key_shared)}[config.VERDICT_RULE](),
            "key_shared": [k for k in keys_a if k in keys_b],
            "main_effect": main_b, "shared": [{"key": k, "weight_new": x, "weight_owned": y} for k, x, y in shared]}


# ---- 조합 추천(합격 기준 4) ----
def build_routine(concern: str, shelf: list[dict]) -> dict:
    """피부 고민 하나에 선반 제품으로 아침·저녁 조합과 순서를 짠다. 순수 함수(숫자·규칙만, LLM 없음).
    shelf의 제품: name, category, main_effect, time_of_day('am'/'pm'/'both'), retinoid, acid, vitc(bool),
                  usable(bool, 지금 피부에 쉬어 가거나 휴면이면 False), rest_reason
    규칙: 1) 고민의 효능마다 지금 쓸 수 있는 제품을 하나씩(묽은 것 하나, 크림 하나까지) 고른다.
          2) 고민에 맞는 크림이 없으면 보습·장벽(없으면 수분) 크림으로 마무리한다.
          3) 레티노이드·산은 저녁만, 비타민C는 아침만. 레티노이드와 산이 같은 저녁이면 산은 '다른 밤에'로 적는다.
          4) 바르는 순서 = ROUTINE_STEP(토너 -> 에센스 -> 세럼·앰플 -> 크림).
          5) '살 것'은 선반에 그 주력 효능 제품이 하나도 없을 때만. 있는데 지금 못 쓰면 '쉬어 가는 제품'으로 알린다.
          6) 고민의 첫 효능(트러블 고민이면 트러블) 제품이 선반에 하나도 없으면 조합을 짜지 않고 없다고 알린다
             (2026-12-21 사용자: 트러블 제품이 없는데 진정·모공 제품으로 조합을 짜 주면 앞뒤가 안 맞는다)."""
    effects = config.CONCERNS[concern]
    owned = {p["main_effect"] for p in shelf}
    core = effects[0]
    if core not in owned:
        return {"concern": concern, "effects": list(effects), "am": [], "pm": [], "missing_core": core,
                "to_buy": [e for e in effects if e not in owned],
                "resting": [{"name": p["name"], "effect": p["main_effect"], "reason": p.get("rest_reason") or "지금 피부엔 쉬어 가요"}
                            for p in shelf if not p["usable"] and p["main_effect"] in effects],
                "notes": [f"선반에 {core} 제품이 없어서 조합을 짤 수 없어요."]}
    usable = [p for p in shelf if p["usable"]]
    picked, liquids = [], 0
    for e in effects:
        for want_cream in (False, True):
            for p in usable:
                if p["main_effect"] != e or p in picked or (p["category"] == "크림") != want_cream:
                    continue
                if want_cream and any(q["category"] == "크림" for q in picked):
                    break
                if not want_cream and liquids >= config.ROUTINE_MAX_LIQUID:
                    break
                picked.append(p)
                liquids += not want_cream
                break
    if not any(p["category"] == "크림" for p in picked):
        for e in config.FINISH_EFFECTS:
            cream = next((p for p in usable if p["category"] == "크림" and p["main_effect"] == e), None)
            if cream:
                picked.append(cream)
                break
    am, pm, notes = [], [], []
    retinoid_pm = any(p["retinoid"] for p in picked)
    for p in picked:
        step = {"name": p["name"], "category": p["category"], "effect": p["main_effect"], "note": ""}
        when = p.get("time_of_day") or "both"
        if p["retinoid"] or p["acid"]:
            when = "pm"
        if p["vitc"]:
            when = "am"
        if when in ("am", "both"):
            am.append(dict(step))
        if when in ("pm", "both"):
            if p["acid"] and not p["retinoid"] and retinoid_pm:
                step["note"] = "레티놀 제품과 다른 밤에 번갈아"
            pm.append(step)
    order = lambda s: config.ROUTINE_STEP.get(s["category"], 9)
    am.sort(key=order)
    pm.sort(key=order)
    resting = [{"name": p["name"], "effect": p["main_effect"], "reason": p.get("rest_reason") or "지금 피부엔 쉬어 가요"}
               for p in shelf if not p["usable"] and p["main_effect"] in effects]
    to_buy = [e for e in effects if e not in owned]
    if not any(p["category"] == "크림" for p in picked):
        notes.append("마무리 크림이 없어요. 지금 쓸 수 있는 보습·장벽 크림이 있으면 마지막에 발라 주세요.")
    if not am and not pm:
        notes.append("지금 선반에 이 고민에 쓸 제품이 없어요.")
    return {"concern": concern, "effects": list(effects), "am": am, "pm": pm, "missing_core": None,
            "to_buy": to_buy, "resting": resting, "notes": notes}
