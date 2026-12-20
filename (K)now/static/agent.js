// 에이전트 단계 기록 그리기(관찰 -> 결정 -> 행동). 서버: app/routes/agent_api.py, app/agent.py
// shelf.js(esc)를 함께 쓴다.
const TOOL_NAMES = { look_shelf: "선반 보기", check_skin: "피부 기록 보기", judge: "판정", review_cart: "장바구니 심사",
  money_dates: "소진일·금액 계산", build_routine: "조합 짜기", ask_user: "먼저 묻기", finish: "끝내기" };

async function runAgent(body) {
  const res = await fetch(`/api/profiles/${currentId}/agent`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const d = await res.json();
  if (!res.ok) throw new Error(typeof d.detail === "string" ? d.detail : "에이전트를 실행하지 못했어요. 다시 눌러 주세요.");
  return d;
}

const stepResult = (d, tool) => d.steps.find((s) => s.decide.tool === tool)?.act.result;

function agentLogHTML(d) {
  const who = d.used_llm ? `Gemini(${esc(d.model)})가 순서를 고름` : "규칙이 순서를 고름(API 키 없음)";
  return `<details class="agent-log"><summary>에이전트가 한 일 · ${d.steps.length}단계 · ${who}</summary>
    <ol>${d.steps.map((s) => `<li>
      <b>${esc(TOOL_NAMES[s.decide.tool] ?? s.decide.tool)}</b>
      <span class="muted small">${s.decide.by === "llm" ? "LLM이 고름" : s.decide.by === "rule" ? "규칙" : "LLM 선택을 규칙이 바꿈"}</span>
      <div class="small">관찰: 쓸 수 있는 도구 ${esc(s.observe.allowed.map((t) => TOOL_NAMES[t] ?? t).join(", "))}</div>
      <div class="small">결정 이유: ${esc(s.decide.reason)}</div>
      <div class="small">행동 결과: ${esc(s.act.summary)}</div></li>`).join("")}</ol>
    <p class="muted small">숫자(판정·소진일·금액·조합)는 모두 파이썬 계산이에요. 기록 파일: ${esc(d.log)}</p></details>`;
}
