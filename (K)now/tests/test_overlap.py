"""중복도 계산 모듈 단위 테스트(5단계 부분: 가중치, 효능 분포, 주력 효능, 쓰는 시기 추천).

기준값은 바뀔 수 있으므로 숫자를 직접 쓰지 않고 config에서 읽어 비교한다.
"""
from app.core import config
from app.core.overlap import effect_profile, main_effect, recommend_season, weight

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


def test_쓰는_시기_추천():
    tags = {**TAGS, 5: {"효능": ["피지·모공"], "특성": []}}
    # 유분·밀폐 성분이 앞쪽에 있으면 건조할 때용
    assert recommend_season(items(3, 1), tags) == "dry"
    # 유분 성분이 없는 수분 제품은 건성 피부에도 쓰므로 연중
    assert recommend_season(items(1, 2, 4), tags) == "all"
    # 주력 효능이 피지·모공이면 유분 많을 때용
    assert recommend_season(items(5, 1, 4), tags) == "oily"
    # 유분 성분이 앞쪽을 벗어나 있으면 건조할 때용이 아니다
    filler = [None] * config.OIL_DRY_WITHIN
    assert recommend_season(items(*filler, 3), tags) == "all"
