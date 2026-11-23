"""성분 사전 찾기. DB를 직접 열지 않고, 미리 만든 찾기 표(dict)를 받아 쓴다.

찾기 표: 정규화한 이름 -> 성분 id. 한글명, 영문명, 흔한 표기 차이(aka)를 모두 넣는다.
"""
from app.core.parser import labeled_percent, mark_below_1pct, name_candidates, normalize, split_ingredients


def build_lookup(entries: list[tuple[int, list[str]]]) -> dict[str, int]:
    """[(성분 id, [이름들...]), ...] 로 찾기 표를 만든다.

    서로 다른 성분이 같은 키를 가지면 사전 오류이므로 바로 알린다.
    """
    lookup: dict[str, int] = {}
    for ing_id, names in entries:
        for name in names:
            key = normalize(name)
            if not key:
                continue
            if key in lookup and lookup[key] != ing_id:
                raise ValueError(f"사전에 같은 이름이 두 성분에 들어 있어요: {name}")
            lookup[key] = ing_id
    return lookup


def find(lookup: dict[str, int], raw_name: str) -> int | None:
    """성분 이름 하나를 사전에서 찾는다. 없으면 None(= 미분류)."""
    for cand in name_candidates(raw_name):
        ing_id = lookup.get(normalize(cand))
        if ing_id is not None:
            return ing_id
    return None


def analyze(text: str, lookup: dict[str, int], preservative_ids: set[int]) -> list[dict]:
    """전성분 텍스트를 성분 목록으로 바꾼다. product_ingredient에 그대로 저장할 수 있는 모양이다.

    반환: [{"position": 1, "raw_name": "정제수", "ingredient_id": 3 또는 None, "below_1pct": False}, ...]
    """
    names = split_ingredients(text)
    ids = [find(lookup, n) for n in names]
    below = mark_below_1pct([i in preservative_ids for i in ids], [labeled_percent(n) for n in names])
    return [
        {"position": pos, "raw_name": name, "ingredient_id": ing_id, "below_1pct": b}
        for pos, (name, ing_id, b) in enumerate(zip(names, ids, below), start=1)
    ]
