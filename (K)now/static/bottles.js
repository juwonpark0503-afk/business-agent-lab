// 병 그림(인라인 SVG). 선반 화면과 색 비교 화면이 함께 쓴다.
// 병 모양은 카테고리로 정한다: 토너=납작한 사각 병, 세럼=스포이트 병, 앰플=작은 스포이트 병, 에센스=낮고 넓은 병+둥근 뚜껑,
// 크림=단지 또는 튜브.
// 모든 병은 가로 60, 세로 120 좌표로 그리고 바닥(y=116)을 맞춘다. 가장 높은 부품이 y=35쯤이라 화면에는 y=30부터 보여준다.

// body = 액체가 담기는 몸통, parts = 뚜껑·스포이트 등(옅은 회색 + 선), inner = 유리 안에 비치는 것,
// top/bottom = 액체가 찰 수 있는 범위, dust = 먼지 선 [x1, x2, y]

// 둥근 모서리 사각형 경로
const box = (x, y, w, h, r) =>
  `M${x + r} ${y} L${x + w - r} ${y} Q${x + w} ${y} ${x + w} ${y + r} L${x + w} ${y + h - r} Q${x + w} ${y + h} ${x + w - r} ${y + h} ` +
  `L${x + r} ${y + h} Q${x} ${y + h} ${x} ${y + h - r} L${x} ${y + r} Q${x} ${y} ${x + r} ${y} Z`;
// 어깨가 둥근 병 몸통(바닥은 y=116)
const roundBottle = (x1, x2, y, sh) =>
  `M${x1} ${y + sh} Q${x1} ${y} ${x1 + sh} ${y} L${x2 - sh} ${y} Q${x2} ${y} ${x2} ${y + sh} L${x2} 112 Q${x2} 116 ${x2 - 4} 116 ` +
  `L${x1 + 4} 116 Q${x1} 116 ${x1} 112 Z`;
// 고무 스포이트 머리(가운데 x, 아래 y, 높이 h)
const bulb = (cx, y, h) => `M${cx - 4} ${y} L${cx - 4} ${y - h + 4} Q${cx - 4} ${y - h} ${cx} ${y - h} Q${cx + 4} ${y - h} ${cx + 4} ${y - h + 4} L${cx + 4} ${y} Z`;
// 병 안에 비치는 유리 대롱
const pipette = (y1, y2) => `<line x1="30" y1="${y1}" x2="30" y2="${y2}" stroke="#9AA1AB" stroke-width="2" stroke-linecap="round"/>`;

// 사용자가 고른 모양(2026-11-23): 세럼=둥근 어깨 스포이트(몸통 20% 짧게), 앰플=작은 스포이트,
// 에센스=돌림 뚜껑 병, 크림=단지 또는 튜브(제품마다 실제 모양에 맞춰 등록할 때 고름).
// 2026-12-20 사용자 선택: 토너 추가(① 납작한 사각 병 + 작은 뚜껑), 에센스는 토너와 안 겹치게
// 낮고 넓은 병 + 둥근 뚜껑(후보 I, "뚜껑 크기 조금만 줄여")으로 바꿈.
const BOTTLE_SHAPES = {
  "토너": { body: box(16, 48, 28, 68, 5), top: 50, bottom: 116, parts: [box(23, 39, 14, 9, 2)], inner: "", dust: [18, 42, 37] },
  "세럼": { body: roundBottle(18, 42, 70, 10), top: 72, bottom: 116,
    parts: [box(24, 60, 12, 10, 1), bulb(30, 60, 13)], inner: pipette(70, 106), dust: [26, 34, 45] },
  "앰플": { body: roundBottle(20, 40, 82, 8), top: 84, bottom: 116,
    parts: [box(25, 75, 10, 7, 1), bulb(30, 75, 8)], inner: "", dust: [27, 33, 65] },
  "에센스": { body: box(11, 80, 38, 36, 9), top: 83, bottom: 116,
    parts: [box(21, 75, 18, 5, 1), box(19, 63, 22, 12, 6)], inner: "", dust: [20, 40, 61] },
  // 크림 단지: 2026-12-15 사용자 요청으로 몸통을 4 높임
  "크림": { body: "M8 89 L52 89 Q54 89 54 93 L54 106 Q54 116 44 116 L16 116 Q6 116 6 106 L6 93 Q6 89 8 89 Z",
    top: 90, bottom: 116, parts: [box(8, 82, 44, 7, 3)], inner: "", dust: [11, 49, 80] },
  // 크림 중 튜브 제품: 뚜껑이 아래로 가게 세운 날씬한 튜브. 위 끝은 접은 선 하나(2026-12-15 사용자 선택 '4-4')
  "크림:튜브": {
    body: "M16 47 Q16 46 17 46 L43 46 Q44 46 44 47 L44 52 Q44 62 42 82 L40 101 Q39.6 104 37 104 L23 104 Q20.4 104 20 101 L18 82 Q16 62 16 52 Z",
    top: 54, bottom: 104,
    parts: ["M23 104 L37 104 L36.4 114 Q36.2 116 34 116 L26 116 Q23.8 116 23.6 114 Z"],
    inner: '<line x1="16" y1="50.5" x2="44" y2="50.5" stroke="#B8BEC8" stroke-width="0.8"/>', dust: [17, 43, 44] },
};

