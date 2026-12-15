"""전성분 텍스트 파서. DB·웹을 모르는 순수 함수만 둔다.

쇼핑몰에서 복사한 전성분 텍스트를 성분 이름 목록으로 나누고,
사전과 비교할 수 있게 표기를 정리(정규화)한다.
"""
import re

# 쇼핑몰 텍스트 앞에 자주 붙는 머리말. "전성분 : 정제수, ..." 같은 형태.
_HEADER = re.compile(r"^\s*\[?\s*(전\s*성분|성분|ingredients?)\s*\]?\s*[:：]?\s*", re.IGNORECASE)


def split_ingredients(text: str) -> list[str]:
    """전성분 텍스트를 성분 이름 목록으로 나눈다(순서 유지).

    - 쉼표, 세미콜론(;), 줄바꿈을 구분자로 쓴다. (세미콜론으로 적은 쇼핑몰도 있다. 예: 구달 청귤 잡티케어 세럼)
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
        if ch in ",;；\n" and depth == 0 and not is_digit_comma:
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    # 쉼표 등이 하나도 없이 띄어쓰기로만 나열된 전성분(예: 닥터지 블랙 스네일 크림을 복사한 글)은
    # 띄어쓰기로 나눈다. 성분 이름은 원래 띄어 쓰지 않으므로, 구분자가 있는 글에는 쓰지 않는다.
    if len(parts) == 1:
        parts = _split_spaces(parts[0])
    # 앞뒤 공백, 끝의 마침표, 각주 표시(*)를 지우고 빈 칸은 버린다.
    cleaned = [p.strip().strip("*").rstrip(".").strip() for p in parts]
    return [p for p in cleaned if p]


def _split_spaces(text: str) -> list[str]:
    """띄어쓰기로 나눈다. 괄호 안("(1,080 ppm)")은 나누지 않고, "1,2- 헥산다이올"처럼 하이픈으로 끝난 조각은 다음과 붙인다."""
    parts, buf, depth = [], [], 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if ch.isspace() and depth == 0:
            if buf and buf[-1] != "-":
                parts.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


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


# 성분 이름 옆 괄호의 함량. 예: "(1,000ppm)", "(0.1ppm)", "(2.08ppb)", "(5%)"
_AMOUNT = re.compile(r"[(\[]\s*([\d.,]+)\s*(ppm|ppb|%)\s*[)\]]", re.IGNORECASE)
_TO_PERCENT = {"%": 1.0, "ppm": 1e-4, "ppb": 1e-7}  # 1% = 10,000ppm = 10,000,000ppb


def labeled_percent(raw_name: str) -> float | None:
    """성분표에 함량이 적혀 있으면 %로 바꿔 돌려준다. 없으면 None.

    예: "소듐하이알루로네이트(1,000ppm)" -> 0.1, "나이아신아마이드(5%)" -> 5.0
    (여기서 쉼표는 천 단위 구분이다. 1,000ppm = 1000ppm)
    """
    m = _AMOUNT.search(raw_name)
    if not m:
        return None
    try:
        number = float(m.group(1).replace(",", ""))
    except ValueError:
        return None
    return number * _TO_PERCENT[m.group(2).lower()]


def mark_below_1pct(is_preservative: list[bool], percents: list[float | None] | None = None) -> list[bool]:
    """성분마다 '1% 이하로 추정'인지 표시한다. (2026-11-23 사용자가 고른 3번 방식)

    전성분은 함량 순서로 적는다. 1% 기준선은 아래 둘 중 더 앞쪽에 긋는다.
    1) 성분표에 1% 미만 함량이 적힌 성분(예: "(1,000ppm)" = 0.1%): 그 성분부터 1% 이하가 확실하다.
    2) 처음 나오는 보존제(페녹시에탄올 등. 보통 1% 안팎으로 넣는다): 그 바로 뒤부터 1% 이하로 추정.
       (헥산다이올 같은 보존 '보조' 성분은 1%보다 많이 넣는 경우가 흔해 여기서 쓰지 않는다.)
    단, 1% 이상 함량이 적힌 성분(예: "(5%)")은 기준선 위에 있어야 하므로 선을 그 뒤로 민다.
    둘 다 없으면 모두 False(선을 긋지 않음).
    """
    n = len(is_preservative)
    percents = percents or [None] * n
    line = n  # 이 위치(0부터)부터 1% 이하
    for i, pct in enumerate(percents):
        if pct is not None and pct < 1:
            line = i
            break
    for i, pres in enumerate(is_preservative):
        if pres:
            line = min(line, i + 1)
            break
    for i, pct in enumerate(percents):
        if pct is not None and pct >= 1 and i >= line:
            line = i + 1
    return [i >= line for i in range(n)]
