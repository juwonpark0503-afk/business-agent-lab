// 임시 시안 E(커밋 전 시험): 화면 구성 바꾸기. 검색창 입구, 배너 줄, 효능 꼬리표, 섹션 개수.
(function () {
  const d = document;
  // 1) 맨 위 검색창처럼 생긴 '확인하기' 입구. 누르면 확인하기 탭으로
  const bar = d.createElement("button");
  bar.className = "e-search";
  bar.innerHTML = "<span>사려는 제품, 내 선반이랑 겹칠까?</span><b>확인하기</b>";
  bar.onclick = () => d.querySelector('.tabs [data-view="check"]').click();
  d.querySelector("#view-shelf").prepend(bar);

  // 2) 지금 피부·지금 필요한 제품·다시 볼 제품을 가로로 넘기는 배너 줄로 옮김(id는 그대로라 앱 동작은 같음)
  const banners = d.createElement("div");
  banners.className = "e-banners";
  d.querySelector(".shelf-head").after(banners);
  ["skin-line", "needs", "revisits", "thinking"].forEach((id) => banners.appendChild(d.getElementById(id)));

  // 3) 병 카드에 효능 꼬리표, 섹션 제목에 개수
  const decorate = () => {
    d.querySelectorAll("#shelf .bottle-btn:not([data-e])").forEach((b) => {
      b.dataset.e = "1";
      const eff = (b.getAttribute("aria-label") || "").split(", ")[1];
      if (!eff) return;
      const pill = d.createElement("span");
      pill.className = "e-pill";
      pill.textContent = eff;
      if (typeof effectColor === "function") pill.style.setProperty("--c", effectColor(eff));
      b.querySelector(".bottle-text").appendChild(pill);
    });
    d.querySelectorAll("#shelf .shelf-label:not([data-e])").forEach((l) => {
      l.dataset.e = "1";
      const row = l.nextElementSibling;
      l.insertAdjacentHTML("beforeend", ` <em>${row ? row.children.length : 0}</em>`);
    });
  };
  new MutationObserver(decorate).observe(d.getElementById("shelf"), { childList: true, subtree: true });
  decorate();
})();
