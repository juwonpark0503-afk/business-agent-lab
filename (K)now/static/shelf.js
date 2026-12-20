// 선반 화면과 제품 올리기. app.js의 $, showMsg, currentId를 함께 쓴다.
// 병 그림은 bottles.js(bottleSVG, shapeKey, effectColor).

const CATEGORY_ORDER = ["토너", "세럼", "앰플", "에센스", "크림"];  // 토너는 바르는 순서대로 맨 앞
let shelfProducts = [];
let groupBy = "category"; // 선반의 단: "category"(카테고리별) 또는 "effect"(효능별)
let currentSkin = null;   // 가장 최근 피부 기록 {recorded_on, skin_type} 또는 null
const SKIN_TYPES = ["건성", "복합성", "지성"];

const won = (n) => (n == null ? "" : n.toLocaleString("ko-KR") + "원");
const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// 오류 문장은 화면 아래(#msg)에 나오므로, 입력 화면에서는 보이게 스크롤한다
function formError(text) { showMsg(text); $("msg").scrollIntoView({ block: "center" }); }

// 대표 성분 5가지와 하는 일(제품 상세·확인 결과 공통). 기능성 고시 성분에는 '기능성' 표시
function keyIngredientsHTML(list) {
  if (!list || !list.length) return "";
  return `<h4 class="key-title">대표 성분</h4>
    <ul class="key-ings">${list.map((k) => `<li><span class="key-name">${esc(k.name)}${k.claimed ? ' <span class="mark">기능성</span>' : ""}</span>
      <span class="key-role">${esc(k.role)}</span></li>`).join("")}</ul>`;
}

function showView(name) {
  for (const v of ["shelf", "add", "check", "ledger"]) $("view-" + v).hidden = v !== name;
}

// ---- 선반 ----
async function loadShelf() {
  if (!currentId) return;
  const owner = shelfOwnerId(); // app.js: 친구 선반을 보는 중이면 친구 id
  const [products, skin] = await Promise.all([
    fetch(`/api/profiles/${owner}/products`).then((r) => r.json()),
    fetch(`/api/profiles/${owner}/skin`).then((r) => r.json()),
  ]);
  if (owner !== shelfOwnerId()) return; // 기다리는 사이 다른 선반으로 바꿨으면 버린다
  shelfProducts = products;
  currentSkin = skin;
  renderFriendBar();
  renderSkinLine(false);
  renderShelf();
  if (viewingId) { $("revisits").hidden = $("thinking").hidden = $("needs").hidden = true; return; } // 친구 선반에는 내 목록을 띄우지 않는다
  loadRevisits(); // check.js: 선반 위쪽의 '다시 볼 때가 된 제품'
  loadNeeds();
}

// 지금 필요한 제품(빈칸 찾기). 빈칸은 크게, 오늘 피부 상태에 쓸 제품은 이름으로 알려 준다.
// 사라고 부추기지 않도록 기본(수분, 보습·장벽)은 빠졌을 때만 말한다.
async function loadNeeds() {
  const box = $("needs");
  if (!shelfProducts.length) { box.hidden = true; return; }
  const list = await (await fetch(`/api/profiles/${currentId}/needs`)).json();
  if (viewingId) return;
  const more = (names) => names.length > 2 ? `${names.slice(0, 2).join(", ")} 외 ${names.length - 2}개` : names.join(", ");
  const lines = [];
  const missingBase = list.filter((n) => n.kind === "base" && !n.have.length);
  for (const n of missingBase) {
    lines.push(`<p class="need-gap">지금 쓸 수 있는 <b>${esc(n.label)}</b> 제품이 없어요.</p>`);
  }
  if (!missingBase.length) lines.push(`<p class="muted">기본(수분, 보습·장벽)은 다 있어요.</p>`);
  for (const n of list.filter((x) => x.kind === "condition")) {
    lines.push(n.have.length
      ? `<p>오늘 ${esc(n.condition)}엔 <b>${esc(more(n.have))}</b></p>`
      : `<p class="need-gap">오늘 ${esc(n.condition)}에 쓸 <b>${esc(n.label)}</b> 제품이 없어요.</p>`);
  }
  const gap = lines.some((l) => l.includes("need-gap"));
  box.innerHTML = `<h3>지금 필요한 제품</h3>${lines.join("")}`
    + (gap ? `<button class="small link" data-need-check>확인하기에서 찾아보기</button>` : "");
  box.hidden = false;
}
$("needs").addEventListener("click", (e) => {
  if (e.target.closest("[data-need-check]")) document.querySelector('.tabs [data-view="check"]').click();
});

