"""중복도 계산 모듈 단위 테스트(5단계 부분: 가중치, 효능 분포, 주력 효능, 쓰는 시기 추천).

기준값은 바뀔 수 있으므로 숫자를 직접 쓰지 않고 config에서 읽어 비교한다.
"""
from app.core import config, overlap
from app.core.overlap import (advertised_effects, effect_profile, effect_shares, name_hints, key_ingredients, main_effect, product_main_effect, recommend_season, recommend_situations, recommend_skin,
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
    return [{"position": i, "ingredient_id": x, "below_1pct": line_after is not None and i > line_after,
             "raw_name": f"없는성분{i}"}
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


# 바탕 성분(글라이콜, 수분 태그)과 기능성 고시 성분(미백)을 더한 가짜 사전
TAGS_RULES = {**TAGS, 20: {"효능": ["수분"], "특성": [], "바탕": True},
              21: {"효능": ["미백·톤", "장벽"], "특성": [], "고시": "미백·톤"},
              22: {"효능": ["진정"], "특성": []}}


def test_바탕_성분은_효능_점수에_비율만큼만():
    its = items(20, 1)
    expected = weight(2, False) + weight(1, False) * config.BASE_EFFECT_WEIGHT
    assert effect_profile(its, TAGS_RULES) == {"수분": expected}


def test_고시_성분은_효능_분포에서_배수로_센다():
    its = items(22, 22, 22, 22, 21, 22, 22)
    profile = effect_profile(its, TAGS_RULES)
    # 고시 효능만 배수로 센다(같은 성분의 다른 효능 '장벽'은 그대로)
    assert profile["미백·톤"] == weight(5, False) * config.CLAIMED_EFFECT_FACTOR
    assert profile["장벽"] == weight(5, False)
    # 고시 성분이 앞쪽에 있어도 주력 효능을 정하지 않는다(규칙 ⑥ 뺌: 메디힐 마데카소사이드 더마 세럼)
    assert product_main_effect(its, TAGS_RULES) == "진정"


HINTS = {"주름": ["퍼밍", "링클"], "탄력": ["퍼밍"], "미백·톤": ["잡티", "톤"], "수분": ["아쿠아"]}


def test_제품명_단서():
    found = name_hints("블랙 스네일 글로우 퍼밍 크림", HINTS)
    assert found == [{"effect": "주름", "words": ["퍼밍"]}, {"effect": "탄력", "words": ["퍼밍"]}]
    assert name_hints("톤앤 스팟", HINTS)[0]["effect"] == "미백·톤"
    assert name_hints("마데카소사이드 더마 세럼", HINTS) == []


def test_내세우는_효능은_성분으로_뒷받침될_때만():
    its = items(22, 1, 21)  # 진정, 수분, 미백 고시
    assert advertised_effects(its, TAGS_RULES, ["미백·톤", "주름", "수분"]) == ["미백·톤", "수분"]
    # 바탕 성분만 있는 효능은 뒷받침으로 보지 않는다
    assert advertised_effects(items(20, 22), TAGS_RULES, ["수분"]) == []


def test_내세우는_효능이_있으면_주력_효능():
    its = items(22, 22, 22, 1, 21)
    assert product_main_effect(its, TAGS_RULES) == "진정"
    assert product_main_effect(its, TAGS_RULES, advertised=["수분"]) == "수분"
    # 여러 개면 효능 점수가 큰 것
    assert product_main_effect(its, TAGS_RULES, advertised=["수분", "미백·톤"]) == "미백·톤"


def test_내세우는_효능과_겹치는_효능에만_센다():
    # 21은 미백·톤과 장벽. 장벽을 내세우면 미백·톤에는 세지 않는다
    its = items(21, 22)
    assert "미백·톤" in effect_profile(its, TAGS_RULES)
    profile = effect_profile(its, TAGS_RULES, ["장벽"])
    assert "미백·톤" not in profile and profile["장벽"] == weight(1, False)
    # 겹치는 효능이 없는 성분은 그대로
    assert profile["진정"] == weight(2, False)


def test_효능_비율은_합이_100():
    shares = effect_shares({"수분": 2.0, "진정": 1.0, "보습": 1.0})
    assert shares[0]["name"] == "수분" and sum(x["pct"] for x in shares) == 100
    assert effect_shares({}) == []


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


# ---------------- 두 제품 비교 (6단계) ----------------
from app.core.overlap import (compare, effect_score, ingredient_key, ingredient_score, ingredient_weights,
                              same_purpose, verdict_by_effect, verdict_by_similarity)


def product(*ids, category="세럼", skin="all", line_after=None):
    return {"items": items(*ids, line_after=line_after), "category": category, "skin_use": skin, "tags_of": MORE}


def test_성분_점수():
    a = ingredient_weights(items(1, 2, 3))
    assert ingredient_score(a, a) == 1.0                      # 같은 제품
    assert ingredient_score(a, ingredient_weights(items(5, 6))) == 0.0  # 겹치는 성분 없음
    # 같은 성분이어도 한쪽에서 뒤쪽(가중치 작음)이면 앞쪽끼리 겹칠 때보다 점수가 낮다
    front = ingredient_score(a, ingredient_weights(items(1, 5, 6)))
    back = ingredient_score(a, ingredient_weights(items(5, 6, *[None] * 10, 1)))
    assert 0 < back < front < 1


def test_사전에_없는_성분도_이름이_같으면_겹친다():
    x = {"position": 1, "ingredient_id": None, "below_1pct": False, "raw_name": "다시마추출물(10ppm)"}
    y = {"position": 1, "ingredient_id": None, "below_1pct": False, "raw_name": "다시마 추출물"}
    assert ingredient_key(x) == ingredient_key(y)


def test_효능_점수():
    assert abs(effect_score({"수분": 3}, {"수분": 9}) - 1.0) < 1e-9   # 비율이 같으면 1
    assert effect_score({"수분": 3}, {"진정": 3}) == 0.0
    assert effect_score({}, {"수분": 1}) == 0.0
    assert 0 < effect_score({"수분": 3, "진정": 1}, {"수분": 1, "진정": 3}) < 1


def test_용도_묶음():
    assert same_purpose("세럼", "앰플") and same_purpose("에센스", "세럼")
    assert not same_purpose("세럼", "크림")


def test_판정_규칙_제안서():
    """제안서 규칙: 같은 역할이고 유사도 60% 이상이면 No, 30% 이상이면 Know. 기준값을 바꿔도 통과하게 쓴다."""
    no, know = config.NO_THRESHOLD, config.KNOW_THRESHOLD
    assert verdict_by_similarity(no, True, False) == "No"
    assert verdict_by_similarity(no, False, False) == "Know"   # 세럼 ↔ 크림
    assert verdict_by_similarity(no, True, True) == "Know"     # 겨울 리치 크림 ↔ 여름 젤 크림
    assert verdict_by_similarity((no + know) / 2, True, False) == "Know"
    assert verdict_by_similarity(know / 2, True, False) == "Now"


def test_판정_규칙_주력효능():
    """2026-12-19 규칙: 병 색(주력 효능) → 종류 → 계절 → 대표 성분 순서로 본다. 유사도는 쓰지 않는다."""
    assert verdict_by_effect(True, True, False, True) == "No"     # 같은 종류·같은 병 색·대표 성분 겹침
    assert verdict_by_effect(False, True, False, True) == "Now"   # 병 색이 다르면 성분이 겹쳐도 Now
    assert verdict_by_effect(True, False, False, True) == "Know"  # 앰플 ↔ 크림(바르는 단계가 다름)
    assert verdict_by_effect(True, True, True, True) == "Know"    # 겨울 리치 크림 ↔ 여름 젤 크림
    assert verdict_by_effect(True, True, False, False) == "Know"  # 같은 미백이어도 대표 성분이 다름


def test_계절이_먼_것():
    from app.core.overlap import seasons_apart
    assert seasons_apart("very_dry", "all") and seasons_apart("dry", "oily")
    assert not seasons_apart("dry", "all") and not seasons_apart("all", "all")
    assert not seasons_apart(None, "all")


def test_같은_제품은_No_다른_용도는_Now():
    same = compare(product(1, 2, 4), product(1, 2, 4, category="앰플"))
    assert same["similarity"] == 1.0 and same["verdict"] == "No"
    assert [s["key"] for s in same["shared"]][:1] == ["id:1"]
    other = compare(product(5, 4), product(6, 7, category="크림", skin="dry"))
    assert other["verdict"] == "Now"


# ---- 휴면 중·잠자는 자산 (2026-12-06 사용자 결정) ----
def test_휴면_규칙():
    from app.core.overlap import is_dormant
    assert is_dormant("oily", "건성") and not is_dormant("very_dry", "건성")
    assert is_dormant("very_dry", "복합성") and not is_dormant("dry", "복합성")
    assert is_dormant("very_dry", "지성") and is_dormant("dry", "지성") and not is_dormant("oily", "지성")
    # '피부 상관없이'는 언제나, 피부 기록이 없으면 무엇이든 휴면 아님
    assert not any(is_dormant("all", t) for t in ("건성", "복합성", "지성"))
    assert not is_dormant("oily", None)


def test_잠자는_자산():
    from datetime import date
    from app.core import config
    from app.core.overlap import add_months, is_asleep
    today = date(2026, 12, 6)
    limit = add_months(today, -config.ASLEEP_MONTHS)
    assert is_asleep(limit, today, dormant=False)
    assert not is_asleep(date.fromordinal(limit.toordinal() + 1), today, dormant=False)
    assert not is_asleep(limit, today, dormant=True)  # 휴면 제품은 제외
    assert not is_asleep(None, today, dormant=False)
    assert add_months(date(2026, 8, 31), -6) == date(2026, 2, 28)  # 없는 날은 그 달 마지막 날


def test_대표_성분은_효능_성분_중_고시_성분_먼저_그다음_앞쪽():
    # 1=히알루론산(수분), 4=페녹시에탄올(태그 없음), 20=바탕 글라이콜, 21=미백 고시 성분, 22=진정
    its = items(4, 20, 1, 22, 21, 22, 1, line_after=None)
    keys = key_ingredients(its, TAGS_RULES, count=3)
    assert [k["ingredient_id"] for k in keys] == [21, 1, 22]  # 고시 먼저, 바탕·태그 없는 성분은 빠짐
    assert keys[0]["claimed"] and not keys[1]["claimed"]
    # 고시 성분이 뒤쪽(11번째 이후)에 있으면 맨 앞으로 올리지 않는다(아데노신처럼 조금 넣는 경우)
    its = items(1, 22, 1, 22, 1, 22, 1, 22, 1, 22, 21)
    keys = key_ingredients(its, TAGS_RULES)
    assert len(keys) == config.KEY_INGREDIENT_COUNT and 21 not in [k["ingredient_id"] for k in keys]


def test_recommend_avoid_when_irritant_above_line():
    from app.core import overlap
    """1% 기준선 위에 자극 주의 성분이 있으면 '예민할 때는 피하기'를 추천한다."""
    tags = {1: {"효능": ["수분"]}, 2: {"효능": ["미백·톤"], "특성": ["자극 주의"]}}
    above = [{"position": 1, "raw_name": "a", "ingredient_id": 1, "below_1pct": False},
             {"position": 2, "raw_name": "b", "ingredient_id": 2, "below_1pct": False}]
    below = [above[0], {**above[1], "below_1pct": True}]
    assert overlap.recommend_avoid(above, tags) == ["예민할 때"]
    assert overlap.recommend_avoid(below, tags) == []


def test_situation_name_hints():
    """제품명의 '결'·'모공'은 각질 정리할 때 쓰는 제품의 단서(띄어쓰기 무시)."""
    from app.core import overlap
    assert overlap.situation_name_hints("3번 보들보들 모공결세럼") == {"각질 정리할 때": ["모공", "결"]}
    assert overlap.situation_name_hints("다이브인 세럼") == {}


def test_rest_reasons_by_condition_and_level():
    """지금 피부 상태·정도에 따라 오늘은 쉬어 가는 제품(2026-12-19 사용자 결정)."""
    from app.core import overlap
    serum = {"avoid": ["예민할 때"], "irritants": ["코직애씨드"], "actives": [], "front_claimed": [],
             "skin_use": "oily", "main_effect": "피지·모공"}
    vitc = {"avoid": [], "irritants": [], "actives": ["아스코빅애씨드"], "front_claimed": ["아스코빅애씨드"],
            "skin_use": "all", "main_effect": "미백·톤"}
    rich = {"avoid": [], "irritants": [], "actives": [], "front_claimed": [], "skin_use": "very_dry", "main_effect": "보습·장벽"}
    # 조금만 따가워도 '예민할 때는 피하기' 제품은 쉰다
    assert "코직애씨드" in overlap.rest_reasons(serum, {"따갑고 건조함": "조금"})[0]
    assert overlap.rest_reasons(vitc, {"따갑고 건조함": "조금"}) == []
    assert overlap.rest_reasons(vitc, {"따갑고 건조함": "보통"})
    # 따갑고 건조할 때 보습·장벽 크림은 쉬지 않는다. 붉고 화끈거림(심함)이면 리치 크림은 쉰다
    assert overlap.rest_reasons(rich, {"따갑고 건조함": "심함"}) == []
    assert overlap.rest_reasons(rich, {"붉고 화끈거림": "심함"})
    assert overlap.rest_reasons(serum, {}) == []


def test_rest_reasons_trouble():
    """트러블: 조금=아주 건조할 때 크림, 보통=+건조할 때 크림, 심함=+예민할 때 피하기. 트러블·진정용은 쉬지 않음."""
    from app.core import overlap
    rich = {"skin_use": "very_dry", "category": "크림", "main_effect": "주름"}
    moist = {"skin_use": "dry", "category": "크림", "main_effect": "보습·장벽"}
    dry_serum = {"skin_use": "dry", "category": "세럼", "main_effect": "수분"}
    sensitive = {"avoid": ["예민할 때"], "irritants": ["라벤더오일"], "skin_use": "all", "main_effect": "미백·톤"}
    calm = {"skin_use": "very_dry", "category": "크림", "main_effect": "진정"}
    for_trouble = {"skin_use": "dry", "category": "크림", "main_effect": "수분", "situations": ["트러블 날 때"]}

    def rested(facts, level):
        return bool(overlap.rest_reasons(facts, {"트러블": level}))
    assert rested(rich, "조금") and not rested(moist, "조금")
    assert rested(moist, "보통") and not rested(dry_serum, "보통") and not rested(sensitive, "보통")
    assert rested(sensitive, "심함")
    assert not rested(calm, "심함") and not rested(for_trouble, "심함")


def test_지금_필요한_제품():
    """빈칸 찾기(2026-12-19 사용자 결정 B): 기본 두 가지 + 오늘 피부 상태. ✕·흐린 병은 지금 못 쓰니 빼고 센다."""
    from app.core.overlap import needs
    serum = {"name": "수분 세럼", "brand": "가", "main_effect": "수분", "category": "세럼"}
    cream = {"name": "수분 크림", "brand": "", "main_effect": "수분", "category": "크림"}
    cica = {"name": "시카 크림", "brand": "나", "main_effect": "진정", "category": "크림", "dormant": True}
    got = {n["label"]: n["have"] for n in needs([serum, cream, cica], {})}
    assert got == {"수분": ["가 수분 세럼", "수분 크림"], "보습·장벽": ["수분 크림"]}  # 크림이면 보습·장벽도 채움
    # 트러블인데 진정 크림은 흐린 병이라 못 씀 → 빈칸
    [t] = [n for n in needs([serum, cream, cica], {"트러블": "보통"}) if n["kind"] == "condition"]
    assert t["label"] == "트러블·진정" and t["have"] == []
    # ✕(오늘 쉬어 가요) 제품도 빼고 센다
    assert needs([{**serum, "rest": ["…"]}], {})[0]["have"] == []


def test_parts_규칙은_성분과_효능을_따로_본다(monkeypatch):
    """2026-12-20 2차 규칙: 성분이 많이 겹쳐야 No, 효능이 아주 비슷하거나 이름의 핵심 성분이 같으면 Know."""
    monkeypatch.setattr(config, "PARTS_NO_INGREDIENT", 0.3)
    monkeypatch.setattr(config, "PARTS_KNOW_EFFECT", 0.8)
    assert overlap.verdict_by_parts(0.4, 0.5, True, False, False) == "No"
    assert overlap.verdict_by_parts(0.4, 0.5, False, False, False) == "Now"   # 종류가 다르면 No가 아니다
    assert overlap.verdict_by_parts(0.1, 0.9, True, False, False) == "Know"
    assert overlap.verdict_by_parts(0.1, 0.2, True, False, True) == "Know"    # 이름의 핵심 성분이 같음
    assert overlap.verdict_by_parts(0.1, 0.2, True, False, False) == "Now"


def test_이름의_핵심_성분():
    table = {"PDRN": ["pdrn", "피디알엔"], "히알루론산": ["히알루론"]}
    assert overlap.name_heroes("VT 피디알엔 에센스", table) == {"PDRN"}
    assert overlap.name_heroes("PDRN 히알루론산 세럼", table) == {"PDRN", "히알루론산"}


def test_informed_규칙은_이름의_핵심_성분이_같으면_No(monkeypatch):
    """2026-12-20 3차 규칙: 성분까지 보고 답한 사용자는 같은 종류·같은 핵심 성분이면 '안 살래요'."""
    monkeypatch.setattr(config, "PARTS_NO_INGREDIENT", 0.3)
    monkeypatch.setattr(config, "PARTS_KNOW_EFFECT", 0.8)
    assert overlap.verdict_by_informed(0.1, 0.5, True, False, True) == "No"
    assert overlap.verdict_by_informed(0.1, 0.5, False, False, True) == "Now"   # 종류가 다르면 No가 아니다
    assert overlap.verdict_by_informed(0.4, 0.5, True, True, False) == "Now"    # 계절이 멀면 No가 아니다
    assert overlap.verdict_by_informed(0.1, 0.9, True, False, False) == "Know"


def test_조합은_가진_기능을_또_사라고_하지_않는다():
    """합격 기준 4: 선반에 있는 주력 효능은 '살 것'에 나오지 않고, 레티놀은 저녁·비타민C는 아침, 순서는 묽은 것부터."""
    p = lambda name, cat, eff, **kw: {"name": name, "category": cat, "main_effect": eff, "time_of_day": "both",
                                      "retinoid": False, "acid": False, "vitc": False, "usable": True, "rest_reason": None, **kw}
    shelf = [p("크림A", "크림", "주름", retinoid=True), p("세럼B", "세럼", "주름"),
             p("앰플C", "앰플", "미백·톤", vitc=True), p("크림D", "크림", "보습·장벽", usable=False, rest_reason="쉬어요")]
    r = overlap.build_routine("주름·탄력", shelf)
    assert [s["name"] for s in r["pm"]] == ["세럼B", "크림A"]
    assert "크림A" not in [s["name"] for s in r["am"]]
    assert r["to_buy"] == ["재생"]
    r = overlap.build_routine("잡티·톤", shelf)
    assert [s["name"] for s in r["am"]] == ["앰플C"] and r["pm"] == [] and r["to_buy"] == []
    r = overlap.build_routine("건조함", shelf)
    assert r["to_buy"] == ["수분"] and [x["name"] for x in r["resting"]] == ["크림D"]   # 보습·장벽은 있지만 쉬는 중
    assert r["missing_core"] == "수분" and r["am"] == [] and r["pm"] == []   # 고민의 첫 효능 제품이 없으면 조합을 짜지 않는다


def test_바르는_단계가_다르면_같은_기능성일_때만_Know():
    """2026-12-21: 세럼 ↔ 크림은 역할이 달라 같이 써도 된다. 둘 다 같은 기능성 주력(미백 등)이면 두 번 사는 것."""
    assert overlap.verdict_by_informed(0.5, 0.9, False, False, True, "보습·장벽", "수분") == "Now"
    assert overlap.verdict_by_informed(0.5, 0.9, False, False, True, "보습·장벽", "보습·장벽") == "Now"
    assert overlap.verdict_by_informed(0.1, 0.5, False, False, False, "미백·톤", "미백·톤") == "Know"


def test_guide_rule():
    """정답 기준(docs/정답-기준.md): 하는 일이 다르면 Now, 같으면 대표 성분으로 No/Know."""
    g = overlap.verdict_by_guide
    # (같은 단계, 계절 멂, 주력 a, 주력 b, 대표 성분 같음, 둘 다 크림)
    assert g(True, False, "수분", "보습·장벽", True, False) == "No"      # 세럼끼리 수분·보습·장벽은 같은 일
    assert g(True, False, "수분", "보습·장벽", False, False) == "Know"
    assert g(True, False, "수분", "보습·장벽", True, True) == "Know"     # 크림끼리는 하는 일이 조금 다름
    assert g(True, True, "수분", "수분", True, False) == "Know"          # 계절이 멂
    assert g(True, False, "미백·톤", "미백·톤", True, False) == "No"
    assert g(True, False, "미백·톤", "미백·톤", False, False) == "Know"
    assert g(True, False, "미백·톤", "수분", True, False) == "Now"
    assert g(False, False, "미백·톤", "미백·톤", True, False) == "Know"  # 바르는 단계가 다름
    assert g(False, False, "수분", "수분", True, False) == "Now"
    assert g(False, False, "수분", "보습·장벽", False, True, hero_shared=True) == "Know"  # PDRN 크림 ↔ PDRN 앰플


def test_enough_owned():
    """같은 일을 하는 제품이 이미 충분하면(묽은 것 3개, 크림 2개) No로 본다. 수분과 보습·장벽은 같은 일로 센다."""
    shelf = [{"name": "a", "category": "세럼", "main_effect": "수분"},
             {"name": "b", "category": "앰플", "main_effect": "수분"},
             {"name": "c", "category": "에센스", "main_effect": "보습·장벽"},
             {"name": "d", "category": "크림", "main_effect": "보습·장벽"},
             {"name": "e", "category": "크림", "main_effect": "수분"}]
    assert overlap.enough_owned("수분", "세럼", shelf)
    assert not overlap.enough_owned("미백·톤", "세럼", shelf)
    assert overlap.enough_owned("보습·장벽", "크림", shelf)
    assert not overlap.enough_owned("수분", "세럼", shelf[:2])


def test_hero_in_formula():
    """이름에 내세운 핵심 성분이 전성분 몇 번째에 있고 1% 이하로 추정되는지."""
    items = [{"position": 1, "raw_name": "정제수", "below_1pct": False},
             {"position": 2, "raw_name": "소듐하이알루로네이트", "below_1pct": False},
             {"position": 9, "raw_name": "하이드롤라이즈드콜라겐", "below_1pct": True}]
    got = {h["hero"]: h for h in overlap.hero_in_formula(["콜라겐", "히알루론산", "PDRN"], items)}
    assert got["콜라겐"]["position"] == 9 and got["콜라겐"]["below_1pct"]
    assert got["히알루론산"]["position"] == 2 and not got["히알루론산"]["below_1pct"]
    assert got["PDRN"]["position"] is None
