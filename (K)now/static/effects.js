// 내세우는 효능과 '성분이 하는 일'(2026-12-15). app.js($, menu), shelf.js(esc), bottles.js를 함께 쓴다.
//
// 2026-12-21 사용자 결정: 효능 버튼은 A(제품명과 전성분만으로 정함, 버튼 없음), 제품 상세는 1(병 하나와 문장,
// 병을 누르면 색 층 병과 비율). 시험 스위치와 B·2 방식은 지웠다. 예전에 B로 고른 값(claimed_effects)은 서버에 그대로 남아 쓰인다.

// ---- 받침에 따라 조사 붙이기 ----
function josa(word, pair) {
  const core = String(word).replace(/['")」\s]+$/, "");
  const c = core.charCodeAt(core.length - 1);
  const has = c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 !== 0;
  const [without, withB] = { "와/과": ["와", "과"], "은/는": ["는", "은"], "이/가": ["가", "이"], "을/를": ["를", "을"] }[pair];
  return word + (has ? withB : without);
}

// 내세우는 효능 버튼(B 방식)은 지웠다. 입력 화면은 언제나 빈 목록을 보낸다.
function pickedClaims() { return []; }
function setClaims() {}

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

// 제품 상세 윗부분: 병 하나 + 문장, 병을 누르면 색 층 병과 비율.
function explainHTML(p) {
  const t = explainSentences(p);
  const text = `<div class="ex-text"><p class="ex-lead">${esc(t.lead)}</p><p class="ex-body">${esc(t.body)}</p>
    ${t.why ? `<p class="muted small">${esc(t.why)}</p>` : ""}</div>`;
  const layered = `<div class="ex-cell">${layeredBottleSVG(p.category, p.container, p.shares, 92)}
    <div><p class="ex-cap">성분이 하는 일</p>${shareLegend(p.shares)}</div></div>`;
  return `<div class="explain">
    <div class="ex-one">
      <button type="button" class="ex-bottle" aria-expanded="false" aria-controls="ex-more" title="성분이 하는 일 보기">${sizedBottle(p, 96)}</button>
      ${text}
    </div>
    ${p.shares.length ? `<p class="muted small ex-tap">병을 누르면 성분이 하는 일을 보여드려요.</p>
    <div id="ex-more" class="ex-more" hidden>${layered}</div>` : ""}
  </div>`;
}
// 병 누르기(제품 상세를 그린 뒤 부른다)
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