// 친구 선반을 보는 중이면 맨 위에 "보기만 할 수 있어요"와 돌아가는 버튼
function renderFriendBar() {
  const bar = $("friend-bar");
  bar.hidden = !viewingId;
  if (!viewingId) return;
  const name = profiles.find((x) => x.id === viewingId)?.name ?? "";
  bar.innerHTML = `<span>${esc(name)}의 선반을 보고 있어요. 보기만 할 수 있어요.</span>
    <button class="small" data-back-mine>내 선반으로</button>`;
}
$("friend-bar").addEventListener("click", (e) => { if (e.target.closest("[data-back-mine]")) backToMine(); });

function renderShelf() {
  const empty = shelfProducts.length === 0;
  $("shelf-empty").hidden = !empty;
  $("add-product").hidden = empty || !!viewingId; // 친구 선반에는 올릴 수 없다
  $("first-product").hidden = !!viewingId;
  $("shelf-group").hidden = empty;
  if (empty) { $("shelf").innerHTML = ""; return; }

  // 단 나누기: 카테고리별이면 카테고리 순서, 효능별이면 효능 순서(효능을 모르면 맨 뒤)
  const groups = new Map();
  const order = groupBy === "category" ? CATEGORY_ORDER : [...Object.keys(EFFECT_VARS), null];
  for (const key of order) groups.set(key, []);
  for (const p of shelfProducts) {
    const key = groupBy === "category" ? p.category : p.main_effect;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(p);
  }
  $("shelf").innerHTML = [...groups].filter(([, list]) => list.length).map(([key, list]) => `
    <div class="shelf-label">${esc(key ?? "효능 모름")}</div>
    <div class="shelf-row">${list.map(bottleButton).join("")}</div>
    <div class="shelf-line"></div>`).join("");
}

function bottleButton(p) {
  // 지금 피부와 안 맞으면(휴면) 흐리게, 잠자는 제품이면 먼지 선. 흐린 병은 이름 없이 상세에 이유만(2026-12-19 사용자 결정)
  const svg = bottleSVG(shapeKey(p.category, p.container), effectColor(p.main_effect), p.remaining,
    { frosted: p.dormant, dusty: p.asleep, rest: p.rest?.length > 0 });
  const state = [p.rest?.length ? "오늘은 쉬어 가요" : "", p.dormant ? "지금 피부엔 안 맞음" : "", p.asleep ? "잠자는 제품" : ""].filter(Boolean).join(", ");
  // 사용 기한이 3개월 이내면 병 아래에 남은 날짜를 적는다
  const soon = p.expiry_soon ? `<span class="soon">${p.days_left < 0 ? "기한 지남" : p.days_left + "일 남음"}</span>` : "";
  return `<button class="bottle-btn" data-id="${p.id}" aria-label="${esc((p.brand ? p.brand + " " : "") + p.name)}, ${esc(p.main_effect ?? "효능 모름")}${state ? ", " + state : ""}">
    ${svg}<span class="bottle-text">${p.brand ? `<span class="bottle-brand">${esc(p.brand)}</span>` : ""}<span class="bottle-name">${esc(p.name)}</span>${soon}</span></button>`;
}

