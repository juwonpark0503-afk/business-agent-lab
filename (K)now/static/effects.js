// 내세우는 효능과 '성분이 하는 일'(2026-12-15). app.js($, menu), shelf.js(esc), bottles.js를 함께 쓴다.
//
// 시험 중(사용자가 써 보고 고르기로 함):
//   효능 버튼  A = 제품명과 전성분만으로 정함(버튼 없음)
//              B = 이름에 효능 단어가 없으면 '내세우는 효능' 버튼을 보여 줌(선택)
//   제품 상세  1 = 병 하나와 문장. 병을 누르면 색 층 병과 비율이 펼쳐짐
//              2 = 처음부터 병 두 개(내세우는 효능 / 성분이 하는 일)와 문장
// 고른 값은 이 브라우저(localStorage)에만 기억한다. 하나로 정하면 스위치는 지운다.

const testMode = {
  get effect() { return localStorage.getItem("test.effect") || "A"; },
  get detail() { return localStorage.getItem("test.detail") || "1"; },
};

function renderTestSwitches() {
  const row = (key, label, options) => `<p class="test-label">${label}</p><div class="seg test-seg">` +
    options.map(([v, text]) => `<button class="small${testMode[key] === v ? " on" : ""}" data-test="${key}" data-value="${v}">${text}</button>`).join("") +
    `</div>`;
  $("test-switches").innerHTML = `<hr><p class="muted small test-title">시험 중 (써 보고 고르기)</p>` +
    row("effect", "효능 버튼", [["A", "A 이름+성분"], ["B", "B 버튼 보임"]]) +
    row("detail", "제품 상세", [["1", "1 병 누르면"], ["2", "2 병 두 개"]]);
}
$("test-switches").addEventListener("click", (e) => {
  e.stopPropagation(); // 메뉴가 닫히지 않게
  const b = e.target.closest("[data-test]");
  if (!b) return;
  localStorage.setItem("test." + b.dataset.test, b.dataset.value);
  renderTestSwitches();
  updateClaimBox("f");
  updateClaimBox("c");
  showMsg(b.dataset.test === "effect" ? `효능 버튼을 ${b.dataset.value} 방식으로 바꿨어요.` : `제품 상세를 ${b.dataset.value} 방식으로 바꿨어요. 병을 눌러 보세요.`);
});
renderTestSwitches();

