"""합격 기준 4: 조합 추천. "피부 고민 5개에 조합과 순서를 제시하고, 가진 기능을 또 사라는 경우 0건."

실행: .venv/bin/python scripts/eval_criterion4.py [프로필 id, 기본 1]
앱 결과: app/core/overlap.build_routine(조합 화면·에이전트가 함께 쓰는 순수 함수)에 지금 선반을 넣은 결과.
검사(하나라도 어기면 그 고민은 실패):
  1) 조합이 있다(아침이나 저녁에 제품이 하나 이상), 또는 쓸 제품이 없으면 '살 것'으로 말한다
  2) 순서가 맞다(토너 -> 에센스 -> 세럼·앰플 -> 크림)
  3) 레티노이드·산은 아침에 없고, 비타민C는 저녁에 없다
  4) '살 것'의 효능이 선반에 이미 있는 주력 효능이 아니다(가진 기능을 또 사라는 경우 = 0건이어야 함)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core import config, overlap  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.products import routine_shelf  # noqa: E402


def check(r: dict, shelf: list[dict]) -> list[str]:
    owned = {p["main_effect"] for p in shelf}
    flags = {p["name"]: p for p in shelf}
    problems = []
    if not r["am"] and not r["pm"] and not r["to_buy"]:
        problems.append("조합도 살 것도 없음")
    for part in ("am", "pm"):
        steps = [config.ROUTINE_STEP.get(s["category"], 9) for s in r[part]]
        if steps != sorted(steps):
            problems.append(f"{part} 순서가 틀림")
    if any(flags[s["name"]]["retinoid"] or flags[s["name"]]["acid"] for s in r["am"]):
        problems.append("레티노이드·산이 아침에 있음")
    if any(flags[s["name"]]["vitc"] for s in r["pm"]):
        problems.append("비타민C가 저녁에 있음")
    again = [e for e in r["to_buy"] if e in owned]
    if again:
        problems.append(f"가진 기능을 또 사라고 함: {', '.join(again)}")
    return problems


def main():
    init_db()
    profile_id = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    with connect() as conn:
        shelf = routine_shelf(conn, profile_id)
    print(f"선반: 프로필 {profile_id}, 제품 {len(shelf)}개 (지금 쓸 수 있는 것 {sum(p['usable'] for p in shelf)}개)\n")
    fails = again = 0
    for concern in config.CONCERNS:
        r = overlap.build_routine(concern, shelf)
        problems = check(r, shelf)
        fails += bool(problems)
        again += any(p.startswith("가진 기능") for p in problems)
        line = lambda steps: " → ".join(s["name"] + (f"({s['note']})" if s["note"] else "") for s in steps) or "없음"
        print(f"[{'O' if not problems else 'X'}] {concern} (채울 효능: {', '.join(r['effects'])})")
        print(f"    아침: {line(r['am'])}\n    저녁: {line(r['pm'])}")
        print(f"    살 것: {', '.join(r['to_buy']) or '없음'}" +
              (f" · 쉬어 가는 제품: {', '.join(x['name'] for x in r['resting'])}" if r["resting"] else ""))
        for n in r["notes"]:
            print(f"    참고: {n}")
        for p in problems:
            print(f"    문제: {p}")
    print(f"\n가진 기능을 또 사라는 경우 {again}건, 검사 실패 {fails}건 → {'통과' if again == 0 and fails == 0 else '미달'}")


if __name__ == "__main__":
    main()