$("shelf").addEventListener("click", (e) => {
  const btn = e.target.closest(".bottle-btn");
  if (btn) openSheet(shelfProducts.find((p) => String(p.id) === btn.dataset.id));
});
// 2026-12-21: 프로필 메뉴의 시험 스위치도 class "seg"라 id로 찾는다(전에는 효능별 버튼이 안 눌렸음)
$("shelf-group").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-group]");
  if (!btn) return;
  groupBy = btn.dataset.group;
  document.querySelectorAll("#shelf-group button").forEach((b) => b.classList.toggle("on", b === btn));
  renderShelf();
});

// ---- 지금 피부(선반 맨 위 한 줄) ----
// 피부 타입(기름 정도) 하나 + 지금 피부 상태(있을 때만, 여러 개)와 정도(2026-12-16 사용자 결정).
// choosing=true이면 고르는 판을 펼친다. 고른 값은 skinDraft에 모았다가 '저장하기'로 보낸다.
const SKIN_CONDITIONS = ["붉고 화끈거림", "따갑고 건조함", "트러블"];
const CONDITION_LEVELS = ["조금", "보통", "심함"];
let skinDraft = null; // {skin_type, conditions: {상태: 정도}}

function conditionText(conditions) {
  return Object.entries(conditions || {}).map(([k, v]) => `${k}(${v})`).join(", ");
}
function renderSkinLine(choosing) {
  const line = $("skin-line");
  line.hidden = shelfProducts.length === 0;
  line.classList.toggle("choosing", !!choosing);
  if (choosing) {
    const d = skinDraft;
    const seg = (attrs, label, on) => `<button class="small${on ? " on" : ""}" ${attrs}>${label}</button>`;
    line.innerHTML = `
      <div class="skin-row"><span class="skin-k">피부 타입</span><span class="seg">${SKIN_TYPES.map((t) =>
        seg(`data-type="${t}"`, t, d.skin_type === t)).join("")}</span></div>
      <p class="muted small skin-help">지금 피부 상태 (있을 때만 고르세요)</p>
      ${SKIN_CONDITIONS.map((c) => `<div class="skin-row"><span class="skin-k">${c}</span><span class="seg">${
        ["없음", ...CONDITION_LEVELS].map((lv) => seg(`data-cond="${c}" data-level="${lv}"`, lv,
          (d.conditions[c] ?? "없음") === lv)).join("")}</span></div>`).join("")}
      <div class="skin-row skin-actions"><button class="small link" data-skin-cancel>취소</button>
        <button class="small" data-skin-save ${d.skin_type ? "" : "disabled"}>저장하기</button></div>`;
  } else if (currentSkin) {
    const [, m, d] = currentSkin.recorded_on.split("-").map(Number);
    const cond = conditionText(currentSkin.conditions);
    const rested = shelfProducts.filter((p) => p.rest?.length).length;
    line.innerHTML = `<span>${viewingId ? "친구 피부" : "지금 피부"}: <strong>${esc(currentSkin.skin_type)}</strong>${cond ? ` · ${esc(cond)}` : ""} · ${m}월 ${d}일 기록</span>
      ${viewingId ? "" : '<button class="small link" data-skin-open>바꾸기</button>'}
      ${rested ? `<span class="skin-note"><span class="x-mark">✕</span> 표시한 ${rested}개는 지금 피부엔 쉬어 가요. 병을 누르면 이유가 나와요.</span>` : ""}
      ${(currentSkin.tips ?? []).map((t) => `<span class="skin-note">${esc(t)}</span>`).join("")}`;
  } else if (viewingId) {
    line.hidden = true; // 친구가 피부를 기록하지 않았으면 줄을 숨긴다
  } else {
    line.innerHTML = `<span class="muted">지금 피부를 기록하면 오늘 쉬어 가면 좋을 제품에 ✕를 그려 드려요.</span>
      <button class="small link" data-skin-open>기록하기</button>`;
  }
}

