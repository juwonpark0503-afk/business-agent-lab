"""중복도 계산 모듈. DB·웹을 모르는 순수 함수만 둔다(단위 테스트를 쉽게 하기 위해).

지금(5단계)은 선반에 필요한 부분만 있다: 성분 가중치, 효능 분포, 주력 효능,
쓰는 시기 추천(피부 상태·계절·하루 중·상황).
두 제품의 유사도와 No/Know/Now 판정은 6단계에서 이 파일에 더한다.

성분 목록(items)은 app/core/dictionary.analyze()가 돌려주는 모양이다:
    [{"position": 1, "ingredient_id": 3 또는 None, "below_1pct": False}, ...]
태그 표(tags_of)는 {성분 id: {"효능": [...], "특성": [...]}} 모양이다.
"""
from app.core import config


def weight(position: int, below_1pct: bool) -> float:
    """전성분 안 위치로 성분 가중치를 정한다. 앞쪽(함량 많음)일수록 크다."""
    if below_1pct:
        return config.BELOW_1PCT_WEIGHT
    for last_position, w in config.POSITION_WEIGHTS:
        if position <= last_position:
            return w
    return config.DEFAULT_WEIGHT


def effect_profile(items: list[dict], tags_of: dict[int, dict]) -> dict[str, float]:
    """효능 태그별 가중치 합. 예: {"수분": 9.0, "진정": 3.5}

    성분 하나에 효능이 여러 개면 각 효능에 그 성분의 가중치를 모두 더한다.
    사전에 없는 성분(미분류)은 효능을 모르므로 넣지 않는다.
    """
    profile: dict[str, float] = {}
    for it in items:
        tags = tags_of.get(it["ingredient_id"]) if it["ingredient_id"] is not None else None
        if not tags:
            continue
        w = weight(it["position"], it["below_1pct"])
        for effect in tags.get("효능", []):
            profile[effect] = profile.get(effect, 0.0) + w
    return profile


def main_effect(profile: dict[str, float]) -> str | None:
    """가중치 합이 가장 큰 효능 = 주력 효능(병 속 액체 색). 같으면 먼저 나온 효능."""
    if not profile:
        return None
    return max(profile, key=lambda e: profile[e])


def _has_trait(it: dict, tags_of: dict[int, dict], trait: str) -> bool:
    return it["ingredient_id"] is not None and trait in tags_of.get(it["ingredient_id"], {}).get("특성", [])


def recommend_skin(items: list[dict], tags_of: dict[int, dict]) -> str:
    """피부 상태 추천: 'very_dry'(아주 건조할 때), 'dry'(건조할 때), 'oily'(유분 많을 때), 'all'(피부 상관없이).

    앞쪽 유분·밀폐 성분이 많을수록 리치한 제품이라 건조한 피부용으로 본다.
    유분이 앞쪽에 없고 주력 효능이 피지·모공·트러블이면 유분 많은 피부를 위해 만든 제품이다.
    유분 없는 수분 제품은 건성 피부에도 쓰므로 '피부 상관없이'다.
    """
    oils = sum(1 for it in items if it["position"] <= config.OIL_FRONT and _has_trait(it, tags_of, "유분·밀폐"))
    if oils >= config.VERY_DRY_MIN_OILS:
        return "very_dry"
    if oils >= config.DRY_MIN_OILS:
        return "dry"
    if main_effect(effect_profile(items, tags_of)) in config.OILY_SKIN_EFFECTS:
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


def recommend_situations(items: list[dict], tags_of: dict[int, dict]) -> list[str]:
    """상황 추천(여러 개 또는 없음): '예민할 때', '각질 정리할 때', '트러블 날 때'.

    그 상황에 맞는 효능의 가중치가 주력 효능의 SITUATION_RATIO 이상일 때 추천한다.
    """
    profile = effect_profile(items, tags_of)
    top = main_effect(profile)
    if top is None:
        return []
    irritant = any(not it["below_1pct"] and _has_trait(it, tags_of, "자극 주의") for it in items)
    result = []
    for situation, effects in config.SITUATION_EFFECTS.items():
        strongest = max(profile.get(e, 0.0) for e in effects)
        if strongest >= profile[top] * config.SITUATION_RATIO:
            if situation == "예민할 때" and irritant:
                continue
            result.append(situation)
    return result
