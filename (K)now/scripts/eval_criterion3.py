"""합격 기준 3: 행동 선택. "시험 상황 5개에서 미리 적어둔 경로를 밟고 모든 단계가 기록으로 남음."

실행: .venv/bin/python scripts/eval_criterion3.py          (Gemini가 순서를 고름. 키는 .env의 GEMINI_API_KEY)
      .venv/bin/python scripts/eval_criterion3.py --rule   (LLM 없이 규칙만: 두 방식의 경로 비교용)
경로(expected)는 실행 전에 이 파일에 적어 두었다. 기록은 logs/agent/criterion3-*.jsonl.
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import agent  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.routes.golden import analyze_catalog  # noqa: E402


def product(info, key):
    p = info[key]
    return {"name": p["name"], "brand": p["brand"], "category": p["category"], "raw_ingredients": p["raw_ingredients"]}


def scenarios(info, today):
    fresh = {"recorded_on": today.isoformat(), "skin_type": "복합성"}
    old = {"recorded_on": "2026-09-01", "skin_type": "건성"}
    return [
        {"name": "1. 제품 하나, 선반에 비슷한 게 많음",
         "request": {"type": "product", "text": "더마토리 히알샷 앰플 살까?", "product": product(info, "더마토리 히알샷 베리어 B5 앰플")},
         "expected": ["look_shelf", "judge", "money_dates", "finish"]},
        {"name": "2. 제품 하나, 전성분 인식률이 낮음",
         "request": {"type": "product", "text": "라로슈포제 시카플라스트 크림 살까?",
                     "product": product(info, "라로슈포제 시카플라스트 멀티 리페어 크림")},
         "expected": ["look_shelf", "judge", "ask_user"]},
        {"name": "3. 장바구니 3개",
         "request": {"type": "cart", "text": "장바구니에 담은 3개 사도 될까?",
                     "cart": [product(info, k) for k in ("메디큐브 PDRN 핑크 콜라겐 캡슐크림",
                                                          "아누아 피디알엔 히알루론산 100 수분 크림", "아이오페 레티놀 레티젝션 세럼")]},
         "expected": ["look_shelf", "review_cart", "finish"]},
        {"name": "4. 피부 고민, 피부 기록이 최신",
         "request": {"type": "routine", "text": "요즘 트러블 나는데 뭐 바르지?", "concern": "트러블", "skin_override": fresh},
         "expected": ["look_shelf", "check_skin", "build_routine", "finish"]},
        {"name": "5. 피부 고민, 피부 기록이 오래됨",
         "request": {"type": "routine", "text": "건조한데 루틴 짜 줘", "concern": "건조함", "skin_override": old},
         "expected": ["look_shelf", "check_skin", "ask_user"]},
    ]


def main():
    init_db()
    use_llm = "--rule" not in sys.argv
    today = date.today()
    with connect() as conn:
        info = analyze_catalog(conn)
    passed = 0
    mode = "llm" if use_llm else "rule"
    for i, s in enumerate(scenarios(info, today), 1):
        r = agent.run(s["request"], profile_id=1, use_llm=use_llm, today=today, log_name=f"criterion3-{mode}-{i}")
        ok = r["path"] == s["expected"] and all(Path(agent.ROOT / r["log"]).read_text(encoding="utf-8").count("\n") >= len(r["path"]) for _ in [0])
        passed += ok
        print(f"[{'O' if ok else 'X'}] {s['name']}")
        print(f"    기대: {' → '.join(s['expected'])}\n    실제: {' → '.join(r['path'])}")
        for st in r["steps"]:
            print(f"      {st['step']}. {st['decide']['tool']:13} ({st['decide']['by']}) {st['act']['summary']}")
        print(f"    기록: {r['log']}")
    print(f"\n순서를 고른 쪽: {'Gemini(' + agent.MODEL + ')' if use_llm and agent.gemini_key() else '규칙'}"
          f" · 경로 일치 {passed}/5 → {'통과' if passed == 5 else '미달'}")


if __name__ == "__main__":
    main()