$("skin-line").addEventListener("click", async (e) => {
  if (e.target.closest("[data-skin-open]")) {
    skinDraft = { skin_type: currentSkin?.skin_type ?? null, conditions: { ...(currentSkin?.conditions ?? {}) } };
    return renderSkinLine(true);
  }
  if (e.target.closest("[data-skin-cancel]")) return renderSkinLine(false);
  const type = e.target.closest("[data-type]");
  if (type) { skinDraft.skin_type = type.dataset.type; return renderSkinLine(true); }
  const cond = e.target.closest("[data-cond]");
  if (cond) {
    if (cond.dataset.level === "없음") delete skinDraft.conditions[cond.dataset.cond];
    else skinDraft.conditions[cond.dataset.cond] = cond.dataset.level;
    return renderSkinLine(true);
  }
  if (!e.target.closest("[data-skin-save]")) return;
  const res = await fetch(`/api/profiles/${currentId}/skin`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(skinDraft),
  });
  if (!res.ok) { showMsg("피부 기록을 저장하지 못했어요. 다시 눌러 주세요."); return; }
  await loadShelf();
  const n = shelfProducts.filter((p) => p.dormant).length; // 피부 타입과 안 맞는 제품(흐린 병)
  const r = shelfProducts.filter((p) => p.rest?.length).length; // 지금 상태엔 쉬어 가는 제품(✕)
  const parts = [];
  if (n) parts.push(`피부 타입과 안 맞는 ${n}개는 흐리게`);
  if (r) parts.push(`오늘 쉬어 가면 좋을 ${r}개는 ✕로`);
  showMsg(`지금 피부를 저장했어요.` + (parts.length ? ` ${parts.join(", ")} 보여드려요.` : ""));
});

