"""(K)now 에이전트(제출한 제안서 2장, 합격 기준 3: 행동 선택).

관찰 -> 결정 -> 행동을 되풀이한다.
- 관찰: 사용자의 요청(제품 하나 / 장바구니 / 피부 고민), 지금까지 한 행동의 결과, 피부 기록이 며칠 전인지.
- 결정: 다음에 쓸 도구 하나를 고른다. LLM(구글 Gemini)은 **도구의 순서만** 고른다. 도구에 넣을 값과 모든 숫자
  (유사도·판정·소진일·금액·조합)는 파이썬 함수가 계산한다. LLM이 지금 쓸 수 없는 도구를 고르거나, 키가 없거나,
  응답이 이상하면 규칙(rule_choice)이 대신 고르고 기록에 그렇게 남긴다.
- 행동: 도구를 실행하고 결과를 관찰에 더한다.
지켜야 할 것: 단계 상한 MAX_STEPS, 모든 단계를 JSONL 기록으로 남김, 데이터를 바꾸는 행동(장부 기록)은 사용자 승인 없이는
하지 않는다(이 에이전트의 도구는 읽기만 한다. 기록은 화면의 '안 사기로 함/샀어요' 버튼으로만).
"""
import json
import os
import time
from datetime import date
from pathlib import Path

import httpx

from app.core import config, overlap
from app.db import connect, latest_skin
from app.routes.cart import review
from app.routes.check import CheckInput, evaluate
from app.routes.products import load_owned, routine_shelf

ROOT = Path(__file__).resolve().parents[1]
LOG_DIR = ROOT / "logs" / "agent"
MAX_STEPS = 10
SKIN_STALE_DAYS = 30          # 피부 기록이 이보다 오래되면 조합을 짜기 전에 먼저 묻는다(제안서)
MODEL = "gemini-3.5-flash-lite"

# 도구: 이름 -> LLM에게 보여 줄 설명
TOOLS = {
    "look_shelf": "선반(보유 제품과 주력 효능, 남은 양)을 본다",
    "check_skin": "가장 최근 피부 기록과 며칠 전인지 본다",
    "judge": "사려는 제품 하나를 선반과 비교해 No/Know/Now로 판정한다(인식률이 낮으면 보류)",
    "review_cart": "장바구니 제품을 선반·장바구니끼리 한꺼번에 심사한다",
    "money_dates": "겹치는 효능 제품의 예상 소진일과 산 금액을 계산한다",
    "build_routine": "피부 고민에 맞는 선반 제품 조합과 아침·저녁 순서를 짠다",
    "ask_user": "사용자에게 먼저 묻고 멈춘다(피부 기록이 오래됐거나 전성분을 다시 받아야 할 때)",
    "finish": "지금까지의 결과로 답하고 끝낸다",
}


# ---------- 관찰 상태 ----------
def needs(request: dict) -> str:
    return request["type"]  # "product" / "cart" / "routine"


def allowed(request: dict, done: dict) -> list[str]:
    """지금 쓸 수 있는 도구(가드). LLM이 고른 도구가 여기에 없으면 규칙으로 바꾼다."""
    kind = needs(request)
    out = []
    if "look_shelf" not in done:
        out.append("look_shelf")
    if kind == "routine" and "look_shelf" in done and "check_skin" not in done:
        out.append("check_skin")
    if kind == "product" and "look_shelf" in done and "judge" not in done:
        out.append("judge")
    if kind == "product" and done.get("judge", {}).get("verdict") == "No" and "money_dates" not in done:
        out.append("money_dates")
    if kind == "cart" and "look_shelf" in done and "review_cart" not in done:
        out.append("review_cart")
    if kind == "routine" and "check_skin" in done and not done["check_skin"].get("stale") and "build_routine" not in done:
        out.append("build_routine")
    if (done.get("judge", {}).get("verdict") == "보류") or (kind == "routine" and done.get("check_skin", {}).get("stale")):
        out.append("ask_user")
    finished = {"product": "judge", "cart": "review_cart", "routine": "build_routine"}[kind]
    if finished in done and done.get("judge", {}).get("verdict") != "보류":
        out.append("finish")
    return out or ["finish"]


def rule_choice(request: dict, done: dict) -> str:
    """규칙으로 고르기(LLM이 없거나 가드에 걸렸을 때). 제안서의 기본 흐름: 조회 -> 판정 -> 보고, 오래된 피부 기록은 먼저 묻기."""
    options = allowed(request, done)
    for t in ("look_shelf", "ask_user", "check_skin", "judge", "review_cart", "build_routine", "money_dates", "finish"):
        if t in options:
            return t
    return "finish"


