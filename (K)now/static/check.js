// 확인하기 화면: 사려는 제품의 전성분을 내 선반과 비교해 No / Know / Now로 보여준다.
// app.js($, showMsg, currentId), shelf.js(esc, won, showView, loadShelf, openEdit), bottles.js를 함께 쓴다.

const checkForm = $("check-form");
const result = $("check-result");

// 판정에 따라 켜지는 글자(명세): No=N,O / Know=K,N,O,W / Now=N,O,W. 괄호는 K와 함께 켜진다.
const LIT = { No: ["n", "o"], Know: ["k", "n", "o", "w"], Now: ["n", "o", "w"] };
const LETTERS = [["(", "k"], ["K", "k"], [")", "k"], ["n", "n"], ["o", "o"], ["w", "w"]];

checkForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(checkForm);
  const price = unitPrice(checkForm);
  const body = { name: f.get("name"), brand: f.get("brand"), price, volume: withMl(f.get("volume")),
                 category: f.get("category"),
                 container: f.get("category") === "크림" ? f.get("container") : null,
                 raw_ingredients: f.get("raw_ingredients"), claimed_effects: pickedClaims("c") };
  const res = await fetch(`/api/profiles/${currentId}/check`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) { formError(typeof data.detail === "string" ? data.detail : "입력한 값을 다시 확인해 주세요."); return; }
  // 인식률이 낮아 판정 보류: 결과 대신 입력 칸에 이유와 모르는 성분을 보여 주고 다시 붙여 넣게 한다
  if (data.verdict === "보류") {
    const shown = data.unknown.slice(0, 8).join(", ") + (data.unknown.length > 8 ? ` 외 ${data.unknown.length - 8}개` : "");
    formError(`${data.sentence} 모르는 성분: ${shown}`);
    return;
  }
  showMsg("");
  renderResult(data);
  // 같은 제품을 에이전트로도 돌려 '에이전트가 한 일'(관찰 -> 결정 -> 행동)을 결과 아래에 붙인다(기록은 남기지 않음, agent.js)
  runAgent({ type: "product", product: body, text: `${body.name} 살까?` })
    .then((ag) => { const box = $("check-agent"); if (box) box.innerHTML = agentLogHTML(ag); })
    .catch(() => { const box = $("check-agent"); if (box) box.innerHTML = ""; });
});