// ---- 제품 상세(아래에서 올라오는 판) ----
function openSheet(p) {
  const row = (label, value) => (value ? `<dt>${label}</dt><dd>${value}</dd>` : "");
  const mine = !viewingId; // 친구 선반이면 보기만: 산 가격은 숨기고, 남은 양 조절·버튼은 없다
  $("sheet").innerHTML = `
    <div class="sheet-head">
      <div><h3 id="sheet-name">${esc(p.name)}</h3><p class="muted small">${esc(p.brand ?? "")}</p></div>
      <button class="small" id="sheet-close">닫기</button>
    </div>
    ${explainHTML(p)}
    ${keyIngredientsHTML(p.key_ingredients)}
    ${(p.rest ?? []).map((t) => `<p class="state-note rest-note"><span class="x-mark">✕</span> ${esc(t)}</p>`).join("")}
    ${p.dormant ? `<p class="state-note">지금 피부(${esc(currentSkin.skin_type)})엔 안 맞는 '${esc(p.skin_label)}' 제품이에요.</p>` : ""}
    ${p.asleep ? `<p class="state-note">잠자는 제품: 6개월 넘게 손대지 않았어요(마지막: ${esc(p.last_touched)}). 쓰고 있다면 남은 양을 저장해 주세요.</p>` : ""}
    <dl class="facts">
      ${row("카테고리", esc(p.category + (p.container ? " · " + p.container : "")))}
      ${row("쓰는 시기", esc([p.skin_label, p.season_label, p.time_label].filter(Boolean).join(" · ")))}
      ${row("상황", esc(p.situations.join(", ")))}
      ${row("피할 때", p.avoid.length ? esc(p.avoid.join(", ")) + "는 피하세요" : "")}
      ${row("자극 주의", p.irritants.length ? `<span class="mark">자극</span> ${esc(p.irritants.join(", "))} <span class="muted small">(1%보다 많이 들어 있을 수 있어요)</span>` : "")}
      ${mine ? row("산 가격", won(p.price)) : ""}
      ${row("용량", esc(p.volume ?? ""))}
      ${row("개봉일", p.opened_on ? esc(p.opened_on) : "안 뜯음")}
      ${row("사용 기한", esc(p.expires_on ?? ""))}
      ${row("개봉 후", p.after_open ? `${p.pao_months}개월 → ${esc(p.after_open)}` : (p.pao_months ? `${p.pao_months}개월` : ""))}
      ${row("이 날까지", p.use_by ? `<strong>${esc(p.use_by)}</strong> (${p.days_left < 0 ? "지남" : p.days_left + "일 남음"})` : "")}
      ${row("예상 소진일", p.empty_on ? esc(p.empty_on) : '<span class="muted">모름 · 개봉일과 남은 양을 넣으면 계산해요</span>')}
    </dl>
    ${p.use_by || !mine ? "" : '<p class="muted small">사용 기한이나 개봉일을 넣으면 언제까지 써야 하는지 알려드려요.</p>'}
    ${mine ? "" : `<p>남은 양 <strong>${p.remaining}%</strong>${p.remaining_estimated ? ' <span class="muted small">(추정)</span>' : ""}</p>
      <p class="muted small">친구의 선반이라 보기만 할 수 있어요.</p>`}
    ${mine ? `<label class="remaining">남은 양 <strong id="sheet-pct">${p.remaining}%</strong>
      <span class="muted small">${p.remaining_estimated ? "(개봉일과 기한으로 추정한 값이에요)" : ""}</span>
      <input type="range" id="sheet-range" min="0" max="100" step="5" value="${p.remaining}">
    </label>
    <div class="actions">
      <button class="small" id="sheet-used">다 썼어요</button>
      <button class="small" id="sheet-edit">정보 고치기</button>
      <button class="small" id="sheet-delete">잘못 올렸어요</button>
      <button id="sheet-save">남은 양 저장하기</button>
    </div>` : ""}`;
  $("sheet").hidden = $("sheet-back").hidden = false;
  bindExplain($("sheet")); // effects.js: 방식 1의 병 누르기
  $("sheet-close").addEventListener("click", closeSheet);
  if (!mine) return;
  $("sheet-range").addEventListener("input", (e) => ($("sheet-pct").textContent = e.target.value + "%"));
  $("sheet-edit").addEventListener("click", () => { closeSheet(); openEdit(p.id); });
  $("sheet-save").addEventListener("click", async () => {
    const res = await fetch(`/api/products/${p.id}/remaining`, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pct: Number($("sheet-range").value) }),
    });
    if (!res.ok) { showMsg((await res.json()).detail); return; }
    closeSheet();
    showMsg(`"${p.name}"의 남은 양을 저장했어요.`);
    loadShelf();
  });
  // 다 썼어요: 장부에 '비움'으로 적고 선반에서 내린다
  $("sheet-used").addEventListener("click", async () => {
    if (!confirm(`"${p.name}"을 다 쓴 것으로 장부에 적고 선반에서 내릴까요?`)) return;
    const res = await fetch(`/api/products/${p.id}/used-up`, { method: "POST" });
    if (!res.ok) { showMsg((await res.json()).detail); return; }
    closeSheet();
    showMsg(`"${p.name}"을 장부에 비움으로 적고 선반에서 내렸어요.`);
    loadShelf();
  });
  // 잘못 올렸어요: 장부에 남기지 않고 지운다(올릴 때 적힌 들임도 지운다)
  $("sheet-delete").addEventListener("click", async () => {
    if (!confirm(`"${p.name}"을 지울까요? 장부에도 남지 않아요. 다 쓴 제품이면 '다 썼어요'를 눌러 주세요.`)) return;
    const res = await fetch(`/api/products/${p.id}`, { method: "DELETE" });
    if (!res.ok) { showMsg((await res.json()).detail); return; }
    closeSheet();
    showMsg(`"${p.name}"을 지웠어요.`);
    loadShelf();
  });
}
function closeSheet() { $("sheet").hidden = $("sheet-back").hidden = true; }
$("sheet-back").addEventListener("click", closeSheet);
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });

// ---- 제품 올리기 ----
const form = $("add-form");
let remainingTouched = false; // 남은 양을 직접 움직였는지. 안 움직이면 추정(올릴 때)이나 원래 값(고칠 때)을 쓴다.
let editingId = null;         // 고치는 중인 제품 id. null이면 새로 올리기

