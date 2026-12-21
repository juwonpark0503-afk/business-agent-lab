// 장바구니 한꺼번에 확인하기(제안서 합격 기준 2). 서버: app/routes/cart.py (기록하지 않고 심사만 한다)
// 제품은 '제품 찾기'(app/routes/catalog.py)로 담는다. 전성분을 하나하나 붙여 넣지 않아도 된다.
// app.js($, currentId), shelf.js(esc, won)를 함께 쓴다.
(() => {
  const box = $("cart"), find = $("cart-find"), list = $("cart-find-list"), itemsEl = $("cart-items");
  const runBtn = $("cart-run"), out = $("cart-result");
  const ADVICE = { No: "빼세요", Know: "차이를 알고 사세요", Now: "사도 돼요", "보류": "전성분을 다시 넣어 주세요" };
  let cart = [], found = [], timer;

  // 하나만 확인하기 ↔ 장바구니
  $("to-cart").addEventListener("click", () => { checkForm.hidden = true; result.hidden = true; box.hidden = false; find.focus(); });
  $("to-single").addEventListener("click", () => { box.hidden = true; checkForm.hidden = false; });

  find.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 250); });
  find.addEventListener("keydown", (e) => { if (e.key === "Enter") e.preventDefault(); });

  async function search() {
    const q = find.value.trim();
    if (!q) { list.hidden = true; return; }
    found = await (await fetch(`/api/catalog?q=${encodeURIComponent(q)}`)).json();
    list.hidden = false;
    list.innerHTML = found.length
      ? found.map((p, i) => `<li><button type="button" data-i="${i}">
          <span class="muted small">${esc(p.brand ?? "")}</span> ${esc(p.name)} <span class="muted small">· ${esc(p.category)}</span></button></li>`).join("")
      : `<li class="muted small">찾는 제품이 없어요. '하나만 확인하기'에서 전성분을 직접 넣어 주세요.</li>`;
  }

  list.addEventListener("click", (e) => {
    const b = e.target.closest("button[data-i]");
    if (!b) return;
    const p = found[Number(b.dataset.i)];
    if (cart.length >= 10) { showMsg("장바구니는 한 번에 10개까지 확인해요."); return; }
    cart.push({ ...p, price: null });
    find.value = ""; list.hidden = true; out.innerHTML = "";
    render();
  });

  function render() {
    itemsEl.innerHTML = cart.map((p, i) => `<li>
        <span class="ci-name"><span class="muted small">${esc(p.brand ?? "")}</span> ${esc(p.name)} <span class="muted small">· ${esc(p.category)}</span></span>
        <input class="ci-price" data-i="${i}" inputmode="numeric" placeholder="가격(원)" value="${p.paid ? p.paid.toLocaleString("ko-KR") : ""}" aria-label="가격">
        <select class="ci-pack" data-i="${i}" aria-label="몇 개짜리">${[1, 2, 3, 4].map((k) => `<option value="${k}"${(p.pack ?? 1) === k ? " selected" : ""}>${k === 1 ? "1개" : k + "개 기획"}</option>`).join("")}</select>
        <button type="button" class="link ci-del" data-i="${i}" aria-label="빼기">빼기</button></li>`).join("");
    runBtn.disabled = cart.length === 0;
    runBtn.textContent = cart.length ? `${cart.length}개 한꺼번에 확인하기` : "장바구니 한꺼번에 확인하기";
  }

  itemsEl.addEventListener("input", (e) => {
    if (!e.target.matches(".ci-price")) return;
    const n = e.target.value.replace(/[^\d]/g, "");
    const it = cart[Number(e.target.dataset.i)];
    it.paid = n ? Number(n) : null;  // 낸 돈. 심사에는 1개 값(낸 돈 ÷ 몇 개짜리)을 보낸다
    it.price = it.paid ? Math.round(it.paid / (it.pack ?? 1)) : null;
    e.target.value = n ? Number(n).toLocaleString("ko-KR") : "";
  });
  itemsEl.addEventListener("change", (e) => {
    if (!e.target.matches(".ci-pack")) return;
    const it = cart[Number(e.target.dataset.i)];
    it.pack = Number(e.target.value);
    it.price = it.paid ? Math.round(it.paid / it.pack) : null;
  });
  itemsEl.addEventListener("click", (e) => {
    const b = e.target.closest(".ci-del");
    if (!b) return;
    cart.splice(Number(b.dataset.i), 1);
    out.innerHTML = "";
    render();
  });

  runBtn.addEventListener("click", async () => {
    const items = cart.map((p) => ({ name: p.name, brand: p.brand ?? "", price: p.price, volume: p.volume ?? "",
      category: p.category, container: p.container ?? null, raw_ingredients: p.raw_ingredients, claimed_effects: p.claimed_effects ?? [] }));
    // 에이전트가 선반 보기 -> 장바구니 심사 순서로 돈다(agent.js). 심사 숫자는 app/routes/cart.py의 review()
    out.innerHTML = `<p class="muted small">에이전트가 선반과 장바구니를 보고 있어요…</p>`;
    let ag;
    try { ag = await runAgent({ type: "cart", cart: items, text: `장바구니에 담은 ${items.length}개 사도 될까?` }); }
    catch (err) { out.innerHTML = ""; showMsg(err.message); return; }
    const d = stepResult(ag, "review_cart");
    if (!d) { out.innerHTML = agentLogHTML(ag); return; }
    const s = d.summary;
    const saved = s.saved ? ` 빼면 ${won(s.saved)}을 아껴요.` : (s.skip ? " 가격을 넣으면 아끼는 돈도 알려 드려요." : "");
    out.innerHTML = `<p class="cart-sum"><b>사도 되는 것 ${s.buy}개 · 뺄 것 ${s.skip}개</b>${s.hold ? ` · 보류 ${s.hold}개` : ""}.${saved}</p>
      ${s.pairs && s.pairs.length ? `<div class="cart-pairs"><h3>장바구니 안에서 겹치는 제품</h3>
        ${s.pairs.map((p) => `<p><b class="v-${p.verdict}">${p.verdict === "No" ? "하나만" : "차이 알기"}</b> ${esc(p.text)}</p>`).join("")}</div>` : ""}
      <ol class="cart-res">${d.items.map((r) => `<li>
        <span class="cr-verdict v-${r.final === "보류" ? "hold" : r.final}">${r.final === "보류" ? "보류" : r.final} · ${ADVICE[r.final]}</span>
        <span class="cr-name">${esc(r.name)}</span>
        <span class="muted small">${esc(r.why ?? "")}</span></li>`).join("")}</ol>
      <p class="muted small">성분 기준 추정치이며 실제 사용감과 효과는 다를 수 있어요. 장바구니 확인은 장부에 남기지 않아요.</p>
      ${agentLogHTML(ag)}`;
  });
})();
