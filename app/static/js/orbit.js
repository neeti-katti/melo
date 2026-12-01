// Orbit page: the taste map, shaped like the running cat. The cat's body is the
// UMAP taste-space warped to fill it (coloured by cluster). Hover a spot to find
// a song there; click it to add it to a saved mix. Legend explains the colours.
(function () {
  const { store, session, esc, setCaption } = MELO;

  const CC = ["#E8749B", "#9C86C8", "#7FB08A", "#8EC5D6", "#C9A985",
              "#E8C55A", "#D98CA6", "#B7A0DC", "#A6C8B0", "#6FA3B8"];
  const INK = [46, 42, 59], EAR = [232, 116, 155];
  const hexToRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));

  let gridData = null;
  async function getGrid() { return gridData || (gridData = await (await fetch("/orbit_grid.json")).json()); }


  // ---- shared: paint the cat-shaped taste map onto a canvas ---------------
  function paintCat(canvas, g) {
    const { cells, cat } = g, CW = cat.W, CH = cat.H, mask = cat.mask;
    const ctx = canvas.getContext("2d");
    const img = ctx.createImageData(CW, CH);
    let maxN = 1;
    for (const k in cells) maxN = Math.max(maxN, cells[k].n);
    function put(x, y, rgb, a) { const i = (y * CW + x) * 4; img.data[i] = rgb[0]; img.data[i + 1] = rgb[1]; img.data[i + 2] = rgb[2]; img.data[i + 3] = a; }
    for (let y = 0; y < CH; y++) {
      const row = mask[y];
      for (let x = 0; x < CW; x++) {
        const m = row[x];
        if (m === "2") put(x, y, INK, 255);
        else if (m === "3") put(x, y, EAR, 255);
        else if (m === "1") {
          const src = cat.cells[x + "," + y];
          const cell = src && cells[src];
          if (cell) {
            const dens = Math.min(1, Math.log(cell.n + 1) / Math.log(maxN + 1));
            const col = hexToRgb(CC[cell.c % CC.length]);
            const t = 0.55 + 0.45 * dens;
            put(x, y, [Math.round(255 * (1 - t) + col[0] * t), Math.round(255 * (1 - t) + col[1] * t), Math.round(255 * (1 - t) + col[2] * t)], 255);
          } else put(x, y, [255, 255, 255], 255);
        }
      }
    }
    ctx.putImageData(img, 0, 0);
  }
  // the cat pixel whose taste-space cell is nearest a {cx, cy} position -> % coords
  function spotOnCat(g, pos) {
    if (!pos) return null;
    const { cat } = g;
    let best = 1e9, key = null;
    for (const k in cat.cells) {
      const [gx, gy] = cat.cells[k].split(",").map(Number);
      const d = (gx - pos.cx) ** 2 + (gy - pos.cy) ** 2;
      if (d < best) { best = d; key = k; }
    }
    if (!key) return null;
    const [cx, cy] = key.split(",").map(Number);
    return { left: cx / (cat.W - 1) * 100, top: cy / (cat.H - 1) * 100 };
  }
  MELO.orbitMap = { getGrid, paintCat, spotOnCat, CC };

  MELO.pages.orbit = async function (view) {
    setCaption("find where you float");
    const g = await getGrid();
    const { cells, clusters, cat } = g;
    const last = session.get("melo_last", null);
    const CW = cat.W, CH = cat.H, mask = cat.mask;

    view.innerHTML = `
      <div class="orbit-head">
        <h1>orbit</h1>
        <span class="tag">your taste, shaped like a cat &middot; hover to find a song &middot; click it to add it to a mix</span>
      </div>
      <div class="map-frame cat" id="mapFrame">
        <canvas id="orbitCanvas" width="${CW}" height="${CH}"></canvas>
        <div class="map-labels" id="mapLabels"></div>
      </div>
      <div class="legend" id="legend"></div>`;

    // ---- paint the cat ---------------------------------------------------
    const canvas = view.querySelector("#orbitCanvas");
    paintCat(canvas, g);

    // ---- you-are-here: the cat spot nearest your taste -------------------
    const overlay = view.querySelector("#mapLabels");
    const pct = (c, span) => (c / (span - 1) * 100);
    if (last && last.orbitPos) {
      const ux = last.orbitPos.cx, uy = last.orbitPos.cy;
      const sp = spotOnCat(g, last.orbitPos);
      if (sp) overlay.appendChild(MELO.el(`<div class="you" style="left:${sp.left}%;top:${sp.top}%" title="you are here">♥</div>`));
    }

    // ---- legend ----------------------------------------------------------
    const legend = view.querySelector("#legend");
    legend.innerHTML = `<div class="leg-title">what the colours mean</div><div class="leg-row">` +
      Object.keys(clusters).sort((a, b) => a - b).map(c =>
        `<span class="leg-item"><span class="leg-sw" style="background:${CC[c % CC.length]}"></span>${esc(shorten(clusters[c]))}</span>`
      ).join("") + `</div>`;

    // ---- hover: one song chip per spot -----------------------------------
    const frame = view.querySelector("#mapFrame");
    let lastMove = 0, lastCell = "";
    const liveChips = [];

    async function addToMix(song) {
      let stash = [];
      try { stash = await MELO.api.get("/api/mixes"); } catch (e) { setCaption(e.message); return; }
      if (!stash.length) { await MELO.chooseBox("add to a mix", [], "no saved mixes yet — make one in mix first."); return; }
      const choice = await MELO.chooseBox(`add "${song[0]}" to which mix?`,
        stash.map(m => ({ label: `${m.name}  (${m.tracks.length} songs)`, value: m.id })));
      if (!choice) return;
      try {
        const m = await MELO.api.post(`/api/mixes/${choice}/tracks`,
                                    { track: song[0], artist: song[1], genre: song[2] || "" });
        if (session.get("melo_last", {}).id === m.id) session.set("melo_last", m);
        SFX.pick();
        setCaption(`added "${song[0]}" to ${m.name} ♥`);
      } catch (e) { setCaption(e.message); }
    }

    function spawnChip(song, px, py) {
      while (liveChips.length) liveChips.shift().remove();   // only ever one popup
      const chip = MELO.el(`<div class="chip in"><span class="ca">♪ ${esc(song[2])} — tap to add</span>${esc(song[0])} — ${esc(song[1])}</div>`);
      chip.style.left = Math.min(px, frame.clientWidth - 170) + "px";
      chip.style.top = Math.max(0, py - 18) + "px";
      chip.onclick = ev => { ev.stopPropagation(); addToMix(song); };
      overlay.appendChild(chip); liveChips.push(chip);
      setTimeout(() => chip.classList.add("out"), 1300);
      setTimeout(() => { chip.remove(); const i = liveChips.indexOf(chip); if (i >= 0) liveChips.splice(i, 1); }, 1650);
    }

    frame.onmousemove = e => {
      const now = performance.now();
      if (now - lastMove < 32) return; lastMove = now;
      const rect = canvas.getBoundingClientRect();
      const cx = Math.floor((e.clientX - rect.left) / rect.width * CW);
      const cy = Math.floor((e.clientY - rect.top) / rect.height * CH);
      if (cx < 0 || cy < 0 || cx >= CW || cy >= CH) return;
      const key = cx + "," + cy;
      if (key === lastCell) return; lastCell = key;
      if (!mask[cy] || mask[cy][cx] !== "1") return;        // only on the cat's body
      const cell = cells[cat.cells[key]];
      if (!cell || !cell.s || !cell.s.length) return;
      setCaption("now hovering: " + shorten(clusters[cell.c] || "").toLowerCase());
      const px = e.clientX - frame.getBoundingClientRect().left;
      const py = e.clientY - frame.getBoundingClientRect().top;
      spawnChip(cell.s[Math.floor(Math.random() * cell.s.length)], px, py);
    };
    frame.ontouchmove = e => { const t = e.touches[0]; if (t) { e.preventDefault(); frame.onmousemove({ clientX: t.clientX, clientY: t.clientY }); } };
  };

  function shorten(name) {
    const w = String(name).split(/\s+/);
    return w.length > 2 ? w[0] + " " + w[w.length - 1] : name;
  }
})();