function renderResult(d) {
  lastResult = d;
  checkForm.hidden = true;
  result.hidden = false;
  const lit = LIT[d.verdict];
  const logo = LETTERS.map(([ch, key], i) =>
    `<span class="${lit.includes(key) ? "on" : ""}" style="--i:${i}">${ch}</span>`).join("");

  // 선반 한 단: 가장 비슷한 보유 제품 옆에 사려는 제품을 윤곽선 병으로 세운다
  let shelf = "";
  if (d.closest) {
    const bottles = [];
    for (const p of d.shelf_row) {
      bottles.push(shelfBottle(p, p.id === d.closest.id));
      if (p.id === d.closest.id) {
        bottles.push(`<div class="bottle-btn new-bottle">${bottleSVG(shapeKey(d.new.category, d.new.container), "none", 100, { outline: true })}
          <span class="bottle-text"><span class="bottle-name">사려는 제품</span></span></div>`);
      }
    }
    shelf = `<div class="shelf-row check-shelf">${bottles.join("")}</div><div class="shelf-line"></div>`;
  }

  const lines = [];
  // 내세우는 효능과 성분이 하는 일(effects.js)
  const t = explainSentences({ ...d.explain, category: d.new.category });
  lines.push(`<li><span class="k">이 제품</span> <strong>${esc(t.lead)}</strong> ${esc(t.body)}` +
    (d.explain.shares.length ? `<span class="muted small ex-shares">성분이 하는 일: ${topShares(d.explain.shares).map(([e, v]) => `${esc(e)} ${v}%`).join(" · ")}</span>` : "") +
    (t.why ? `<span class="muted small ex-shares">${esc(t.why)}</span>` : "") + `</li>`);
  const u = d.use_labels;
  lines.push(`<li><span class="k">쓰는 시기</span> ${esc([u.skin_use, u.season, u.time_of_day].join(" · "))}` +
    (u.situations.length ? ` · ${esc(u.situations.join(", "))}` : "") + ` <span class="muted">(전성분으로 추천)</span></li>`);
  if (u.avoid.length) lines.push(`<li><span class="k">피할 때</span> <span class="mark">자극</span> ${esc(u.avoid_reason)}</li>`);
  if (d.revisit) lines.push(`<li><span class="k">살 시점</span> ${esc(d.revisit.text)}</li>`);
  if (d.money) lines.push(`<li><span class="k">산 금액</span> ${esc(d.money.text)}</li>`);
  for (const c of d.conc_diffs) lines.push(`<li><span class="k">농도</span> ${esc(c)}</li>`);
  for (const fr of d.friends) lines.push(`<li><span class="k">친구 선반</span> ${esc(fr.profile)}의 선반에 비슷한 제품이 있어요: ${esc(fr.product)} (유사도 ${fr.similarity}%)</li>`);

  result.innerHTML = `
    <div class="verdict v-${d.verdict}">
      <div class="verdict-logo" aria-hidden="true">${logo}</div>
      <p class="verdict-sentence">${esc(d.sentence)}</p>
      <p class="sr-only">판정: ${d.verdict}</p>
    </div>
    <div class="check-summary">
      ${d.summary.map((s, i) => {
        // 가장 비슷한 보유 제품과의 유사도 문장(요약의 마지막 줄)은 크게
        const similar = d.closest && i === d.summary.length - 1;
        return `<p${similar ? ' class="similar"' : ""}>${esc(s)}</p>`;
      }).join("")}
      ${d.why ? `<p class="why">판정 이유: ${esc(d.why)}</p>` : ""}
      ${d.scores ? `<p class="muted small">성분 점수 ${d.scores.ingredient}% · 효능 점수 ${d.scores.effect}% · 인식률 ${d.recognition}%</p>` : ""}
    </div>
    ${shelf}
    <ul class="check-lines">${lines.join("")}</ul>
    ${keyIngredientsHTML(d.new.key_ingredients)}
    ${d.closest ? overlayHTML(d) : `<p class="muted">선반에 비교할 제품이 없어요. 제품을 올리면 겹치는지 알려드려요.</p>`}
    <div class="actions decide">
      <button class="small" id="check-again">다른 제품 확인하기</button>
      <span class="decide-buttons">
        <button class="small" data-decision="안 사기로 함">안 사기로 함</button>
        <button class="small" data-decision="고민해 볼게요">고민해 볼게요</button>
        <button data-decision="샀어요">샀어요</button>
      </span>
    </div>
    <div id="check-agent"><p class="muted small">에이전트가 같은 제품을 선반과 다시 살펴보는 중이에요…</p></div>
    <p class="muted small disclaimer">성분 기준 추정치이며 실제 사용감과 효과는 다를 수 있음</p>`;
  window.scrollTo(0, 0);
  if (d.closest) requestAnimationFrame(() => drawLinks(d));

  $("check-again").addEventListener("click", resetCheck);
  result.querySelectorAll("[data-decision]").forEach((b) => b.addEventListener("click", () => decide(d, b.dataset.decision)));
}

function shelfBottle(p, isClosest) {
  return `<div class="bottle-btn${isClosest ? " closest" : ""}">${bottleSVG(shapeKey(p.category, p.container), effectColor(p.main_effect), p.remaining)}
    <span class="bottle-text">${p.brand ? `<span class="bottle-brand">${esc(p.brand)}</span>` : ""}<span class="bottle-name">${esc(p.name)}</span></span></div>`;
}

