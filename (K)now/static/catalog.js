// 제품 찾기(2026-12-19): 전에 누가 올렸거나 확인한 제품을 이름으로 찾아 입력 칸을 채운다.
// 데이터는 이 앱에 사용자가 넣은 것뿐이다(쇼핑몰에서 긁어오지 않는다). 서버: app/routes/catalog.py
function attachFind(prefix, formEl) {
  const input = $(`${prefix}-find`), list = $(`${prefix}-find-list`), note = $(`${prefix}-find-note`);
  let timer, found = [];

  input.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(search, 250);
  });
  // 검색 칸에서 엔터를 눌러도 폼이 제출되지 않게
  input.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });

  async function search() {
    const q = input.value.trim();
    if (!q) { list.hidden = true; return; }
    found = await (await fetch(`/api/catalog?q=${encodeURIComponent(q)}`)).json();
    list.hidden = false;
    list.innerHTML = found.length
      ? found.map((p, i) => `<li><button type="button" data-i="${i}">
          <span class="muted small">${esc(p.brand ?? "")}</span> ${esc(p.name)}
          <span class="muted small">· ${esc(p.category)}</span></button></li>`).join("")
      : `<li class="muted small">찾는 제품이 없어요. 아래에 직접 입력해 주세요. 한 번 넣으면 다음부터는 찾을 수 있어요.</li>`;
  }

  list.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (!b) return;
    fill(found[Number(b.dataset.i)]);
  });

  function fill(p) {
    const el = formEl.elements;
    el.category.value = p.category;
    el.category.dispatchEvent(new Event("change", { bubbles: true })); // 크림이면 용기 모양 칸을 보인다
    if (p.container) el.container.value = p.container;
    el.name.value = p.name;
    el.brand.value = p.brand ?? "";
    el.volume.value = p.volume ?? "";
    el.raw_ingredients.value = p.raw_ingredients;
    setClaims(prefix, p.claimed_effects); // effects.js
    el.raw_ingredients.dispatchEvent(new Event("input", { bubbles: true })); // 제품 올리기: 전성분 미리 읽기
    list.hidden = true;
    input.value = "";
    note.textContent = `'${p.name}'의 전성분을 채웠어요. 가격과 날짜는 직접 넣어 주세요.`;
  }
}

attachFind("f", form);
attachFind("c", checkForm);
