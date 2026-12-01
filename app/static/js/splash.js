// Splash / opening page: the sitting cat from the HUD parade, scaled up into a big
// pixel silhouette next to the "melo" logo.
//   - pixels fly in and snap together on load
//   - tail swishes (two-frame pixel animation), eyes glow, blink and follow the cursor
//   - music notes drift up from the cat; clicking the cat makes it hop and pop hearts
//   - "press start" (or Enter / Space) -> log in, or straight to mode choice if logged in
(function () {
  const { esc } = MELO;

  // sprite 0 of the HUD parade: 18 x 21 sitting cat, tail curling up on the right
  function catCells() {
    const sp = (window.CAT_SPRITES || [])[0];
    const body = [], tailA = [];
    if (!sp) return { w: 18, h: 21, body, tailA, tailB: [] };
    sp.rows.forEach((row, y) => [...row].forEach((c, x) => {
      if (c !== "1") return;
      // the tail is the thin column right of the body, above the base row
      (x >= 14 && y >= 7 && y <= 18 ? tailA : body).push([x, y]);
    }));
    // swish frame: the upper half of the tail leans one pixel further out
    const tailB = tailA.map(([x, y]) => (y <= 11 ? [x + 1, y] : [x, y]));
    return { w: sp.w + 1, h: sp.h, body, tailA, tailB };
  }

  function rects(cells, cls = "") {
    return cells.map(([x, y]) =>
      `<rect class="${cls}" x="${x}" y="${y}" width="1.02" height="1.02"/>`).join("");
  }

  MELO.pages.start = async function (root) {
    const cat = catCells();
    const stars = Array.from({ length: 46 }, () =>
      `<i style="left:${(Math.random() * 100).toFixed(1)}%;top:${(Math.random() * 100).toFixed(1)}%;` +
      `animation-delay:${(Math.random() * 3).toFixed(2)}s;--s:${Math.random() < .25 ? 6 : 4}px"></i>`).join("");
    const letters = [..."melo"].map((ch, i) =>
      `<span style="animation-delay:${0.9 + i * 0.12}s">${ch}</span>`).join("");
    const eq = Array.from({ length: 9 }, (_, i) =>
      `<i style="animation-delay:${(i * 0.13).toFixed(2)}s"></i>`).join("");

    root.innerHTML = `
      <div class="splash">
        <div class="sp-stars">${stars}</div>
        <div class="sp-stage">
          <div class="sp-cat-wrap" id="spCatWrap" title="pet the cat">
            <div class="sp-notes" id="spNotes"></div>
            <svg class="sp-cat" id="spCat" viewBox="-1 -1 ${cat.w + 2} ${cat.h + 2}"
                 shape-rendering="crispEdges" aria-label="melo the cat">
              <g class="sp-body">${rects(cat.body, "px")}</g>
              <g class="sp-tail a">${rects(cat.tailA, "px")}</g>
              <g class="sp-tail b">${rects(cat.tailB)}</g>
              <g class="sp-eyes" id="spEyes">
                <rect x="4" y="5" width="1" height="1"/><rect x="8" y="5" width="1" height="1"/>
              </g>
              <rect class="sp-nose" x="6" y="6.4" width="1" height=".6"/>
            </svg>
            <div class="sp-shadow"></div>
          </div>
          <div class="sp-brand">
            <h1 class="sp-logo" aria-label="melo">${letters}</h1>
            <div class="sp-eq" aria-hidden="true">${eq}</div>
            <p class="sp-tag">tell me the vibe.<br>i'll find the songs.</p>
            <button class="pixel-btn primary sp-enter" id="spEnter">&#9654; press start</button>
            <div class="tiny sp-hint">or press enter</div>
          </div>
        </div>
        <div class="sp-foot tiny">458k songs &middot; 51k artists &middot; 114 genres &middot; one cat</div>
      </div>`;

    // ---- pixels fly in and snap together ----------------------------------
    const pxs = [...root.querySelectorAll(".sp-cat .px")];
    const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!calm) {
      pxs.forEach(r => {
        const a = Math.random() * Math.PI * 2, d = 14 + Math.random() * 18;
        r.style.transform = `translate(${(Math.cos(a) * d).toFixed(1)}px,${(Math.sin(a) * d).toFixed(1)}px)`;
        r.style.opacity = "0";
        r.style.transitionDelay = `${(Math.random() * 0.7).toFixed(2)}s`;
      });
      // timers, not animation frames: frames never fire in a hidden/background tab,
      // which would leave the cat invisible
      const snap = () => pxs.forEach(r => { r.style.transform = ""; r.style.opacity = ""; });
      setTimeout(snap, 40);
      setTimeout(() => pxs.forEach(r => { r.style.transitionDelay = "0s"; snap(); }), 2500);
    }
    setTimeout(() => root.querySelector(".splash")?.classList.add("ready"), calm ? 0 : 1300);

    // ---- eyes follow the cursor (one pixel left / right / up) -------------
    const svg = root.querySelector("#spCat"), eyes = root.querySelector("#spEyes");
    function look(e) {
      const b = svg.getBoundingClientRect();
      const cx = b.left + b.width * 0.35, cy = b.top + b.height * 0.28;
      const dx = Math.abs(e.clientX - cx) < 40 ? 0 : Math.sign(e.clientX - cx);
      const dy = e.clientY < cy - 60 ? -1 : 0;
      eyes.setAttribute("transform", `translate(${dx * 0.6} ${dy * 0.5})`);
    }
    window.addEventListener("mousemove", look);

    // ---- notes drifting up --------------------------------------------------
    const notesBox = root.querySelector("#spNotes");
    const glyphs = ["♪", "♫", "♪", "♬", "♥"];
    const colors = ["var(--pink)", "var(--purple)", "var(--sage)", "var(--gold)", "var(--sky)"];
    function note(burst = false) {
      const n = document.createElement("span");
      n.className = "sp-note" + (burst ? " burst" : "");
      n.textContent = burst ? "♥" : glyphs[Math.floor(Math.random() * glyphs.length)];
      n.style.left = `${(burst ? 20 + Math.random() * 40 : 30 + Math.random() * 40).toFixed(0)}%`;
      n.style.color = burst ? "var(--pink)" : colors[Math.floor(Math.random() * colors.length)];
      n.style.setProperty("--sway", `${(Math.random() * 40 - 20).toFixed(0)}px`);
      n.style.fontSize = `${18 + Math.random() * 16}px`;
      notesBox.appendChild(n);
      setTimeout(() => n.remove(), 3200);
    }
    const noteTimer = calm ? 0 : setInterval(() => note(), 850);

    // ---- pet the cat ---------------------------------------------------------
    const wrap = root.querySelector("#spCatWrap");
    wrap.onclick = () => {
      wrap.classList.remove("hop"); void wrap.offsetWidth; wrap.classList.add("hop");
      for (let i = 0; i < 5; i++) setTimeout(() => note(true), i * 70);
      SFX.pick(); setTimeout(() => SFX.blip(), 120);
    };

    // ---- start ----------------------------------------------------------------
    let left = false;
    function enter() {
      if (left) return; left = true;
      SFX.level();
      root.querySelector(".splash").classList.add("leaving");
      setTimeout(() => { location.hash = MELO.me ? "#/mode" : "#/auth"; }, 420);
    }
    root.querySelector("#spEnter").onclick = enter;
    function onKey(e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); enter(); } }
    window.addEventListener("keydown", onKey);

    // cleanup when the router leaves this page
    MELO.onLeave(() => {
      clearInterval(noteTimer);
      window.removeEventListener("mousemove", look);
      window.removeEventListener("keydown", onKey);
    });
  };
})();