// ---- 성분 겹쳐보기: 두 제품의 전성분을 두 줄의 세로 목록으로 놓고 겹치는 성분을 선으로 잇는다 ----
function overlayHTML(d) {
  const col = (items, side) => {
    const out = [];
    let lineDrawn = false;
    for (const it of items) {
      if (it.below_1pct && !lineDrawn) {
        out.push(`<li class="pct-line">여기부터 1% 이하로 추정</li>`);
        lineDrawn = true;
      }
      const shared = d.shared_weights[it.key] !== undefined;
      const marks = (it.irritant ? `<span class="mark">자극</span>` : "") + (it.fragrance ? `<span class="mark">향</span>` : "");
      // 위쪽(함량 많은) 성분일수록 글자를 크게: 가중치 3 / 2 / 1 / 0.5
      out.push(`<li class="ing w${String(it.weight).replace(".", "")}${shared ? " shared" : ""}" data-key="${esc(it.key)}" data-side="${side}">
        ${side === "a" ? marks : ""}<span class="nm">${esc(it.name)}</span>${side === "b" ? marks : ""}</li>`);
    }
    return out.join("");
  };
  const ownedName = (d.closest.brand ? d.closest.brand + " " : "") + d.closest.name;
  return `<section class="overlay">
    <h3>성분 겹쳐보기</h3>
    <p class="muted small">겹치는 성분끼리 선으로 이었어요. 두 제품 모두에서 앞쪽(많이 든) 성분일수록 선이 굵어요.</p>
    <div class="overlay-head"><span>사려는 제품</span><span>${esc(ownedName)}</span></div>
    <div class="overlay-body" id="overlay-body">
      <ol class="col-a">${col(d.new.items, "a")}</ol>
      <svg class="links" id="overlay-links" aria-hidden="true"></svg>
      <ol class="col-b">${col(d.closest.items, "b")}</ol>
    </div>
  </section>`;
}

function drawLinks(d) {
  const body = $("overlay-body"), svg = $("overlay-links");
  if (!body || !svg) return;
  const box = body.getBoundingClientRect(), gap = svg.getBoundingClientRect();
  svg.setAttribute("width", gap.width);
  svg.setAttribute("height", box.height);
  const find = (side, key) => body.querySelector(`li.ing[data-side="${side}"][data-key="${CSS.escape(key)}"]`);
  const paths = [];
  for (const [key, w] of Object.entries(d.shared_weights)) {
    const a = find("a", key), b = find("b", key);
    if (!a || !b) continue;
    const ya = a.getBoundingClientRect().top + a.getBoundingClientRect().height / 2 - box.top;
    const yb = b.getBoundingClientRect().top + b.getBoundingClientRect().height / 2 - box.top;
    const x2 = gap.width;
    const width = 0.6 + w * 0.45; // 가중치(두 제품의 합)가 클수록 굵게
    paths.push(`<path d="M0 ${ya} C ${x2 / 2} ${ya}, ${x2 / 2} ${yb}, ${x2} ${yb}" stroke-width="${width.toFixed(2)}"/>`);
  }
  svg.innerHTML = paths.join("");
}
// 화면 폭이 바뀌면 글자 위치가 달라지므로 선을 다시 그린다
let lastResult = null;
window.addEventListener("resize", () => { if (lastResult) drawLinks(lastResult); });

// ---- 결정: 안 사기로 함(장부에 참음) / 고민해 볼게요(선반 위 고민 중 목록) / 샀어요(선반에 올리고 장부에 들임) ----
async function decide(d, decision) {
  const res = await fetch(`/api/checks/${d.id}/decision`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ decision }),
  });
  const data = await res.json();
  if (!res.ok) { showMsg(data.detail); return; }
  if (decision === "고민해 볼게요") {
    resetCheck();
    goShelf();
    showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
  } else if (decision === "안 사기로 함") {
    resetCheck();
    goShelf();
    showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
  } else {
    resetCheck();
    await loadShelf();
    openEdit(data.product_id); // 개봉일, 사용 기한 등을 이어서 넣을 수 있게
    showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
  }
}

// 크림일 때만 용기 모양(단지/튜브)을 고른다. 제품 올리기와 같음
$("c-category").addEventListener("change", (e) => ($("c-container-wrap").hidden = e.target.value !== "크림"));

function resetCheck() {
  checkForm.reset();
  showPackNote(checkForm);
  $("c-container-wrap").hidden = true;
  setClaims("c", []);
  checkForm.hidden = false;
  result.hidden = true;
  result.innerHTML = "";
  lastResult = null;
}

function goShelf() {
  showView("shelf");
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === "shelf"));
  loadShelf();
}