function openAdd() {
  form.reset();
  editingId = null;
  remainingTouched = false;
  $("add-title").textContent = "제품 올리기";
  $("add-submit").textContent = "선반에 올리기";
  $("f-remaining-text").textContent = "정하지 않으면 개봉일과 기한으로 추정해요";
  updateUseBy();
  $("f-preview").textContent = "";
  $("f-conc").innerHTML = "";
  $("f-container-wrap").hidden = true;
  setClaims("f", []); // effects.js: 내세우는 효능 버튼(B 방식)
  document.querySelectorAll('.use-group input + span').forEach((s) => (s.dataset.rec = ""));
  showUseReasons(null);
  showView("add");
  showMsg("");
  window.scrollTo(0, 0);
}
// 정보 고치기: 올리기 화면을 원래 값으로 채워서 연다
async function openEdit(id) {
  const p = await (await fetch(`/api/products/${id}`)).json();
  openAdd();
  editingId = id;
  $("add-title").textContent = "정보 고치기";
  $("add-submit").textContent = "고친 내용 저장하기";
  for (const k of ["category", "name", "brand", "volume", "opened_on", "expires_on", "raw_ingredients"]) form.elements[k].value = p[k] ?? "";
  form.elements.price.value = withCommas(p.price);
  form.elements.pao_months.value = p.pao_months ?? "";
  if (p.container) form.elements.container.value = p.container;
  $("f-container-wrap").hidden = p.category !== "크림";
  setClaims("f", p.claimed_effects);
  for (const k of ["skin_use", "season", "time_of_day"]) {
    const r = form.querySelector(`input[name="${k}"][value="${p[k]}"]`);
    if (r) r.checked = true;
  }
  form.querySelectorAll('input[name="situations"]').forEach((c) => (c.checked = p.situations.includes(c.value)));
  form.querySelectorAll('input[name="avoid"]').forEach((c) => (c.checked = p.avoid.includes(c.value)));
  if (p.remaining_pct != null) { form.elements.remaining.value = p.remaining_pct; $("f-remaining-text").textContent = p.remaining_pct + "%"; }
  else $("f-remaining-text").textContent = "지금은 개봉일과 기한으로 추정하고 있어요. 움직이면 그 값으로 정해요";
  for (const c of p.concentrations) {
    $("f-conc-add").click();
    const row = $("f-conc").lastElementChild;
    row.querySelector(".conc-name").value = c.ingredient;
    row.querySelector(".conc-pct").value = c.percent;
  }
  if (p.concentrations.length) form.querySelector("details").open = true;
  updateUseBy();
  previewIngredients(false); // 추천 표시만 붙이고, 이미 고른 쓰는 시기는 바꾸지 않는다
}

$("first-product").addEventListener("click", openAdd);
$("add-product").addEventListener("click", openAdd);
$("add-cancel").addEventListener("click", () => { showView("shelf"); showMsg(""); });

// 크림만 용기 모양(단지/튜브)을 고른다
$("f-category").addEventListener("change", (e) => ($("f-container-wrap").hidden = e.target.value !== "크림"));

$("f-remaining").addEventListener("input", (e) => {
  remainingTouched = true;
  $("f-remaining-text").textContent = e.target.value + "%";
});