// ---- 받침에 따라 조사 붙이기 ----
function josa(word, pair) {
  const core = String(word).replace(/['")」\s]+$/, "");
  const c = core.charCodeAt(core.length - 1);
  const has = c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 !== 0;
  const [without, withB] = { "와/과": ["와", "과"], "은/는": ["는", "은"], "이/가": ["가", "이"], "을/를": ["를", "을"] }[pair];
  return word + (has ? withB : without);
}

// ---- 제품명 단서와 내세우는 효능 버튼(B 방식) ----
let nameHints = {};
fetch("/api/name-hints").then((r) => r.json()).then((h) => { nameHints = h; updateClaimBox("f"); updateClaimBox("c"); });

function nameHasHint(name) {
  const n = String(name || "").replace(/\s/g, "").toLowerCase();
  return Object.values(nameHints).some((words) => words.some((w) => n.includes(w.toLowerCase())));
}

// prefix: "f"(제품 올리기) 또는 "c"(확인하기). 버튼은 B 방식이고 이름이 있으면서 단서가 없을 때만 보인다.
function updateClaimBox(prefix) {
  const box = $(prefix + "-claim");
  const form = box.closest("form");
  const chips = box.querySelector(".claim-chips");
  if (!chips.children.length) {
    chips.innerHTML = Object.keys(EFFECT_VARS).map((e) =>
      `<label class="radio"><input type="checkbox" name="claimed_effects" value="${e}"> <span>${e}</span></label>`).join("");
  }
  const name = form.elements.name.value.trim();
  box.hidden = !(testMode.effect === "B" && name && !nameHasHint(name));
}
// 숨겨진 버튼은 보내지 않는다
function pickedClaims(prefix) {
  const box = $(prefix + "-claim");
  return box.hidden ? [] : [...box.querySelectorAll("input:checked")].map((c) => c.value);
}
function setClaims(prefix, list) {
  updateClaimBox(prefix);
  $(prefix + "-claim").querySelectorAll("input").forEach((c) => (c.checked = (list || []).includes(c.value)));
}
for (const prefix of ["f", "c"]) {
  const form = $(prefix + "-claim").closest("form");
  form.elements.name.addEventListener("input", () => updateClaimBox(prefix));
}

// ---- 성분이 하는 일: 효능 비율을 위 3개 + 기타로 ----
function topShares(shares) {
  const top = shares.slice(0, 3).map((s) => [s.name, s.pct]);
  const rest = shares.slice(3).reduce((sum, s) => sum + s.pct, 0);
  return rest ? [...top, ["기타", rest]] : top;
}
const shareColor = (e) => (e === "기타" ? "#D8DCE3" : effectColor(e));

// 여러 색이 층으로 쌓인 병. 목록 순서(많은 효능부터) = 위에서부터 층 순서. 남은 양과 상관없이 가득 채운다.
function layeredBottleSVG(category, container, shares, height = 92) {
  const s = BOTTLE_SHAPES[shapeKey(category, container)] || BOTTLE_SHAPES["세럼"];
  const id = `lclip${++bottleSeq}`;
  let y = s.bottom, rects = "";
  for (const [e, v] of [...topShares(shares)].reverse()) {
    const h = (s.bottom - s.top) * v / 100;
    y -= h;
    rects += `<rect x="0" y="${y}" width="60" height="${h + 0.3}" style="fill:${shareColor(e)}" clip-path="url(#${id})"/>`;
  }
  const line = 'stroke="#9AA1AB" stroke-width="1.5"';
  const parts = s.parts.map((d) => `<path d="${d}" fill="#E6E9EE" ${line}/>`).join("");
  return `<svg viewBox="0 30 60 90" width="${height * 60 / 90}" height="${height}" aria-hidden="true">
    <clipPath id="${id}"><path d="${s.body}"/></clipPath>${parts}
    <path d="${s.body}" fill="#fff"/>${rects}${s.inner}<path d="${s.body}" fill="none" ${line}/></svg>`;
}
function sizedBottle(p, height) {
  return bottleSVG(shapeKey(p.category, p.container), effectColor(p.main_effect), p.remaining ?? 100)
    .replace('width="60" height="90"', `width="${height * 60 / 90}" height="${height}"`);
}
function shareLegend(shares) {
  return `<ul class="share-legend">${topShares(shares).map(([e, v]) =>
    `<li><i style="background:${shareColor(e)}"></i>${esc(e)} <b>${v}%</b></li>`).join("")}</ul>`;
}

// 문장 두 개: "흔적을 내세우는 앰플이에요." + 성분과 맞는지
function explainSentences(p) {
  const x = p.explain ?? p; // 확인 결과는 explain 안에, 선반 제품은 바로 들어 있다
  const kind = p.category;
  const top = x.shares[0];
  const pctOf = (e) => (x.shares.find((s) => s.name === e) || { pct: 0 }).pct;
  if (!top) return { lead: "효능을 아는 성분이 없어요.", body: "사전에 없는 성분만 있어서 효능을 정하지 못했어요.", why: "" };
  const ending = (w) => (josa(w, "이/가").endsWith("이") ? "이에요" : "예요"); // 받침에 따라 이에요/예요
  if (x.advertised) {
    const lead = `${josa(x.advertised, "을/를")} 내세우는 ${kind}${ending(kind)}.`;
    // %는 함량이 아니라 '성분이 하는 일' 안의 비율이라는 게 드러나게 쓴다
    const body = top.name === x.advertised
      ? `성분이 하는 일도 ${x.advertised} 쪽이 가장 많아요(${top.pct}%).`
      : `성분이 하는 일은 ${top.name} 쪽이 가장 많고(${top.pct}%), ${x.advertised} 쪽은 ${pctOf(x.advertised)}%예요.`;
    return { lead, body };  // 2026-12-21 사용자 요청: "이름의 ...을 보고 정했어요" 문장은 보여 주지 않는다
  }
  return { lead: `성분으로 보면 ${top.name} ${kind}${ending(kind)}.`,
           body: `성분이 하는 일 중 ${top.name} 쪽이 가장 많아요(${top.pct}%).` };
}

// 제품 상세 윗부분. 방식 1: 병 하나 + 문장, 병을 누르면 색 층 병과 비율. 방식 2: 처음부터 병 두 개 + 문장.
function explainHTML(p) {
  const t = explainSentences(p);
  const text = `<div class="ex-text"><p class="ex-lead">${esc(t.lead)}</p><p class="ex-body">${esc(t.body)}</p>
    ${t.why ? `<p class="muted small">${esc(t.why)}</p>` : ""}</div>`;
  const layered = `<div class="ex-cell">${layeredBottleSVG(p.category, p.container, p.shares, 92)}
    <div><p class="ex-cap">성분이 하는 일</p>${shareLegend(p.shares)}</div></div>`;
  if (testMode.detail === "2") {
    return `<div class="explain">
      <div class="ex-two">
        <div class="ex-cell">${sizedBottle(p, 92)}<div><p class="ex-cap">${p.advertised ? "내세우는 효능" : "주력 효능"}</p>
          <p class="ex-big">${esc(p.main_effect ?? "모름")}</p></div></div>
        ${p.shares.length ? layered : ""}
      </div>${text}</div>`;
  }
  return `<div class="explain">
    <div class="ex-one">
      <button type="button" class="ex-bottle" aria-expanded="false" aria-controls="ex-more" title="성분이 하는 일 보기">${sizedBottle(p, 96)}</button>
      ${text}
    </div>
    ${p.shares.length ? `<p class="muted small ex-tap">병을 누르면 성분이 하는 일을 보여드려요.</p>
    <div id="ex-more" class="ex-more" hidden>${layered}</div>` : ""}
  </div>`;
}
// 방식 1의 병 누르기(제품 상세를 그린 뒤 부른다)
function bindExplain(root) {
  const btn = root.querySelector(".ex-bottle");
  const more = root.querySelector("#ex-more");
  if (!btn || !more) return;
  btn.addEventListener("click", () => {
    more.hidden = !more.hidden;
    btn.setAttribute("aria-expanded", String(!more.hidden));
    root.querySelector(".ex-tap").textContent = more.hidden ? "병을 누르면 성분이 하는 일을 보여드려요." : "병을 다시 누르면 접어요.";
  });
}
