"""중복도 계산 모듈. DB·웹을 모르는 순수 함수만 둔다(단위 테스트를 쉽게 하기 위해).

지금(5단계)은 선반에 필요한 부분만 있다: 성분 가중치, 효능 분포, 주력 효능, 쓰는 시기 추천.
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


def recommend_season(items: list[dict], tags_of: dict[int, dict]) -> str:
    """쓰는 시기를 추천한다. 최종 선택은 사용자가 한다.

    - 앞쪽(OIL_DRY_WITHIN번째 안)에 유분·밀폐 성분이 있으면 'dry'(건조할 때용): 리치한 제품
    - 아니고 주력 효능이 피지·모공·트러블이면 'oily'(유분 많을 때용): 유분 많은 피부를 위해 만든 제품
    - 그 밖은 'all'(연중). 유분이 없는 수분 제품도 건성 피부에 쓰므로 연중이다.
    """
    oily_front = any(
        it["position"] <= config.OIL_DRY_WITHIN and it["ingredient_id"] is not None
        and "유분·밀폐" in tags_of.get(it["ingredient_id"], {}).get("특성", [])
        for it in items
    )
    if oily_front:
        return "dry"
    if main_effect(effect_profile(items, tags_of)) in config.OILY_SKIN_EFFECTS:
        return "oily"
    return "all"