# ---------- LLM(Gemini): 다음 도구 이름만 받는다 ----------
def gemini_key() -> str | None:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip() or None
    return None


def llm_choice(request: dict, done: dict, key: str, options: list[str]) -> tuple[str | None, str]:
    """Gemini에게 다음 도구 하나를 묻는다. 반환: (도구 이름 또는 None, 이유).
    2026-12-20 첫 실행(logs/agent/criterion3-llm-1-first-run.jsonl 등)에서 LLM이 아직 쓸 수 없는 도구를 자주 골라
    지금 쓸 수 있는 도구 목록(options)을 함께 주고, 'No면 소진일·금액' 규칙을 프롬프트에 더했다(README에 기록)."""
    history = [{"tool": t, "result": summary(t, r)} for t, r in done.items()]
    prompt = (
        "너는 스킨케어 구매 도우미 에이전트의 '순서 결정자'다. 숫자는 계산하지 말고, 다음에 쓸 도구 하나만 고른다.\n"
        "목표: 이미 가진 기능을 다시 사지 않게 하고, 필요한 건 선반 제품으로 채운다.\n"
        f"사용자 요청: {request['text']}\n"
        f"도구: {json.dumps(TOOLS, ensure_ascii=False)}\n"
        f"지금까지 한 일: {json.dumps(history, ensure_ascii=False)}\n"
        f"지금 쓸 수 있는 도구(이 중에서만 고른다): {options}\n"
        "규칙: 같은 도구를 두 번 쓰지 않는다. 피부 기록이 오래됐으면(stale) 조합을 짜기 전에 묻는다. "
        "판정이 '보류'면 전성분을 다시 달라고 묻는다. 판정이 No면 끝내기 전에 money_dates로 "
        "겹치는 제품의 소진일과 산 금액을 알려 준다(언제 다시 보면 되는지). 필요한 결과가 나오면 finish.\n"
        '답은 JSON 하나: {"tool": "도구 이름", "reason": "한국어 한 문장"}'
    )
    for attempt in range(3):  # 무료 키는 1분 요청 수 제한이 있어 429면 잠깐 쉬고 다시
        try:
            res = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
                             headers={"x-goog-api-key": key},
                             json={"contents": [{"parts": [{"text": prompt}]}],
                                   "generationConfig": {"responseMimeType": "application/json", "temperature": 0}},
                             timeout=30)
            if res.status_code in (429, 503) and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            res.raise_for_status()
            d = json.loads(res.json()["candidates"][0]["content"]["parts"][0]["text"])
            return d.get("tool"), d.get("reason", "")
        except Exception as e:  # 네트워크·형식 오류 -> 규칙으로
            return None, f"LLM 오류: {type(e).__name__}"
    return None, "LLM 오류: 요청 제한"


# ---------- 도구 실행(모두 읽기만 한다) ----------
def run_tool(tool: str, request: dict, done: dict, conn, profile_id: int, today: date) -> dict:
    if tool == "look_shelf":
        shelf = load_owned(conn, profile_id)
        return {"count": len(shelf), "products": [{"name": p["name"], "main_effect": p["main_effect"],
                                                    "remaining": p["remaining"]} for p in shelf]}
    if tool == "check_skin":
        rec = request.get("skin_override") or (dict(latest_skin(conn, profile_id)) if latest_skin(conn, profile_id) else None)
        if not rec:
            return {"recorded_on": None, "stale": True, "days": None}
        days = (today - date.fromisoformat(rec["recorded_on"])).days
        return {"recorded_on": rec["recorded_on"], "skin_type": rec.get("skin_type"), "days": days,
                "stale": days > SKIN_STALE_DAYS}
    if tool == "judge":
        out = evaluate(conn, profile_id, CheckInput(**request["product"]))
        return {"verdict": out["verdict"], "recognition": out.get("recognition"), "why": out.get("why") or out.get("sentence"),
                "closest": (out.get("closest") or {}).get("name"), "main_effect": (out.get("_compare") or {}).get("main_effect"),
                "unknown": out.get("unknown", [])[:8]}
    if tool == "review_cart":
        out = review(conn, profile_id, [CheckInput(**p) for p in request["cart"]])
        return {"summary": out["summary"], "items": [{"name": r["name"], "final": r["final"], "why": r["why"],
                                                      "closest": r["closest"], "in_cart": r["in_cart"]}
                                                     for r in out["items"]]}
    if tool == "money_dates":
        # 판정한 제품과 같은 주력 효능의 선반 제품: 예상 소진일(가장 늦은 날)과 산 금액 합
        j = done.get("judge", {})
        shelf = load_owned(conn, profile_id)
        closest = next((p for p in shelf if p["name"] == j.get("closest")), None)
        effect = closest["main_effect"] if closest else None
        same = [p for p in shelf if effect and p["main_effect"] == effect]
        ends = [p["empty_on"] for p in same if p.get("empty_on")]
        return {"effect": effect, "count": len(same), "spent": sum(p["price"] or 0 for p in same),
                "latest_empty_on": max(ends) if ends else None}
    if tool == "build_routine":
        r = overlap.build_routine(request["concern"], routine_shelf(conn, profile_id))
        return {"am": [s["name"] for s in r["am"]], "pm": [s["name"] for s in r["pm"]], "to_buy": r["to_buy"],
                "notes": r["notes"], "missing_core": r["missing_core"]}
    if tool == "ask_user":
        if done.get("judge", {}).get("verdict") == "보류":
            return {"question": "전성분을 다 읽지 못했어요. 제품의 전성분을 통째로 다시 붙여 넣어 주시겠어요?"}
        return {"question": "피부 기록이 오래됐어요. 요즘 피부는 건성·복합성·지성 중 어디에 가까운가요?"}
    return {}


