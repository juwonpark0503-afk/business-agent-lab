// 피부 고민별 조합(합격 기준 4). 에이전트가 선반 보기 -> 피부 기록 보기 -> 조합 짜기 순서로 돈다.
// 피부 기록이 오래됐으면 조합 대신 먼저 묻는다. app.js($, showMsg), agent.js(runAgent, agentLogHTML)를 함께 쓴다.
(() => {
  const box = $("routine"), out = $("routine-result");
  const CONCERNS = ["건조함", "잡티·톤", "주름·탄력", "트러블", "붉음·예민"];
  $("concerns").innerHTML = CONCERNS.map((c) => `<button type="button" data-c="${c}">${c}</button>`).join("");
  $("to-routine").addEventListener("click", () => { checkForm.hidden = true; result.hidden = true; box.hidden = false; });
  $("routine-back").addEventListener("click", () => { box.hidden = true; checkForm.hidden = false; });

  $("concerns").addEventListener("click", async (e) => {
    const b = e.target.closest("button[data-c]");
    if (!b) return;
    document.querySelectorAll("#concerns button").forEach((x) => x.classList.toggle("on", x === b));
    out.innerHTML = `<p class="muted small">선반과 피부 기록을 보고 있어요…</p>`;
    let d;
    try { d = await runAgent({ type: "routine", concern: b.dataset.c, text: `요즘 ${b.dataset.c} 고민인데 뭐 바르지?` }); }
    catch (err) { out.innerHTML = ""; showMsg(err.message); return; }
    const r = stepResult(d, "build_routine"), ask = stepResult(d, "ask_user");
    const list = (names) => names.length ? `<ol class="routine-steps">${names.map((n) => `<li>${esc(n)}</li>`).join("")}</ol>` : `<p class="muted small">없음</p>`;
    out.innerHTML = (r && r.missing_core ? `
      <p><b>선반에 ${esc(r.missing_core)} 제품이 없어서 조합을 짤 수 없어요.</b></p>
      <p><b>살 것:</b> ${esc(r.to_buy.join(", "))} 제품. 확인하기에서 찾아보세요.</p>`
      : r ? `
      <h3>아침</h3>${list(r.am)}
      <h3>저녁</h3>${list(r.pm)}
      <p><b>살 것:</b> ${r.to_buy.length ? esc(r.to_buy.join(", ")) + " 제품이 선반에 없어요. 확인하기에서 찾아보세요." : "없어요. 선반 제품으로 충분해요."}</p>
      ${r.notes.map((n) => `<p class="muted small">${esc(n)}</p>`).join("")}
      <p class="muted small">바르는 순서: 토너 → 에센스 → 세럼·앰플 → 크림. 레티놀·산은 저녁, 비타민C는 아침에만 넣었어요.</p>`
      : ask ? `<p><b>${esc(ask.question)}</b></p><p class="muted small">선반 맨 위 '지금 피부'에서 바꾼 뒤 다시 눌러 주세요.</p>` : "")
      + agentLogHTML(d);
  });
})();
