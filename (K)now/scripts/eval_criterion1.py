"""합격 기준 1: 판정 정확도. "직접 적은 정답 30쌍 중 20쌍으로 기준값을 맞추고, 남은 10쌍에서 80% 이상 일치."

실행: .venv/bin/python scripts/eval_criterion1.py            (1차: 결과는 data/eval_criterion1_round1.txt)
      .venv/bin/python scripts/eval_criterion1.py --round4   (4차: 정답 기준 docs/정답-기준.md, 쌍은 scripts/make_round4_pairs.py)
      .venv/bin/python scripts/eval_criterion1.py --round2   (2차, --round3은 3차: 새 10쌍, 2026-12-20. 쌍은 scripts/replace_round2_pairs.py)

순서(검증용 10쌍은 마지막에 한 번만 본다):
1) 조정용 20쌍(tune)으로 제안서 규칙(유사도)의 기준값 두 개(No, Know)를 찾는다. 가장 많이 맞히는 값,
   같으면 제안서 출발값(60%, 30%)에 가까운 값.
2) 같은 20쌍으로 병 색 규칙(effect)도 채점하고, 이름 핵심 성분 규칙(hero)의 기준값도 같은 방법으로 찾는다.
3) 20쌍에서 가장 잘 맞힌 규칙을 고른다(같으면 제안서 규칙 → hero → effect 순).
4) 고른 규칙을 검증용 10쌍(test)에 적용해 일치율을 낸다. 80% 이상이면 통과.
숫자는 모두 app/core/overlap.py의 결정적인 함수로 계산한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config, overlap  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import analyze_catalog, load_golden  # noqa: E402

PASS = 0.8


def facts(info, pair):
    """쌍 하나의 판정 재료: 유사도, 같은 역할인지, 계절이 먼지, 병 색 규칙의 판정."""
    a, b = info[pair["a"]], info[pair["b"]]
    c = overlap.compare(a, b)
    return {"sim": c["similarity"], "purpose": overlap.same_purpose(a["category"], b["category"]),
            "apart": overlap.seasons_apart(a["skin_use"], b["skin_use"]), "effect": c["verdicts"]["effect"],
            "hero": bool(a["heroes"] & b["heroes"])}


def by_similarity(f, no, know):
    """제안서 규칙(overlap.verdict_by_similarity와 같은 식, 기준값만 바꿔 본다)."""
    if f["sim"] >= no and f["purpose"] and not f["apart"]:
        return "No"
    return "Know" if f["sim"] >= know else "Now"


def by_hero(f, no, know):
    """이름 핵심 성분 규칙(overlap.verdict_by_hero와 같은 식)."""
    if f["sim"] >= no and f["purpose"] and not f["apart"]:
        return "No"
    return "Know" if f["hero"] or f["sim"] >= know else "Now"


def search(rule, tune):
    """기준값(No, Know)을 0.01 간격으로 모두 시험. 같은 점수면 제안서 출발값(60%, 30%)에 가까운 쪽."""
    best = None
    for no in range(30, 96):
        for know in range(5, no + 1):
            hit = sum(rule(f, no / 100, know / 100) == p["label"] for p, f in tune)
            gap = abs(no - 60) + abs(know - 30)
            if best is None or (hit, -gap) > (best[0], -best[3]):
                best = (hit, no / 100, know / 100, gap)
    return best[:3]


def main():
    init_db()
    with connect() as conn:
        info = analyze_catalog(conn)
    pairs = [p for p in load_golden() if p.get("label")]
    tune = [(p, facts(info, p)) for p in pairs if p["split"] == "tune"]
    test = [(p, facts(info, p)) for p in pairs if p["split"] == "test"]
    print(f"정답 {len(pairs)}쌍: 조정용 {len(tune)}, 검증용 {len(test)}")

    # 1) 기준값 찾기
    hit_sim, no, know = search(by_similarity, tune)
    hit_hero, h_no, h_know = search(by_hero, tune)
    hit_start = sum(by_similarity(f, config.NO_THRESHOLD, config.KNOW_THRESHOLD) == p["label"] for p, f in tune)
    hit_eff = sum(f["effect"] == p["label"] for p, f in tune)
    print(f"[조정용 20쌍] 제안서 규칙 출발값(No {config.NO_THRESHOLD:.0%}, Know {config.KNOW_THRESHOLD:.0%}): {hit_start}/{len(tune)}")
    print(f"[조정용 20쌍] 제안서 규칙 조정값(No {no:.0%}, Know {know:.0%}): {hit_sim}/{len(tune)}")
    print(f"[조정용 20쌍] 병 색 규칙: {hit_eff}/{len(tune)}")
    print(f"[조정용 20쌍] 이름 핵심 성분 규칙(No {h_no:.0%}, Know {h_know:.0%}): {hit_hero}/{len(tune)}")

    # 3) 규칙 고르기
    scores = [(hit_sim, 2, "similarity"), (hit_hero, 1, "hero"), (hit_eff, 0, "effect")]
    rule = max(scores)[2]
    predict = {"similarity": lambda f: by_similarity(f, no, know), "hero": lambda f: by_hero(f, h_no, h_know),
               "effect": lambda f: f["effect"]}[rule]
    print(f"→ 고른 규칙: {rule}")

    # 4) 검증용 10쌍: 한 번만
    rows = [(p, predict(f), f) for p, f in test]
    hit = sum(v == p["label"] for p, v, _ in rows)
    print(f"\n[검증용 {len(test)}쌍]")
    for p, v, f in rows:
        mark = "O" if v == p["label"] else "X"
        print(f"  {mark} 정답 {p['label']:4} 앱 {v:4} (유사도 {f['sim']:.0%}) {p['a']} ↔ {p['b']}")
    rate = hit / len(test) if test else 0
    print(f"\n일치 {hit}/{len(test)} = {rate:.0%} → {'통과' if rate >= PASS else '미달'} (기준 {PASS:.0%})")
    return {"rule": rule, "tune": {"similarity": hit_sim, "effect": hit_eff, "hero": hit_hero}, "test": rate}


def round2():
    """2차 시험: 30쌍 전부로 고정한 규칙(config.VERDICT_RULE)을 처음 보는 10쌍(split "test2")에 한 번 적용한다.
    앱이 실제로 쓰는 overlap.compare()의 판정을 그대로 채점한다."""
    init_db()
    with connect() as conn:
        info = analyze_catalog(conn)
    pairs = load_golden()
    if "--round6" in sys.argv:   # 6차(2026-12-21): 대표 성분을 하는 일에 맞는 성분으로(B)
        built, target = ("tune", "test", "test2", "test3", "test4", "test5"), "test6"
    elif "--round5" in sys.argv:   # 5차(2026-12-21): 4차 뒤 규칙 두 가지를 고쳐 고정
        built, target = ("tune", "test", "test2", "test3", "test4"), "test5"
    elif "--round4" in sys.argv:   # 4차(2026-12-21): 정답 기준(docs/정답-기준.md)과 guide 규칙
        built, target = ("tune", "test", "test2", "test3"), "test4"
    elif "--round3" in sys.argv:
        built, target = ("tune", "test", "test2"), "test3"
    else:
        built, target = ("tune", "test"), "test2"
    old = [p for p in pairs if p["split"] in built and p.get("label")]
    hit_old = sum(overlap.compare(info[p["a"]], info[p["b"]])["verdict"] == p["label"] for p in old)
    print(f"규칙: {config.VERDICT_RULE}" + ("" if config.VERDICT_RULE == "guide" else
          f" (기준값 성분 {config.PARTS_NO_INGREDIENT:.0%}, 효능 {config.PARTS_KNOW_EFFECT:.0%})"))
    print(f"[이전 쌍 {len(old)}개] {hit_old}/{len(old)} (참고: 시험 아님" +
          (". 정답 기준을 정하기 전에 고른 답이라 기준이 다름)" if target == "test4" else ". 규칙을 만들 때 본 쌍)"))
    test = [p for p in pairs if p["split"] == target]
    if not test or any(not p.get("label") for p in test):
        sys.exit(f"2차 시험 쌍 {len(test)}개 중 정답이 빈 쌍이 있어요. /golden.html에서 먼저 골라 주세요.")
    print(f"\n[{target} 시험 {len(test)}쌍]")
    hit = 0
    for p in test:
        c = overlap.compare(info[p["a"]], info[p["b"]])
        ok = c["verdict"] == p["label"]
        hit += ok
        print(f"  {'O' if ok else 'X'} 정답 {p['label']:4} 앱 {c['verdict']:4} ({c['why']}) {p['a']} ↔ {p['b']}")
    rate = hit / len(test)
    if target in ("test5", "test6"):
        # 보조 채점(5차를 풀기 전에 정함, 2026-12-21): '사지 마(No)인지 아닌지'만 맞는지. 사용자: Know와 Now는 그때 필요한지에
        # 따라 생각이 바뀐다. 공식 결과는 아래 세 단계 일치다.
        hit_no = sum((overlap.compare(info[p["a"]], info[p["b"]])["verdict"] == "No") == (p["label"] == "No") for p in test)
        print(f"\n보조: '사지 마인지 아닌지' 일치 {hit_no}/{len(test)} = {hit_no / len(test):.0%}")
    print(f"\n일치 {hit}/{len(test)} = {rate:.0%} → {'통과' if rate >= PASS else '미달'} (기준 {PASS:.0%})")


if __name__ == "__main__":
    round2() if any(a in sys.argv for a in ("--round2", "--round3", "--round4", "--round5", "--round6")) else main()
