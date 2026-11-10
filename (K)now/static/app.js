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

// 프로필이 하나도 없으면 먼저 만들게 한다.
loadProfiles().then(() => { if (select.options.length === 0) addProfile(); });