def summary(tool: str, r: dict) -> str:
    """기록·LLM에 넘길 짧은 요약."""
    if tool == "look_shelf":
        return f"선반 제품 {r['count']}개"
    if tool == "check_skin":
        return f"피부 기록 {r.get('days')}일 전" + (" (오래됨, stale)" if r.get("stale") else "")
    if tool == "judge":
        return f"판정 {r['verdict']}: {r.get('why')}"
    if tool == "review_cart":
        s = r["summary"]
        return f"사도 되는 것 {s['buy']}개, 뺄 것 {s['skip']}개, 보류 {s['hold']}개"
    if tool == "money_dates":
        return f"{r['effect']} 제품 {r['count']}개, 산 금액 {r['spent']}원, 가장 늦은 소진일 {r['latest_empty_on']}"
    if tool == "build_routine":
        return f"아침 {len(r['am'])}개, 저녁 {len(r['pm'])}개, 살 것 {r['to_buy'] or '없음'}"
    if tool == "ask_user":
        return f"질문: {r['question']}"
    return "끝"


def run(request: dict, profile_id: int = 1, use_llm: bool = True, today: date | None = None, log_name: str | None = None) -> dict:
    """에이전트 한 번 실행. 반환: 밟은 경로, 단계 기록, 마지막 답. 모든 단계를 logs/agent/*.jsonl에 남긴다."""
    today = today or date.today()
    key = gemini_key() if use_llm else None
    done: dict[str, dict] = {}
    steps = []
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{log_name or time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    with connect() as conn, log_path.open("w", encoding="utf-8") as log:
        for n in range(1, MAX_STEPS + 1):
            options = allowed(request, done)
            tool, reason, by = None, "", "rule"
            if key:
                tool, reason = llm_choice(request, done, key, options)
                by = "llm"
                if tool not in options:  # 가드: 지금 쓸 수 없는 도구 -> 규칙으로
                    reason = f"LLM이 고른 '{tool}'은 지금 쓸 수 없어 규칙으로 바꿈 ({reason})"
                    tool, by = None, "rule(가드)"
            if tool is None:
                tool = rule_choice(request, done)
                reason = reason or "규칙: 기본 흐름(조회 -> 판정 -> 보고)"
            result = run_tool(tool, request, done, conn, profile_id, today)
            done[tool] = result
            step = {"step": n, "observe": {"allowed": options, "done": list(done)[:-1]},
                    "decide": {"tool": tool, "by": by, "reason": reason},
                    "act": {"summary": summary(tool, result), "result": result}}
            steps.append(step)
            log.write(json.dumps(step, ensure_ascii=False, default=str) + "\n")
            if tool in ("finish", "ask_user"):
                break
        else:
            log.write(json.dumps({"step": "상한", "note": f"{MAX_STEPS}단계에서 멈춤"}, ensure_ascii=False) + "\n")
    return {"path": [s["decide"]["tool"] for s in steps], "steps": steps, "log": str(log_path.relative_to(ROOT)),
            "answer": steps[-1]["act"]["summary"] if steps else "", "used_llm": bool(key)}
