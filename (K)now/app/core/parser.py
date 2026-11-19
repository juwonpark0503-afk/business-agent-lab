"""전성분 텍스트 파서. DB·웹을 모르는 순수 함수만 둔다.

쇼핑몰에서 복사한 전성분 텍스트를 성분 이름 목록으로 나누고,
사전과 비교할 수 있게 표기를 정리(정규화)한다.
"""
import re

# 쇼핑몰 텍스트 앞에 자주 붙는 머리말. "전성분 : 정제수, ..." 같은 형태.
_HEADER = re.compile(r"^\s*\[?\s*(전\s*성분|성분|ingredients?)\s*\]?\s*[:：]?\s*", re.IGNORECASE)


def split_ingredients(text: str) -> list[str]:
    """전성분 텍스트를 성분 이름 목록으로 나눈다(순서 유지).

    - 쉼표와 줄바꿈을 구분자로 쓴다.
    - 괄호 안의 쉼표는 나누지 않는다. 예: "병풀추출물(10,000ppm)"
    - 숫자 사이의 쉼표도 나누지 않는다. 예: "1,2-헥산다이올"
    """
    text = _HEADER.sub("", text.strip())
    parts, buf, depth = [], [], 0
    for i, ch in enumerate(text):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        is_digit_comma = (ch == "," and 0 < i < len(text) - 1
                          and text[i - 1].isdigit() and text[i + 1].isdigit())
        if ch in ",\n" and depth == 0 and not is_digit_comma:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    # 앞뒤 공백, 끝의 마침표, 각주 표시(*)를 지우고 빈 칸은 버린다.
    cleaned = [p.strip().strip("*").rstrip(".").strip() for p in parts]
    return [p for p in cleaned if p]


def normalize(name: str) -> str:
    """사전 비교용 키. 대소문자, 공백, 하이픈·가운뎃점 같은 표기 차이를 없앤다.

    예: "D-판테놀" -> "d판테놀", "Sodium Hyaluronate" -> "sodiumhyaluronate"
    """
    key = name.lower()
    key = re.sub(r"[\s\-‐–·・_'’]", "", key)
    return key


def name_candidates(raw: str) -> list[str]:
    """사전에서 찾아볼 후보 이름들. 앞의 것부터 먼저 찾는다.

    "정제수(Water)"라면 ["정제수(Water)" 전체, 괄호 밖 "정제수", 괄호 안 "Water"] 순서다.
    괄호 안에는 영문명이나 함량(10,000ppm)이 들어 있는 경우가 많다.
    """
    candidates = [raw]
    outside = re.sub(r"[(\[{][^)\]}]*[)\]}]", "", raw).strip()
    if outside and outside != raw:
        candidates.append(outside)
    candidates += [inner.strip() for inner in re.findall(r"[(\[{]([^)\]}]*)[)\]}]", raw) if inner.strip()]
    return candidates


def mark_below_1pct(is_preservative: list[bool]) -> list[bool]:
    """성분마다 '1% 이하로 추정'인지 표시한다.

    전성분은 함량 순서로 적고, 보존제는 보통 1% 안팎으로 넣는다.
    그래서 처음 나오는 보존제를 1% 기준선으로 보고, 그 뒤 성분을 1% 이하로 추정한다.
    (보존제 자신은 기준선 위로 둔다.) 보존제가 없으면 모두 False.
    """
    marks, seen = [], False
    for pres in is_preservative:
        marks.append(seen)
        if pres:
            seen = True
    return marks
