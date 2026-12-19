"""정답 30쌍 고르기(제안서 합격 기준 1). 한 번 돌려 data/golden_pairs.json을 만든다. 정답(label)은 비워 둔다.

실행: .venv/bin/python scripts/make_golden_pairs.py   (이미 파일이 있으면 덮어쓰지 않는다. 다시 만들려면 --force)

제안서 구성: 같은 단계(세럼·앰플·에센스)끼리 같은 기능 10, 다른 기능 8, 크림↔크림 7, 애매한 쌍 4, 세럼↔크림 2 = 31 → 30쌍
(애매한 쌍을 3~5개라 해서 4개, 같은 기능을 9개로 맞춤).
- 제품은 data/products.txt에서, 인식률 70% 이상인 것만(보류되는 제품은 판정할 수 없음).
- '기능'은 앱이 계산한 주력 효능(병 색). 애매한 쌍 = 같은 단계·같은 주력 효능인데 두 판정 규칙의 답이 다른 쌍.
- 한 제품은 최대 2번까지만 나온다(특정 제품에 쏠리지 않게).
- 무작위 시드를 고정해 누가 돌려도 같은 30쌍이 나온다. 20쌍 tune(조정용) / 10쌍 test(검증용)도 시드로 나눈다.
"""
import random
import sys
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config, overlap  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import GOLDEN_JSON, analyze_catalog, save_golden  # noqa: E402

SEED = 20261220
PLAN = [("같은 단계·같은 기능", 9), ("같은 단계·다른 기능", 8), ("크림↔크림", 7), ("애매한 쌍", 4), ("세럼↔크림", 2)]


def group_of(a: dict, b: dict) -> str | None:
    """쌍이 어느 묶음에 들어가는지. 애매한 쌍은 따로 본다."""
    liquid = lambda p: p["category"] != "크림"
    if liquid(a) and liquid(b):
        return "같은 단계·같은 기능" if a["main_effect"] == b["main_effect"] else "같은 단계·다른 기능"
    if not liquid(a) and not liquid(b):
        return "크림↔크림"
    return "세럼↔크림" if a["main_effect"] == b["main_effect"] else None


def main(force: bool) -> None:
    if GOLDEN_JSON.exists() and not force:
        sys.exit(f"{GOLDEN_JSON}이 이미 있어요(정답이 지워질 수 있어 덮어쓰지 않아요). 다시 만들려면 --force")
    init_db()
    with connect() as conn:
        info = analyze_catalog(conn)
    # 토너는 정답 쌍을 만든 뒤(2026-12-20)에 카테고리로 들어와서 뺀다(같은 30쌍이 나오도록)
    keys = sorted(k for k, p in info.items() if p["recognition"] >= config.RECOGNITION_MIN and p["main_effect"]
                  and p["category"] in ("세럼", "앰플", "에센스", "크림"))
    rng = random.Random(SEED)
    pools: dict[str, list] = {name: [] for name, _ in PLAN}
    for a, b in combinations(keys, 2):
        pa, pb = info[a], info[b]
        g = group_of(pa, pb)
        if g == "같은 단계·같은 기능":
            v = overlap.compare(pa, pb)["verdicts"]
            if v["similarity"] != v["effect"]:
                pools["애매한 쌍"].append((a, b))
        if g:
            pools[g].append((a, b))
    used: dict[str, int] = {}
    pairs = []
    for name, count in PLAN:
        pool = pools[name][:]
        rng.shuffle(pool)
        picked = 0
        for a, b in pool:
            if picked == count:
                break
            if used.get(a, 0) >= 2 or used.get(b, 0) >= 2 or any({a, b} == {p["a"], p["b"]} for p in pairs):
                continue
            used[a] = used.get(a, 0) + 1
            used[b] = used.get(b, 0) + 1
            pairs.append({"group": name, "a": a, "b": b})
            picked += 1
        print(f"{name}: {picked}/{count}")
    rng.shuffle(pairs)  # 묶음 순서가 드러나지 않게 섞는다
    splits = ["test"] * 10 + ["tune"] * (len(pairs) - 10)
    rng.shuffle(splits)
    save_golden([{"id": i + 1, **p, "split": s, "label": None} for i, (p, s) in enumerate(zip(pairs, splits))])
    print(f"{len(pairs)}쌍 저장: {GOLDEN_JSON}")


if __name__ == "__main__":
    main("--force" in sys.argv)