// ---- 선반 위쪽: 고민 중인 제품 ----
// '다시 확인하기'를 누르면 지금 선반과 다시 비교한 결과를 바로 보여준다(그 화면에서 다시 고른다).
async function loadThinking() {
  const list = await (await fetch(`/api/profiles/${currentId}/thinking`)).json();
  const box = $("thinking");
  box.hidden = list.length === 0;
  box.innerHTML = list.length ? `<p class="revisits-title">고민 중인 제품</p>` + list.map((r) => `
    <div class="revisit-row"><span>${r.brand ? esc(r.brand) + " " : ""}${esc(r.product_name)} <span class="muted small">${esc(r.checked_on)} 확인 · ${esc(r.verdict)}</span></span>
      <span class="decide-buttons">
        <button class="small link" data-stop="${r.id}">목록에서 빼기</button>
        <button class="small" data-think="${r.id}">다시 확인하기</button>
      </span></div>`).join("") : "";
  box.querySelectorAll("[data-stop]").forEach((b) => b.addEventListener("click", async () => {
    await fetch(`/api/checks/${b.dataset.stop}/stop-thinking`, { method: "POST" });
    loadThinking();
  }));
  box.querySelectorAll("[data-think]").forEach((b) => b.addEventListener("click", async () => {
    const r = list.find((x) => String(x.id) === b.dataset.think);
    await fetch(`/api/checks/${r.id}/stop-thinking`, { method: "POST" });
    showView("check");
    document.querySelectorAll(".tabs button").forEach((t) => t.classList.toggle("active", t.dataset.view === "check"));
    resetCheck();
    checkForm.elements.name.value = r.product_name;
    checkForm.elements.brand.value = r.brand ?? "";
    checkForm.elements.price.value = withCommas(r.price); checkForm.elements.pack.value = "1"; showPackNote(checkForm);
    checkForm.elements.volume.value = r.volume ?? "";
    checkForm.elements.category.value = r.category ?? "세럼";
    if (r.container) checkForm.elements.container.value = r.container;
    $("c-container-wrap").hidden = checkForm.elements.category.value !== "크림";
    setClaims("c", (r.claimed_effects || "").split(",").filter(Boolean));
    checkForm.elements.raw_ingredients.value = r.raw_ingredients;
    checkForm.requestSubmit();
  }));
}

// ---- 선반 위쪽: 다시 볼 때가 된 제품 ----
async function loadRevisits() {
  if (!currentId) return;
  loadThinking();
  const list = await (await fetch(`/api/profiles/${currentId}/revisits`)).json();
  const box = $("revisits");
  box.hidden = list.length === 0;
  box.innerHTML = list.length ? `<p class="revisits-title">다시 볼 때가 된 제품</p>` + list.map((r) => `
    <div class="revisit-row"><span>${esc(r.product_name)} <span class="muted small">${esc(r.revisit_on)}에 다시 보기로 함</span></span>
      <button class="small" data-revisit="${r.id}">다시 확인하기</button></div>`).join("") : "";
  box.querySelectorAll("[data-revisit]").forEach((b) => b.addEventListener("click", async () => {
    const r = list.find((x) => String(x.id) === b.dataset.revisit);
    await fetch(`/api/checks/${r.id}/revisited`, { method: "POST" });
    showView("check");
    document.querySelectorAll(".tabs button").forEach((t) => t.classList.toggle("active", t.dataset.view === "check"));
    resetCheck();
    checkForm.elements.name.value = r.product_name;
    checkForm.elements.brand.value = r.brand ?? "";
    checkForm.elements.price.value = withCommas(r.price); checkForm.elements.pack.value = "1"; showPackNote(checkForm);
    checkForm.elements.volume.value = r.volume ?? "";
    checkForm.elements.category.value = r.category ?? "세럼";
    if (r.container) checkForm.elements.container.value = r.container;
    $("c-container-wrap").hidden = checkForm.elements.category.value !== "크림";
    setClaims("c", (r.claimed_effects || "").split(",").filter(Boolean));
    checkForm.elements.raw_ingredients.value = r.raw_ingredients;
    loadRevisits();
  }));
}