// 전성분을 붙여넣으면 잠시 뒤 읽어서 주력 효능과 쓰는 시기 추천을 보여준다
let previewTimer;
$("f-ingredients").addEventListener("input", () => {
  clearTimeout(previewTimer);
  previewTimer = setTimeout(previewIngredients, 500);
});
// 제품명과 내세우는 효능 버튼도 주력 효능을 바꾸므로 다시 읽는다(전성분이 있을 때만)
for (const el of [form.elements.name, $("f-claim")]) {
  el.addEventListener(el === form.elements.name ? "input" : "change", () => {
    if (!$("f-ingredients").value.trim()) return;
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => previewIngredients(editingId === null), 500);
  });
}
async function previewIngredients(pickSeason = true) {
  const text = $("f-ingredients").value;
  if (!text.trim()) { $("f-preview").textContent = ""; showUseReasons(null); return; }
  const res = await fetch("/api/products/preview", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, name: form.elements.name.value, claimed_effects: pickedClaims("f") }),
  });
  const data = await res.json();
  if (!res.ok) { $("f-preview").textContent = data.detail; showUseReasons(null); return; }
  $("f-preview").textContent = `성분 ${data.count}개를 읽었어요` +
    (data.unknown ? ` (사전에 없는 성분 ${data.unknown}개)` : "") +
    ` · 주력 효능: ${data.main_effect ?? "모름"} (${data.why})`;
  // 쓰는 시기 네 가지: 추천한 값을 골라 두고 "추천" 표시를 붙인다. 사용자가 바꿀 수 있다.
  for (const k of ["skin_use", "season", "time_of_day"]) {
    form.querySelectorAll(`input[name="${k}"]`).forEach((r) => {
      r.nextElementSibling.dataset.rec = r.value === data.use[k] ? "추천" : "";
      if (pickSeason && r.value === data.use[k]) r.checked = true;
    });
  }
  form.querySelectorAll('input[name="situations"]').forEach((c) => {
    const rec = data.use.situations.includes(c.value);
    c.nextElementSibling.dataset.rec = rec ? "추천" : "";
    if (pickSeason) c.checked = rec;
  });
  form.querySelectorAll('input[name="avoid"]').forEach((c) => {
    const rec = data.use.avoid.includes(c.value);
    c.nextElementSibling.dataset.rec = rec ? "추천" : "";
    if (pickSeason) c.checked = rec;
  });
  showUseReasons(data.use);
  // 고치는 중이라 이미 고른 값이 추천과 다르면 고른 값이 보이게 펼친다
  if (!pickSeason) $("f-use-pick").open = useDiffers(data.use);
  $("f-known").innerHTML = data.known_names.map((n) => `<option value="${esc(n)}">`).join("");
}

// 쓰는 시기 추천을 문장으로: "피부 상태  피부 상관없이 — 앞쪽에 무거운 유분 성분이 없어서 …"
function showUseReasons(use) {
  $("f-use-empty").hidden = !!use;
  $("f-use-reasons").hidden = !use;
  if (!use) { $("f-use-reasons").innerHTML = ""; $("f-use-pick").open = false; return; }
  const label = (k) => form.querySelector(`input[name="${k}"][value="${use[k]}"]`).nextElementSibling.textContent;
  const rows = [
    ["피부 상태", label("skin_use"), use.reasons.skin_use],
    ["계절", label("season"), use.reasons.season],
    ["하루 중", label("time_of_day"), use.reasons.time_of_day],
    ["상황", use.situations.join(", ") || "따로 없음", use.reasons.situations],
    ["피할 때", use.avoid.length ? use.avoid.join(", ") + "는 피하세요" : "따로 없음", use.reasons.avoid],
  ];
  $("f-use-reasons").innerHTML = rows.map(([k, v, why]) =>
    `<dt>${k}</dt><dd><strong>${esc(v)}</strong><span class="muted small">${esc(why)}</span></dd>`).join("");
}
function useDiffers(use) {
  const f = new FormData(form);
  const same = (k) => f.getAll(k).sort().join(",") === [...use[k]].sort().join(",");
  return ["skin_use", "season", "time_of_day"].some((k) => f.get(k) !== use[k]) || !same("situations") || !same("avoid");
}

