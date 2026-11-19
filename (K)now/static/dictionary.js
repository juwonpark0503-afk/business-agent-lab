// 성분 사전 확인 화면. 항목별 "맞아요" 체크와 메모를 서버에 바로 저장한다.
const $ = (id) => document.getElementById(id);
let items = [];

function esc(s) {
  return String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
}

function updateSummary() {
  const done = items.filter((i) => i.confirmed).length;
  const noted = items.filter((i) => i.review_note).length;
  const unsure = items.filter((i) => i.is_uncertain).length;
  $("summary").textContent = `전체 ${items.length}개 · 확인함 ${done}개 · 메모 ${noted}개 · Claude가 확신 없는 항목 ${unsure}개`;
}

function visible(i) {
  const q = $("search").value.trim().toLowerCase();
  const text = [i.name_ko, i.name_en, ...i.aliases].join(" ").toLowerCase();
  if (q && !text.includes(q)) return false;
  const f = $("filter").value;
  if (f === "uncertain") return i.is_uncertain;
  if (f === "todo") return !i.confirmed;
  if (f === "noted") return !!i.review_note;
  if (f === "pres") return i.is_preservative;
  return true;
}

function render() {
  $("list").innerHTML = items.filter(visible).map((i) => `
    <li data-id="${i.id}">
      <div class="dict-name">
        <strong>${esc(i.name_ko)}</strong>
        ${i.is_uncertain ? '<span class="flag">Claude 확신 없음</span>' : ""}
        ${i.is_preservative ? '<span class="flag">보존제 · 1% 기준선</span>' : ""}
      </div>
      <div class="muted small">${esc(i.name_en)}${i.aliases.length ? " · 다른 표기: " + esc(i.aliases.join(", ")) : ""}</div>
      <div>태그: ${i.tags.length ? esc(i.tags.join(", ")) : '<span class="muted">없음(겹침 계산에만 씀)</span>'}</div>
      <div class="muted small">출처: ${esc(i.source)}</div>
      <div class="review">
        <label><input type="checkbox" class="ok" ${i.confirmed ? "checked" : ""}> 맞아요</label>
        <input type="text" class="note" placeholder="고칠 점 (예: 진정 태그 빼기)" value="${esc(i.review_note)}">
      </div>
    </li>`).join("") || '<li class="muted">해당하는 항목이 없어요.</li>';
}

async function save(li) {
  const item = items.find((i) => String(i.id) === li.dataset.id);
  item.confirmed = li.querySelector(".ok").checked ? 1 : 0;
  item.review_note = li.querySelector(".note").value.trim() || null;
  const res = await fetch(`/api/ingredients/${item.id}/review`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirmed: !!item.confirmed, note: item.review_note ?? "" }),
  });
  if (!res.ok) alert("저장하지 못했어요. 서버가 켜져 있는지 확인하고 다시 시도해 주세요.");
  updateSummary();
}

// 체크는 바로, 메모는 입력을 마치고 칸을 벗어날 때 저장한다.
$("list").addEventListener("change", (e) => {
  const li = e.target.closest("li[data-id]");
  if (li) save(li);
});
$("search").addEventListener("input", render);
$("filter").addEventListener("change", render);

// 전성분 읽기 시험: 사전과 맞춰 보고, 1% 기준선을 점선으로 보여준다.
$("try-run").addEventListener("click", async () => {
  $("try-msg").textContent = "";
  $("try-result").innerHTML = "";
  const res = await fetch("/api/ingredients/analyze", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text: $("try-text").value }),
  });
  const data = await res.json();
  if (!res.ok) { $("try-msg").textContent = data.detail; return; }
  const unknown = data.filter((d) => !d.ingredient_id).length;
  $("try-msg").textContent = `${data.length}개 성분을 읽었어요. 사전에 없는 성분(미분류) ${unknown}개.`;
  let lineDrawn = false;
  $("try-result").innerHTML = data.map((d) => {
    let line = "";
    if (d.below_1pct && !lineDrawn) { lineDrawn = true; line = '<li class="line-1pct">여기부터 1% 이하로 추정</li>'; }
    const match = d.ingredient_id
      ? (d.name_ko !== d.raw_name ? `<span class="muted"> → ${esc(d.name_ko)}</span>` : "")
      : '<span class="flag">미분류</span>';
    return `${line}<li value="${d.position}">${esc(d.raw_name)}${match}</li>`;
  }).join("");
});

(async () => {
  items = await (await fetch("/api/ingredients")).json();
  updateSummary();
  render();
})();
