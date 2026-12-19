"""2차 시험용 새 10쌍 고르기(2026-12-20). 한 번 돌려 data/golden_pairs.json 끝에 split "test2"로 붙인다.

이유: 1차 시험(검증용 10쌍)이 4/10으로 미달. 그 10쌍은 이미 보았으니 규칙을 고친 뒤 다시 쓰면 반칙이다.
그래서 30쌍 전부로 규칙(config.VERDICT_RULE = "parts")을 고정하고, 처음 보는 10쌍으로 한 번 더 시험한다.
- 규칙을 먼저 커밋한 뒤 이 쌍을 만든다. 정답은 사용자가 /golden.html에서 고른다(앱 판정은 보여 주지 않음).
- 고르는 법은 처음 30쌍과 같다(scripts/make_golden_pairs.py의 group_of): 인식률 70% 이상, 네 카테고리,
  앞의 30쌍과 겹치지 않음. 묶음: 같은 단계·같은 기능 3, 같은 단계·다른 기능 3, 크림↔크림 3, 세럼↔크림 1.
  '같은 기능'에는 이름에 같은 핵심 성분이 있는 쌍도 넣는다(처음에 같은 기능 쌍을 다시 고른 기준과 같게).
- 한 제품은 이 10쌍 안에서 한 번만 나온다. 앱의 판정은 보지 않고 무작위(시드 고정)로 고른다.
"""
import random
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import analyze_catalog, load_golden, save_golden  # noqa: E402

SEED = 202612202
PLAN = [("같은 단계·같은 기능", 3), ("같은 단계·다른 기능", 3), ("크림↔크림", 3), ("세럼↔크림", 1)]


def group_of(a: dict, b: dict) -> str | None:
    liquid = lambda p: p["category"] != "크림"
    same = a["main_effect"] == b["main_effect"] or bool(a["heroes"] & b["heroes"])
    if liquid(a) and liquid(b):
        return "같은 단계·같은 기능" if same else "같은 단계·다른 기능"
    if not liquid(a) and not liquid(b):
        return "크림↔크림"
    return "세럼↔크림" if same else None


def main() -> None:
    pairs = load_golden()
    if any(p["split"] == "test2" for p in pairs):
        sys.exit("2차 시험 쌍이 이미 있어요.")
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
    pairs += [{"id": start + i, **p, "split": "test2", "label": None} for i, p in enumerate(new)]
    save_golden(pairs)
    print(f"{len(new)}쌍을 붙였어요. /golden.html에서 정답을 골라 주세요.")


if __name__ == "__main__":
    main()
