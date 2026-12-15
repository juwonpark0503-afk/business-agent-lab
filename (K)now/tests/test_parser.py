from app.core.dictionary import analyze, build_lookup, find
from app.core.parser import labeled_percent, mark_below_1pct, name_candidates, normalize, split_ingredients


def test_쉼표와_줄바꿈으로_나눈다():
    assert split_ingredients("정제수, 글리세린\n부틸렌글라이콜,") == ["정제수", "글리세린", "부틸렌글라이콜"]


def test_세미콜론으로도_나눈다():
    assert split_ingredients("정제수;나이아신아마이드; 1,2-헥산다이올") == ["정제수", "나이아신아마이드", "1,2-헥산다이올"]


def test_split_spaces_only():
    # 구분자 없이 띄어쓰기로만 나열된 글
    assert split_ingredients("정제수 글리세린 1,2-헥산다이올 달팽이점액여과물(0.2005%) 마데카소사이드(1,080 ppm) 1,2- 헥산다이올") == [
        "정제수", "글리세린", "1,2-헥산다이올", "달팽이점액여과물(0.2005%)", "마데카소사이드(1,080 ppm)", "1,2-헥산다이올"]
    # 쉼표가 있는 글은 성분 이름 속 띄어쓰기를 나누지 않는다
    assert split_ingredients("정제수, 하이드롤라이즈드하이알루로닉 애씨드") == ["정제수", "하이드롤라이즈드하이알루로닉 애씨드"]


def test_머리말과_끝_마침표를_지운다():
    assert split_ingredients("전성분 : 정제수, 글리세린.") == ["정제수", "글리세린"]
    assert split_ingredients("[전성분] 정제수") == ["정제수"]


def test_숫자_사이_쉼표와_괄호_안_쉼표는_나누지_않는다():
    got = split_ingredients("1,2-헥산다이올, 병풀추출물(10,000ppm), 정제수")
    assert got == ["1,2-헥산다이올", "병풀추출물(10,000ppm)", "정제수"]


def test_빈_텍스트는_빈_목록():
    assert split_ingredients("  ,  , ") == []


def test_표기_차이를_같은_키로():
    assert normalize("D-판테놀") == normalize("d판테놀")
    assert normalize("Sodium Hyaluronate") == normalize("sodiumhyaluronate")


def test_괄호_밖과_안을_후보로():
    assert name_candidates("정제수(Water)") == ["정제수(Water)", "정제수", "Water"]


def test_1퍼센트_기준선은_첫_보존제_뒤부터():
    assert mark_below_1pct([False, True, False, True, False]) == [False, False, True, True, True]
    assert mark_below_1pct([False, False]) == [False, False]


def test_성분표의_함량_읽기():
    assert labeled_percent("소듐하이알루로네이트(1,000ppm)") == 0.1
    assert labeled_percent("나이아신아마이드(5%)") == 5.0
    assert abs(labeled_percent("소듐하이알루로네이트크로스폴리머(2.08ppb)") - 2.08e-7) < 1e-12
    assert labeled_percent("병풀추출물(10,000ppm)") == 1.0
    assert labeled_percent("정제수(Water)") is None


def test_1퍼센트_기준선은_적힌_함량과_보존제_중_앞쪽():
    no = [False] * 5
    # 3번째에 0.1%가 적혀 있으면 3번째부터 1% 이하(보존제가 없어도)
    assert mark_below_1pct(no, [None, None, 0.1, None, None]) == [False, False, True, True, True]
    # 보존제(2번째)가 더 앞이면 그 뒤부터
    assert mark_below_1pct([False, True, False, False, False], [None, None, None, 0.1, None]) == [False, False, True, True, True]
    # 5% 성분은 1% 위에 있어야 하므로 선을 그 뒤로 민다
    assert mark_below_1pct([True, False, False, False, False], [None, None, 5.0, None, None]) == [False, False, False, True, True]


def test_사전에서_찾기와_분석():
    lookup = build_lookup([(1, ["정제수", "Water"]), (2, ["판테놀", "D-판테놀"]), (9, ["페녹시에탄올"])])
    assert find(lookup, "D 판테놀") == 2
    assert find(lookup, "워터(Water)") == 1   # 괄호 안 영문명으로 찾는다
    assert find(lookup, "없는성분") is None
    items = analyze("정제수, 페녹시에탄올, 판테놀, 없는성분", lookup, preservative_ids={9})
    assert [i["ingredient_id"] for i in items] == [1, 9, 2, None]
    assert [i["below_1pct"] for i in items] == [False, False, True, True]
    assert [i["position"] for i in items] == [1, 2, 3, 4]


def test_같은_이름이_두_성분에_있으면_오류():
    import pytest
    with pytest.raises(ValueError):
        build_lookup([(1, ["판테놀"]), (2, ["판테놀"])])
