// 장부 화면(명세 기능 6·8). app.js의 $, currentId, shelf.js의 esc, bottles.js의 effectColor를 함께 쓴다.
// 돈은 모두 '산 가격 그대로' 센다. 들임은 선반 총액 +, 비움은 −, 참음은 선반 총액과 상관없다.

const num = (n) => n.toLocaleString("ko-KR");
// 장부 날짜는 짧게: 2026-12-10 → 26.12.10
const shortDate = (d) => d.slice(2).replaceAll("-", ".");

async function loadLedger() {
  if (!currentId) return;
  const res = await fetch(`/api/profiles/${currentId}/ledger`);
  if (!res.ok) { $("ledger").innerHTML = ""; return; }
  const { summary, entries } = await res.json();
  $("ledger").innerHTML = summaryHTML(summary) + effectBarHTML(summary) + expiringHTML(summary) + entriesHTML(entries);
}

// 맨 위 요약 세 줄: 선반에 묶인 돈, 잠자는 자산, 지금까지 참은 돈
function summaryHTML(s) {
  const line = (label, amount, note) => `
    <div class="sum-row"><dt>${label}${note ? `<span class="muted small"> ${note}</span>` : ""}</dt>
    <dd class="num">${num(amount)}원</dd></div>`;
  return `<dl class="ledger-sum">
    ${line("선반에 묶인 돈", s.tied, s.unpriced ? `가격 모르는 ${s.unpriced}개 빼고` : "")}
    ${line("잠자는 자산", s.asleep_amount, `${s.asleep_count}개 · 6개월 넘게 안 씀`)}
    ${line("지금까지 참은 돈", s.saved, `${s.saved_count}번`)}
  </dl>`;
}

// 효능별 편중: 병 색과 같은 색의 가로 막대 하나. 색만으로 구분하지 않게 아래에 이름과 금액을 글자로 적는다.
function effectBarHTML(s) {
  if (!s.by_effect.length) return "";
  const total = s.by_effect.reduce((a, e) => a + e.amount, 0);
  const name = (e) => e.effect ?? "효능 모름";
  const pct = (e) => Math.round((100 * e.amount) / total);
  return `<h3 class="ledger-h">효능별 묶인 돈</h3>
    <div class="effect-bar" role="img" aria-label="${s.by_effect.map((e) => `${name(e)} ${pct(e)}%`).join(", ")}">
      ${s.by_effect.map((e) => `<span style="flex:${e.amount};background:${effectColor(e.effect)}"></span>`).join("")}
    </div>
    <ul class="effect-legend">
      ${s.by_effect.map((e) => `<li><span class="swatch" style="background:${effectColor(e.effect)}"></span>
        ${esc(name(e))}<span class="num">${num(e.amount)}원 · ${pct(e)}%</span></li>`).join("")}
    </ul>`;
}

// 사용 기한 임박 제품(선반과 같은 기준: 기한까지 90일 이내)
function expiringHTML(s) {
  if (!s.expiring.length) return "";
  return `<h3 class="ledger-h">사용 기한 임박</h3>
    <ul class="ledger-soon">
      ${s.expiring.map((p) => `<li><span>${esc(p.name)}</span>
        <span class="num">${p.days_left < 0 ? "기한 지남" : p.days_left + "일 남음"}</span></li>`).join("")}
    </ul>`;
}

// 내역: 통장처럼 한 줄씩. 열은 날짜, 내용, 금액, 선반 총액. 최근 것이 위.
function entriesHTML(entries) {
  if (!entries.length) {
    return `<h3 class="ledger-h">내역</h3>
      <p class="muted">아직 기록이 없어요. 선반에 제품을 올리거나, 확인하기에서 "안 사기로 함"·"샀어요"를 고르면 여기에 쌓여요.</p>`;
  }
  // 가격을 몰라 0원으로 적힌 줄은 "가격 모름"으로 보인다
  const amount = (e) => !e.amount ? '<span class="muted small">가격 모름</span>'
    : e.kind === "들임" ? "+" + num(e.amount) : e.kind === "비움" ? "−" + num(e.amount) : num(e.amount);
  return `<h3 class="ledger-h">내역</h3>
    <table class="ledger-table">
      <thead><tr><th>날짜</th><th>내용</th><th class="num">금액</th><th class="num">선반 총액</th></tr></thead>
      <tbody>${entries.map((e) => `<tr class="k-${e.kind}">
        <td class="num date">${shortDate(e.entry_on)}</td>
        <td><span class="kind">${e.kind}</span> ${esc(e.product_name)}</td>
        <td class="num">${amount(e)}</td>
        <td class="num">${num(e.balance)}</td></tr>`).join("")}
      </tbody>
    </table>
    <p class="muted small">참음은 사지 않은 금액이라 선반 총액이 바뀌지 않아요.</p>`;
}
