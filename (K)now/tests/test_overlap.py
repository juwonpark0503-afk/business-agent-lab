"""중복도 계산 모듈 단위 테스트(5단계 부분: 가중치, 효능 분포, 주력 효능, 쓰는 시기 추천).

기준값은 바뀔 수 있으므로 숫자를 직접 쓰지 않고 config에서 읽어 비교한다.
"""
from app.core import config
from app.core.overlap import (effect_profile, main_effect, recommend_season, recommend_situations, recommend_skin,
                              recommend_time, weight)

# 가짜 사전: 1=히알루론산(수분), 2=나이아신아마이드(미백·톤), 3=시어버터(보습, 유분·밀폐), 4=페녹시에탄올(태그 없음)
TAGS = {
    1: {"효능": ["수분"], "특성": []},
    2: {"효능": ["미백·톤"], "특성": []},
    3: {"효능": ["보습"], "특성": ["유분·밀폐"]},
    4: {"효능": [], "특성": []},
}


def items(*ids, line_after=None):
    """성분 id 순서로 전성분 목록을 만든다. line_after 위치 뒤는 1% 이하로 표시."""
    return [{"position": i, "ingredient_id": x, "below_1pct": line_after is not None and i > line_after}
            for i, x in enumerate(ids, start=1)]


def test_앞쪽_성분일수록_가중치가_크다():
    assert weight(1, False) > weight(6, False) > weight(11, False)
    assert weight(1, True) == config.BELOW_1PCT_WEIGHT


def test_효능_분포와_주력_효능():
    # 미백 성분이 맨 앞, 수분 성분이 1% 기준선 뒤 → 주력은 미백·톤
    its = items(2, 4, 1, line_after=2)
    profile = effect_profile(its, TAGS)
    assert profile == {"미백·톤": weight(1, False), "수분": weight(3, True)}
    assert main_effect(profile) == "미백·톤"


def test_사전에_없는_성분은_효능에_넣지_않는다():
    its = items(None, 1)
    assert effect_profile(its, TAGS) == {"수분": weight(2, False)}
    assert main_effect({}) is None


# 추가 가짜 사전: 5=피지 성분, 6=스쿠알란(보습, 유분·밀폐), 7=레티놀, 8=글라이콜릭애씨드, 9=비타민C,
# 10=병풀(진정), 11=자극 성분(진정이지만 자극 주의)
MORE = {**TAGS,
        5: {"효능": ["피지·모공"], "특성": []}, 6: {"효능": ["보습"], "특성": ["유분·밀폐"]},
        7: {"효능": ["주름"], "특성": ["자극 주의"]}, 8: {"효능": ["각질"], "특성": ["자극 주의"]},
        9: {"효능": ["미백·톤"], "특성": []}, 10: {"효능": ["진정"], "특성": []}, 11: {"효능": ["진정"], "특성": ["자극 주의"]}}


def test_피부_상태_추천():
    assert recommend_skin(items(3, 6, 1), MORE) == "very_dry"  # 앞쪽 유분 성분 2개
    assert recommend_skin(items(3, 1), MORE) == "dry"          # 1개
    assert recommend_skin(items(1, 2, 4), MORE) == "all"       # 유분 없는 수분 제품은 건성 피부에도 쓴다
    assert recommend_skin(items(5, 1, 4), MORE) == "oily"      # 주력 효능이 피지·모공
    filler = [None] * config.OIL_FRONT                         # 유분 성분이 앞쪽을 벗어나면 건조용이 아니다
    assert recommend_skin(items(*filler, 3), MORE) == "all"


def test_계절은_피부_상태에서_이어진다():
    for skin, season in config.SEASON_BY_SKIN.items():
        assert recommend_season(skin) == season


def test_하루_중_추천():
    pm_any, pm_acid, am = {7}, {8}, {9}
    assert recommend_time(items(1, 2, 4, 7, line_after=3), pm_any, pm_acid, am) == "pm"  # 레티놀은 적어도 저녁
    assert recommend_time(items(8, 1, 4), pm_any, pm_acid, am) == "pm"                   # 산이 많으면 저녁
    assert recommend_time(items(1, 4, 8, line_after=2), pm_any, pm_acid, am) == "both"   # 산이 1% 이하면 상관없음
    assert recommend_time(items(9, 1), pm_any, pm_acid, am) == "am"                      # 비타민C는 아침
    assert recommend_time(items(1, 2), pm_any, pm_acid, am) == "both"


def test_상황_추천():
    assert recommend_situations(items(10, 1), MORE) == ["예민할 때"]
    assert "각질 정리할 때" in recommend_situations(items(8, 1), MORE)
    # 자극 주의 성분이 많이 들어 있으면 '예민할 때'로 추천하지 않는다
    assert "예민할 때" not in recommend_situations(items(11, 10), MORE)
    assert recommend_situations(items(None), MORE) == []
