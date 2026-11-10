// 화면 전환(선반/확인하기/장부)과 프로필 선택. 프레임워크 없이 바닐라 JS.
const $ = (id) => document.getElementById(id);
const select = $("profile-select");

function showMsg(text) { $("msg").textContent = text; }

// 하단 메뉴: 눌린 화면만 보이게 한다.
document.querySelectorAll(".tabs button").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("active", b === btn));
    for (const v of ["shelf", "check", "ledger"]) $("view-" + v).hidden = v !== btn.dataset.view;
    showMsg("");
  });
});

async function loadProfiles(selectId) {
  const list = await (await fetch("/api/profiles")).json();
  select.innerHTML = "";
  for (const p of list) select.add(new Option(p.name, p.id));
  if (list.length === 0) return;
  // 마지막에 고른 프로필을 기억한다(브라우저에만 저장).
  const saved = selectId ?? localStorage.getItem("profileId");
  if (saved && list.some((p) => String(p.id) === String(saved))) select.value = saved;
  localStorage.setItem("profileId", select.value);
  $("shelf-title").textContent = select.selectedOptions[0].text + "의 선반";
}

select.addEventListener("change", () => {
  localStorage.setItem("profileId", select.value);
  $("shelf-title").textContent = select.selectedOptions[0].text + "의 선반";
});

async function addProfile() {
  const name = prompt("프로필 이름을 입력해 주세요 (예: 나, 친구)");
  if (name === null) return;
  const res = await fetch("/api/profiles", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name }),
  });
  const data = await res.json();
  if (!res.ok) { showMsg(data.detail); return; }
  showMsg(`"${data.name}" 프로필을 만들었어요.`);
  await loadProfiles(data.id);
}
$("profile-add").addEventListener("click", addProfile);
$("first-product").addEventListener("click", () => showMsg("제품 등록 화면은 다음 단계에서 만들어요."));

// 내보내기: 서버가 준 JSON을 파일로 내려받는다.
$("export").addEventListener("click", async () => {
  if (!select.value) return;
  const data = await (await fetch(`/api/profiles/${select.value}/export`)).json();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  a.download = `know-${data.name}.json`;
  a.click();
  showMsg(`"${data.name}" 선반을 파일로 내보냈어요.`);
});

// 가져오기: 파일을 읽어 새 프로필로 만든다.
$("import").addEventListener("click", () => $("import-file").click());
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
  showMsg(`"${data.name}" 프로필로 가져왔어요.`);
  await loadProfiles(data.id);
});

// 프로필이 하나도 없으면 먼저 만들게 한다.
loadProfiles().then(() => { if (select.options.length === 0) addProfile(); });
