// 장부 화면(명세 기능 6·8). app.js의 $, currentId, shelf.js의 esc, bottles.js의 effectColor를 함께 쓴다.
// 돈은 모두 '산 가격 그대로' 센다.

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

// 맨 위 요약 세 줄: 산 금액, 잠자는 제품, 아낀 돈 (2026-12-19 사용자 결정으로 '묶인 돈'·'잠자는 자산'·'참은 돈'에서 바꿈)
function summaryHTML(s) {
  const line = (label, amount, note) => `
    <div class="sum-row"><dt>${label}${note ? `<span class="muted small"> ${note}</span>` : ""}</dt>
    <dd class="num">${num(amount)}원</dd></div>`;
  const boughtNote = "지금 선반 제품" + (s.unpriced ? ` · 가격 모르는 ${s.unpriced}개 빼고` : "");
  return `<dl class="ledger-sum">
    ${line("산 금액", s.bought, boughtNote)}
    ${line("잠자는 제품", s.asleep_amount, `${s.asleep_count}개 · 6개월 넘게 안 씀`)}
    ${line("아낀 돈", s.saved, `${s.saved_count}번 안 사기로 함`)}
  </dl>`;
}

// 효능별 제품: 병 색과 같은 색의 가로 막대 하나(제품 수 비율) + 효능마다 제품 목록.
// 제품은 주력 효능 한 곳에만 들어간다. 색만으로 구분하지 않게 이름·개수·금액을 글자로 적는다.
function effectBarHTML(s) {
  if (!s.by_effect.length) return "";
  const total = s.by_effect.reduce((a, e) => a + e.count, 0);
  const name = (e) => e.effect ?? "효능 모름";
  const label = (p) => (p.brand ? p.brand + " " : "") + p.name;
  return `<h3 class="ledger-h">효능별 제품</h3>
    <div class="effect-bar" role="img" aria-label="${s.by_effect.map((e) => `${name(e)} ${e.count}개`).join(", ")}">
      ${s.by_effect.map((e) => `<span style="flex:${e.count};background:${effectColor(e.effect)}"></span>`).join("")}
    </div>
    <ul class="effect-groups">
      ${s.by_effect.map((e) => `<li>
        <div class="eg-head"><span class="swatch" style="background:${effectColor(e.effect)}"></span>
          <b>${esc(name(e))}</b> ${e.count}개<span class="num">${num(e.amount)}원</span></div>
        <p class="eg-items">${e.products.map((p) => esc(label(p))).join(" · ")}</p></li>`).join("")}
    </ul>
    <p class="muted small">제품은 병 색(내세우는 효능) 한 곳에만 넣었어요.</p>`;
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

// 내역: 종이 장부(금전출납부)처럼. 열은 날짜, 적요, 쓴 돈, 아낀 돈. 최근 달이 위, 달마다 합계 줄.
// (2026-12-21 사용자 요청 "진짜 장부처럼". 선반 총액 칸은 2026-12-19 결정대로 없음.
//  들임 → 쓴 돈, 참음 → 아낀 돈, 비움(다 씀)은 돈이 오가지 않아 적요에만 적는다.)
function entriesHTML(entries) {
  if (!entries.length) {
    return `<h3 class="ledger-h">내역</h3>
      <p class="muted">아직 기록이 없어요. 선반에 제품을 올리거나, 확인하기에서 "안 사기로 함"·"샀어요"를 고르면 여기에 쌓여요.</p>`;
  }
  // 삼·안 삼은 금액이 어느 칸에 있는지로 알 수 있어 적지 않고, 돈이 오가지 않는 '다 씀'만 적는다
  // 금액 칸: 가격을 몰라 0원으로 적힌 줄은 "가격 모름"
  const cell = (e, kind) => e.kind !== kind ? "" : e.amount ? num(e.amount) : '<span class="muted small">모름</span>';
  // 달마다 묶기(entries는 최근 것이 위)
  const months = [];
  for (const e of entries) {
    const key = e.entry_on.slice(0, 7);
    if (!months.length || months.at(-1).key !== key) months.push({ key, rows: [] });
    months.at(-1).rows.push(e);
  }
  const sum = (rows, kind) => rows.filter((e) => e.kind === kind).reduce((a, e) => a + (e.amount || 0), 0);
  const body = months.map((m) => {
    const [y, mo] = m.key.split("-");
    return m.rows.map((e) => `<tr class="k-${e.kind}">
        <td class="num date">${e.entry_on.slice(5).replace("-", ".")}</td>
        <td>${e.kind === "비움" ? '<span class="note">다 씀</span>' : ""}${esc(e.product_name)}</td>
        <td class="num out">${cell(e, "들임")}</td>
        <td class="num save">${cell(e, "참음")}</td></tr>`).join("") +
      `<tr class="month-total"><td colspan="2">${y}년 ${Number(mo)}월 합계</td>
        <td class="num out">${num(sum(m.rows, "들임"))}</td><td class="num save">${num(sum(m.rows, "참음"))}</td></tr>`;
  }).join("");
  return `<h3 class="ledger-h">내역</h3>
    <div class="ledger-paper">
    <table class="ledger-table">
      <thead><tr><th>날짜</th><th>적요</th><th class="num">쓴 돈</th><th class="num">아낀 돈</th></tr></thead>
      <tbody>${body}</tbody>
    </table>
    </div>
    <p class="muted small">쓴 돈은 산 제품, 아낀 돈은 확인하고 안 사기로 한 제품이에요. '다 씀'은 다 써서 선반에서 내린 제품이에요.</p>`;
}
