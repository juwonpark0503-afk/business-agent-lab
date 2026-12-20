"""3차 시험용 새 10쌍(2026-12-20). data/golden_pairs.json 끝에 split "test3"으로 붙인다.

규칙(config.VERDICT_RULE = "informed")을 먼저 커밋해 고정한 뒤 만든다. 앱 판정은 보지 않고 무작위(시드 고정)로 고른다.
2차는 겹쳐 보이는 쌍만 있어 답이 거의 '안 살래요'였다. 3차는 시험이 한쪽으로 쉬워지지 않게 섞는다:
  겹쳐 보이는 쌍(같은 단계이고 이름의 핵심 성분이 같거나 같은 라인) 4, 같은 단계·다른 주력 효능 3, 크림↔크림 무작위 3.
앞의 40쌍과 겹치지 않고, 한 제품은 이 10쌍에서 한 번만. 사용자는 성분까지 보고 답한다.
"""
import random
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import analyze_catalog, load_golden, save_golden  # noqa: E402

SEED = 202612203
PLAN = [("겹쳐 보이는 쌍", 4), ("같은 단계·다른 기능", 3), ("크림↔크림", 3)]


def group_of(a: dict, b: dict) -> str | None:
    liquid = lambda p: p["category"] != "크림"
    if liquid(a) != liquid(b):
        return None
    if (a["heroes"] & b["heroes"]) or a["brand"] == b["brand"]:
        return "겹쳐 보이는 쌍"
    if not liquid(a):
        return "크림↔크림"
    return "같은 단계·다른 기능" if a["main_effect"] != b["main_effect"] else None


def main() -> None:
    pairs = load_golden()
    if any(p["split"] == "test3" for p in pairs):
        sys.exit("3차 시험 쌍이 이미 있어요.")
    init_db()
    with connect() as conn:
        info = analyze_catalog(conn)
    keys = sorted(k for k, p in info.items() if p["recognition"] >= config.RECOGNITION_MIN and p["main_effect"]
                  and p["category"] in ("세럼", "앰플", "에센스", "크림"))
    seen = {frozenset((p["a"], p["b"])) for p in pairs}
    pools = {name: [] for name, _ in PLAN}
    for a, b in combinations(keys, 2):
        g = group_of(info[a], info[b])
        if g and frozenset((a, b)) not in seen:
            pools[g].append((a, b))
    rng = random.Random(SEED)
    used, new = set(), []
    for name, count in PLAN:
        pool = pools[name][:]
        rng.shuffle(pool)
        for a, b in pool:
            if sum(p["group"] == name for p in new) == count:
                break
            if a in used or b in used:
                continue
            used |= {a, b}
            new.append({"group": name, "a": a, "b": b})
        print(f"{name}: {sum(p['group'] == name for p in new)}/{count}")
    rng.shuffle(new)
    start = max(p["id"] for p in pairs) + 1
    pairs += [{"id": start + i, **p, "group": "3차·" + p["group"], "split": "test3", "label": None} for i, p in enumerate(new)]
    save_golden(pairs)
    print(f"{len(new)}쌍을 붙였어요.")


if __name__ == "__main__":
    main()