// 제품의 카테고리와 용기(container)로 어떤 모양을 쓸지 정한다. 용기를 안 골랐으면 카테고리 기본 모양.
function shapeKey(category, container) {
  const key = container ? `${category}:${container}` : category;
  return BOTTLE_SHAPES[key] ? key : category;
}

// 효능 이름 -> 색 변수(static/style.css). 색 값은 CSS 한 곳에서만 관리한다.
const EFFECT_VARS = {
  "수분": "--eff-hydration", "보습·장벽": "--eff-moisture", "미백·톤": "--eff-brightening", "주름": "--eff-wrinkle",
  "탄력": "--eff-firming", "진정": "--eff-soothing", "각질": "--eff-exfoliating",
  "항산화": "--eff-antioxidant", "피지·모공": "--eff-sebum", "트러블": "--eff-trouble", "재생": "--eff-repair",
  "흔적": "--eff-mark",
};
function effectColor(effect) {
  return `var(${EFFECT_VARS[effect] || "--eff-none"})`;
}

let bottleSeq = 0; // clipPath id가 겹치지 않게 붙이는 번호

/**
 * 병 하나의 SVG 문자열을 만든다.
 * category: "세럼" 등 또는 shapeKey()가 돌려준 값("크림:튜브"), color: 액체 색(CSS 값. 보통 effectColor(효능)), fill: 남은 양 0~100
 * opts.outline: 윤곽선만(확인하기의 사려는 제품), opts.frosted: 지금 피부와 안 맞음(흐리게), opts.dusty: 잠자는 제품(먼지 선)
 */
function bottleSVG(category, color, fill = 70, opts = {}) {
  const s = BOTTLE_SHAPES[category] || BOTTLE_SHAPES["세럼"];
  const id = `bclip${++bottleSeq}`;
  const level = Math.max(0, Math.min(100, fill)) / 100;
  // 액체 윗면 높이: 몸통 아래(bottom)에서 남은 양만큼 올라온 곳
  const liquidTop = s.bottom - (s.bottom - s.top) * level;
  const line = 'stroke="#9AA1AB" stroke-width="1.5"';
  const dash = opts.outline ? ' stroke-dasharray="3 3"' : "";
  const out = [];

  out.push(`<clipPath id="${id}"><path d="${s.body}"/></clipPath>`);
  // 뚜껑·스포이트 등: 윤곽선 병이면 점선만, 아니면 옅은 회색에 병과 같은 선(2026-12-15 사용자 요청, 짙은 색은 투박해 보임)
  for (const d of s.parts) {
    out.push(`<path d="${d}" fill="${opts.outline ? "none" : "#E6E9EE"}" ${line}${dash}/>`);
  }
  if (!opts.outline) {
    out.push(`<path d="${s.body}" fill="#fff"/>`);
    // 액체: 몸통 모양으로 잘라서 아래에서부터 채운다
    out.push(`<rect x="0" y="${liquidTop}" width="60" height="${120 - liquidTop}" style="fill:${color}" clip-path="url(#${id})"/>`);
    out.push(s.inner);
  }
  out.push(`<path d="${s.body}" fill="none" ${line}${dash}/>`);
  if (opts.frosted) out.push(`<path d="${s.body}" fill="#F6F7F9" fill-opacity="0.65"/>`);
  // 지금 피부 상태 때문에 오늘은 쉬어 가는 제품: 병 위에 큰 ✕(2026-12-19 사용자 선택). 제품이 나빠서가 아니라 지금 피부와의 궁합
  if (opts.rest) {
    const y1 = Math.min(s.top - 14, 60), y2 = s.bottom - 2;
    out.push(`<path d="M10 ${y1} L50 ${y2} M50 ${y1} L10 ${y2}" stroke="#B3121F" stroke-width="4" stroke-linecap="round"/>`);  // 빨간 ✕(2026-12-21 사용자 요청)
  }
  if (opts.dusty) {
    const [x1, x2, y] = s.dust;
    out.push(`<line x1="${x1}" y1="${y}" x2="${x2}" y2="${y}" stroke="#A8A29A" stroke-width="2" stroke-dasharray="2 2"/>`);
  }
  return `<svg class="bottle" viewBox="0 30 60 90" width="60" height="90" role="img" aria-label="${category}">${out.join("")}</svg>`;
}
