// 화면 전환(선반/확인하기/장부)과 프로필 선택. 프레임워크 없이 바닐라 JS.
const $ = (id) => document.getElementById(id);
// 지금 보고 있는 프로필. 목록은 서버에서, 마지막 선택은 브라우저(localStorage)에 기억한다.
let profiles = [];
let currentId = null;
// 친구 선반을 보는 중이면 그 프로필 id(읽기 전용). null이면 내 선반. 확인하기·장부는 언제나 내 프로필(currentId)로 한다.
let viewingId = null;
const shelfOwnerId = () => viewingId ?? currentId;
const menu = $("profile-menu");

function showMsg(text) { $("msg").textContent = text; }

// ---- 입력 칸 도우미(제품 올리기·확인하기 공통) ----
// 가격: 숫자만 남기고 천 단위 쉼표를 붙인다. 예: "32000" -> "32,000"
const withCommas = (v) => {
  const digits = String(v ?? "").replace(/[^\d]/g, "");
  return digits ? Number(digits).toLocaleString("ko-KR") : "";
};
// 용량: 숫자만 적으면 ml를 붙인다. "30g"처럼 단위를 적으면 그대로(서버도 같은 규칙)
const withMl = (v) => {
  const t = String(v ?? "").replace(/\s/g, "");
  return /^\d+(\.\d+)?$/.test(t) ? t + "ml" : t;
};
// 가격 칸은 입력하는 동안 바로 쉼표를 붙인다. 쉼표가 늘어도 커서가 같은 숫자 뒤에 있게 한다.
document.addEventListener("input", (e) => {
  const el = e.target;
  if (el.tagName !== "INPUT" || el.name !== "price") return;
  const digitsBefore = el.value.slice(0, el.selectionStart).replace(/[^\d]/g, "").length;
  el.value = withCommas(el.value);
  let pos = 0;
  for (let seen = 0; pos < el.value.length && seen < digitsBefore; pos++) if (/\d/.test(el.value[pos])) seen++;
  el.setSelectionRange(pos, pos);
});
// 더블·트리플 기획: 낸 돈과 '몇 개짜리'를 받아 1개 값으로 저장한다(선반·장부·확인 결과가 모두 1개 기준이 되게).
const unitPrice = (form) => {
  const n = Number(String(form.elements.price.value).replace(/[^\d]/g, ""));
  const pack = Number(form.elements.pack?.value || 1);
  return n ? Math.round(n / pack) : null;
};
// 기획이면 칸 아래에 "2개 기획 38,000원 → 1개 19,000원으로 저장해요"를 보여 준다
const showPackNote = (form) => {
  const note = form.querySelector(".pack-note");
  if (!note) return;
  const n = Number(String(form.elements.price.value).replace(/[^\d]/g, ""));
  const pack = Number(form.elements.pack.value || 1);
  note.hidden = !(n && pack > 1);
  if (!note.hidden) note.textContent = `${pack}개 기획 ${n.toLocaleString("ko-KR")}원 → 1개 ${Math.round(n / pack).toLocaleString("ko-KR")}원으로 저장해요.`;
};
document.addEventListener("input", (e) => { if (e.target.name === "price" && e.target.form) showPackNote(e.target.form); });
document.addEventListener("change", (e) => { if (e.target.name === "pack" && e.target.form) showPackNote(e.target.form); });
// 용량 칸은 다 적고 다른 칸으로 넘어가면 ml를 붙인다
document.addEventListener("change", (e) => {
  if (e.target.tagName === "INPUT" && e.target.name === "volume") e.target.value = withMl(e.target.value);
});

// 하단 메뉴: 눌린 화면만 보이게 한다.
document.querySelectorAll(".tabs button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === btn));
    for (const v of ["shelf", "add", "check", "ledger"]) $("view-" + v).hidden = v !== btn.dataset.view;
    if (btn.dataset.view === "ledger") loadLedger(); // static/ledger.js
    showMsg("");
  });
});