$("f-conc-add").addEventListener("click", () => {
  const row = document.createElement("div");
  row.className = "conc-row";
  row.innerHTML = `<input class="conc-name" list="f-known" placeholder="성분 이름" autocomplete="off">
    <input class="conc-pct" inputmode="decimal" placeholder="%"> <button type="button" class="small conc-del">빼기</button>`;
  row.querySelector(".conc-del").addEventListener("click", () => row.remove());
  $("f-conc").appendChild(row);
});

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(form);
  const price = String(f.get("price")).replace(/[^\d]/g, "");
  const concentrations = [...document.querySelectorAll(".conc-row")]
    .map((r) => ({ ingredient: r.querySelector(".conc-name").value.trim(), percent: parseFloat(r.querySelector(".conc-pct").value) }))
    .filter((c) => c.ingredient);
  if (concentrations.some((c) => Number.isNaN(c.percent))) {
    formError("핵심 성분 농도는 숫자로 적어 주세요. 예: 5"); return;
  }
  const body = {
    category: f.get("category"),
    container: f.get("category") === "크림" ? f.get("container") : null,
    name: f.get("name"), brand: f.get("brand"), volume: withMl(f.get("volume")),
    price: price ? Number(price) : null,
    opened_on: f.get("opened_on") || null, expires_on: f.get("expires_on") || null,
    pao_months: f.get("pao_months") ? Number(f.get("pao_months")) : null,
    remaining_pct: remainingTouched ? Number(f.get("remaining")) : null,
    skin_use: f.get("skin_use"), season: f.get("season"), time_of_day: f.get("time_of_day"),
    situations: f.getAll("situations"),
    avoid: f.getAll("avoid"),
    raw_ingredients: f.get("raw_ingredients"),
    concentrations,
    claimed_effects: pickedClaims("f"),
  };
  if (body.pao_months !== null && !Number.isInteger(body.pao_months)) {
    formError("개봉 후 사용기간은 개월 수를 숫자로 적어 주세요. 예: 12"); return;
  }
  const res = await fetch(editingId ? `/api/products/${editingId}` : `/api/profiles/${currentId}/products`, {
    method: editingId ? "PUT" : "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) { formError(typeof data.detail === "string" ? data.detail : "입력한 값을 다시 확인해 주세요."); return; }
  showView("shelf");
  document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === "shelf"));
  showMsg(editingId ? `"${body.name}"의 정보를 고쳤어요.` : `"${body.name}"을 선반에 올렸어요.`);
  loadShelf();
});

// 개봉일·사용 기한·개봉 후 사용기간을 넣으면 "이 날까지 쓰세요"를 바로 보여준다(서버의 deadlines()와 같은 규칙)
function addMonths(iso, months) {
  const [y, m, d] = iso.split("-").map(Number);
  const last = new Date(y, m - 1 + months + 1, 0).getDate(); // 그 달의 마지막 날
  const t = new Date(y, m - 1 + months, Math.min(d, last));
  return `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, "0")}-${String(t.getDate()).padStart(2, "0")}`;
}
function updateUseBy() {
  const opened = $("f-opened").value, expires = $("f-expires").value, pao = parseInt($("f-pao").value, 10);
  const afterOpen = opened && pao > 0 ? addMonths(opened, pao) : null;
  const dates = [expires, afterOpen].filter(Boolean).sort();
  if (!dates.length) {
    $("f-useby").textContent = opened ? "" : "아직 안 뜯었다면 사용 기한만 넣어 두세요.";
    return;
  }
  const why = dates[0] === afterOpen ? `개봉 후 ${pao}개월` : "용기에 적힌 사용 기한";
  $("f-useby").innerHTML = `이 날까지 쓰세요: <strong>${dates[0]}</strong> <span class="muted">(${why})</span>`;
}
for (const id of ["f-opened", "f-expires", "f-pao"]) $(id).addEventListener("input", updateUseBy);

// '예민할 때 쓰기'와 '예민할 때는 피하기'는 함께 고를 수 없다: 하나를 고르면 다른 하나를 끈다
form.addEventListener("change", (e) => {
  const t = e.target;
  if (!t.checked || !["situations", "avoid"].includes(t.name)) return;
  const other = t.name === "situations" ? "avoid" : "situations";
  const o = form.querySelector(`input[name="${other}"][value="${t.value}"]`);
  if (o) o.checked = false;
});