function openMenu(open) {
  menu.hidden = !open;
  $("profile-toggle").setAttribute("aria-expanded", String(open));
}
$("profile-toggle").addEventListener("click", (e) => { e.stopPropagation(); openMenu(menu.hidden); });
document.addEventListener("click", (e) => { if (!menu.contains(e.target)) openMenu(false); });

function selectProfile(id) {
  const p = profiles.find((x) => String(x.id) === String(id)) ?? profiles[0];
  currentId = p.id;
  viewingId = null;
  localStorage.setItem("profileId", p.id);
  $("profile-toggle").textContent = p.name + "의 선반 ▾";
  $("shelf-title").textContent = p.name + "의 선반";
  loadShelf(); // static/shelf.js
  if (!$("view-ledger").hidden) loadLedger();
  $("profile-list").innerHTML = profiles.map((x) =>
    `<button class="menu-item${x.id === p.id ? " current" : ""}" data-id="${x.id}">${x.id === p.id ? "✓ " : ""}${x.name}</button>`
  ).join("");
  // 다른 프로필은 '선반 보기'(읽기 전용)로도 고를 수 있다
  const others = profiles.filter((x) => x.id !== p.id);
  $("friend-list").innerHTML = others.length
    ? `<hr><p class="menu-title">친구 선반 보기</p>` + others.map((x) =>
      `<button class="menu-item" data-view-id="${x.id}">${x.name}의 선반 보기</button>`).join("")
    : "";
}
$("friend-list").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-view-id]");
  if (!btn) return;
  openMenu(false);
  viewFriend(Number(btn.dataset.viewId));
});
// 친구 선반 보기: 선반 화면으로 가서 그 프로필의 선반을 읽기 전용으로 그린다
function viewFriend(id) {
  viewingId = id;
  const name = profiles.find((x) => x.id === id)?.name ?? "";
  $("shelf-title").textContent = name + "의 선반";
  document.querySelector('.tabs [data-view="shelf"]').click();
  loadShelf(); // static/shelf.js
}
function backToMine() {
  viewingId = null;
  $("shelf-title").textContent = profiles.find((x) => x.id === currentId)?.name + "의 선반";
  loadShelf();
}
$("profile-list").addEventListener("click", (e) => {
  const btn = e.target.closest("button[data-id]");
  if (!btn) return;
  selectProfile(btn.dataset.id);
  openMenu(false);
  showMsg("");
});

async function loadProfiles(selectId) {
  profiles = await (await fetch("/api/profiles")).json();
  if (profiles.length === 0) { $("profile-toggle").textContent = "프로필 없음 ▾"; return; }
  selectProfile(selectId ?? localStorage.getItem("profileId"));
}

async function addProfile() {
  openMenu(false);
  const name = prompt("프로필 이름을 입력해 주세요 (예: 나, 친구)");
  if (name === null) return;
  const res = await fetch("/api/profiles", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  const data = await res.json();
  if (!res.ok) { showMsg(data.detail); return; }
  showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
  await loadProfiles(data.id);
}
$("profile-add").addEventListener("click", addProfile);

// 내보내기: 서버가 준 JSON을 파일로 내려받는다.
$("export").addEventListener("click", async () => {
  openMenu(false);
  if (!currentId) return;
  const data = await (await fetch(`/api/profiles/${currentId}/export`)).json();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = `know-${data.name}.json`;
  a.click();
  showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
});

// 가져오기: 파일을 읽어 새 프로필로 만든다.
$("import").addEventListener("click", () => { openMenu(false); $("import-file").click(); });
$("import-file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  let body;
  try { body = JSON.parse(await file.text()); }
  catch { showMsg("파일을 읽지 못했어요. 내보내기로 만든 JSON 파일을 선택해 주세요."); return; }
  const res = await fetch("/api/profiles/import", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) { showMsg(data.detail); return; }
  showMsg("");  // 한 일을 다시 알려 주는 문장은 쓰지 않는다(2026-12-21 사용자 요청)
  await loadProfiles(data.id);
});

// 프로필이 하나도 없으면 먼저 만들게 한다.
loadProfiles().then(() => { if (profiles.length === 0) addProfile(); });
