// People: find others (#/people), see a profile and their public stash (#/u/name),
// and compare tastes (#/compare/name).
(function () {
  const { api, esc, setCaption, icon, session } = MELO;
  const ME_COLOR = "var(--pink)", THEM_COLOR = "var(--purple-d)";

  const joined = ts => new Date(ts).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
  const chips = (xs, cls = "chip-a") => xs.map(x => `<span class="${cls}">${esc(x)}</span>`).join("");

  // ------------------------------------------------------------- people search
  MELO.pages.people = async function (view) {
    setCaption("who else is listening?");
    view.innerHTML = `
      <div class="page-title"><h1>people</h1><span class="tag">find friends, peek at their stash, compare tastes</span></div>
      <div class="stash-head">
        <input class="search" id="pSearch" placeholder="search usernames..." maxlength="20" autocomplete="off" spellcheck="false">
      </div>
      <div class="tiny ppl-sub" id="pSub">newest members</div>
      <div class="ppl-grid" id="pList"></div>`;
    const list = view.querySelector("#pList"), sub = view.querySelector("#pSub");
    let seq = 0, timer = null;
    async function load(q) {
      const my = ++seq;
      let rows;
      try { rows = await api.get("/api/people?q=" + encodeURIComponent(q)); }
      catch (e) { list.innerHTML = `<p>${esc(e.message)}</p>`; return; }
      if (my !== seq) return;
      sub.textContent = q ? `${rows.length} match${rows.length === 1 ? "" : "es"}` : "newest members";
      if (!rows.length) { list.innerHTML = `<div class="empty"><p>no one called that yet</p></div>`; return; }
      list.innerHTML = "";
      rows.forEach(u => {
        const card = MELO.el(`<button class="ppl-card ${u.isMe ? "me" : ""}">
          ${MELO.userCat(u.username)}
          <span class="ppl-name">${esc(u.username)}${u.isMe ? ` <small>(you)</small>` : ""}</span>
          <span class="tiny">${u.mixes} public mix${u.mixes === 1 ? "" : "es"} &middot; joined ${joined(u.joined)}</span>
        </button>`);
        card.onclick = () => { SFX.blip(); MELO.go("u/" + encodeURIComponent(u.username)); };
        list.appendChild(card);
      });
    }
    const input = view.querySelector("#pSearch");
    input.oninput = () => { clearTimeout(timer); timer = setTimeout(() => load(input.value.trim()), 200); };
    input.focus();
    load("");
  };

  // ------------------------------------------------------------- profile
  MELO.pages.u = async function (view, username) {
    let p;
    try { p = await api.get("/api/people/" + encodeURIComponent(username)); }
    catch (e) {
      view.innerHTML = `<div class="empty"><p>${esc(e.message)}</p><button class="pixel-btn" id="back">&#9664; people</button></div>`;
      view.querySelector("#back").onclick = () => MELO.go("people");
      return;
    }
    setCaption(p.isMe ? "this is you, as friends see you" : `visiting ${p.username}`);
    const t = p.taste;
    view.innerHTML = `
      <div class="prof-head">
        <div class="prof-cat">${MELO.userCat(p.username, "ucat big")}</div>
        <div class="prof-id">
          <h1>${esc(p.username)}${p.isMe ? ` <span class="tag">(you)</span>` : ""}</h1>
          <div class="tiny">joined ${joined(p.joined)} &middot; ${p.mixes.length} ${p.isMe ? "" : "public "}mix${p.mixes.length === 1 ? "" : "es"} &middot; ${p.likes} hearted</div>
          ${t.empty ? `<div class="prof-arch">no taste yet</div>` :
            `<div class="prof-arch">${esc(t.archetype)}</div>
             <div class="chips">${chips(t.topGenres, "chip-g")}</div>`}
        </div>
        <div class="prof-actions">
          ${p.isMe ? `<button class="pixel-btn" id="toStash">my stash &#9654;</button>`
                   : `<button class="pixel-btn primary" id="toCompare">compare tastes &#9654;</button>`}
          <button class="pixel-btn" id="toPeople">&#9664; people</button>
        </div>
      </div>
      ${t.empty ? `<div class="empty"><p>${p.isMe ? "make a mix or heart a few songs and your taste shows up here"
                                               : "nothing public yet"}</p></div>` : `
      <div class="prof-body">
        <div class="pixel-box prof-card">
          <h3>taste radar</h3>
          ${MELO.radarSVG(t.radar.axes, [{ values: t.radar.values, color: p.isMe ? ME_COLOR : THEM_COLOR, label: p.username }], 240)}
          <div class="tiny">from ${t.songs} songs &middot; ${Math.round(t.mainstream * 100)}% mainstream</div>
        </div>
        <div class="pixel-box prof-card">
          <h3>top artists</h3>
          <div class="chips">${chips(t.topArtists)}</div>
          ${p.recentHearts.length ? `<h3 style="margin-top:14px">recently hearted</h3>
            <ol class="hearts-list">${p.recentHearts.map(h => `<li>${esc(h.track)} <span class="tiny">${esc(h.artist)}</span></li>`).join("")}</ol>
            <div class="tiny" style="opacity:.6">hearted songs show on your profile</div>` : ""}
        </div>
      </div>`}
      <h2 class="prof-sec">${p.isMe ? "your mixes" : `${esc(p.username)}'s public mixes`}</h2>
      <div class="folder-grid" id="pMixes"></div>`;
    view.querySelector("#toPeople").onclick = () => MELO.go("people");
    const tc = view.querySelector("#toCompare");
    if (tc) tc.onclick = () => { SFX.pick(); MELO.go("compare/" + encodeURIComponent(p.username)); };
    const ts = view.querySelector("#toStash");
    if (ts) ts.onclick = () => MELO.go("stash");

    const grid = view.querySelector("#pMixes");
    if (!p.mixes.length) grid.outerHTML = `<div class="empty"><p>no ${p.isMe ? "" : "public "}mixes yet</p></div>`;
    p.mixes.forEach(m => {
      const fs = m.folderStyle || { color: "pink", sticker: "sun", badge: "spark" };
      const f = MELO.el(`<div class="folder" tabindex="0" title="${esc(m.moodText || m.name)}">
        <div class="glyph fcolor-${fs.color}">
          <span class="fsticker">${icon(fs.sticker)}</span><span class="fbadge">${icon(fs.badge)}</span>
        </div>
        <div class="fname">${esc(m.name)}</div>
        <div class="fdate">${m.songs} songs${m.isPublic === false ? " &middot; 🔒" : ""}</div></div>`);
      const open = async () => {
        SFX.blip();
        try {
          const rec = await api.get(`/api/people/${encodeURIComponent(p.username)}/mixes/${m.id}`);
          session.set("melo_last", rec);
          MELO.renderResult(view, rec, { owner: p.isMe ? null : p.username, fromStash: p.isMe });
        } catch (e) { setCaption(e.message); }
      };
      f.onclick = open;
      f.onkeydown = e => { if (e.key === "Enter") open(); };
      grid.appendChild(f);
    });
  };

  // ------------------------------------------------------------- compare
  MELO.pages.compare = async function (view, username) {
    setCaption("comparing notes...");
    view.innerHTML = `<div class="brewing"><h2>comparing tastes...</h2></div>`;
    let c;
    try { c = await api.get("/api/compare/" + encodeURIComponent(username)); }
    catch (e) {
      view.innerHTML = `<div class="empty"><p>${esc(e.message)}</p><button class="pixel-btn" id="back">&#9664; people</button></div>`;
      view.querySelector("#back").onclick = () => MELO.go("people");
      return;
    }
    const head = `
      <div class="cmp-head">
        <div class="cmp-side">${MELO.userCat(c.me, "ucat big")}<b>you</b><span class="tiny">${esc(c.meTaste.archetype || "")}</span></div>
        <div class="cmp-score">${c.empty ? `<div class="cmp-pct">?</div>` : `
          <div class="cmp-pct">${c.score}<small>%</small></div>
          <div class="cmp-label">${esc(c.label)}</div>
          <div class="cmp-meter"><i style="width:${c.score}%"></i></div>`}
        </div>
        <div class="cmp-side">${MELO.userCat(c.them, "ucat big flip")}<b>${esc(c.them)}</b><span class="tiny">${esc(c.themTaste.archetype || "")}</span></div>
      </div>`;
    if (c.empty) {
      view.innerHTML = head + `<div class="empty"><p>${esc(c.reason)}</p>
        <button class="pixel-btn" id="back">&#9664; ${esc(c.them)}'s profile</button></div>`;
      view.querySelector("#back").onclick = () => MELO.go("u/" + encodeURIComponent(c.them));
      return;
    }
    setCaption(`${c.score}% match with ${c.them}`);
    const part = (k, lab, hint) => `
      <div class="cmp-part"><span class="cp-lab">${lab} <span class="tiny">x${Math.round(c.weights[k] * 100)}%</span></span>
        <span class="cp-val">${c.parts[k]}%</span><span class="cp-bar"><i style="width:${c.parts[k]}%"></i></span>
        <div class="tiny cp-hint">${hint}</div></div>`;
    const songRow = (s, likeable) => `
      <div class="trk small" data-id="${esc(s.track_id)}">
        <div class="mid"><div class="tt">${esc(s.track)}</div><div class="ar">${esc(s.artist)}</div>
          <div class="why">${esc(s.why)}</div></div>
        <span class="gtag">${esc(s.genre)}</span>
        <a class="open" href="${esc(s.spotify_url)}" target="_blank" rel="noopener">spotify ▸</a>
        ${likeable ? `<button class="heart-btn ${MELO.likes.has(s.track_id) ? "on" : ""}" title="heart it">♥</button>` : ""}
      </div>`;

    view.innerHTML = head + `
      <div class="cmp-grid">
        <div class="pixel-box cmp-card">
          <h3>why ${c.score}%</h3>
          ${part("scene", "same scene", "how much your artists live in the same genres")}
          ${part("sound", "same sound", "energy, mood, danceability... how close your averages are")}
          ${part("artists", "same artists", "artists you both picked or collected")}
          ${c.sharedSongs ? `<div class="tiny" style="margin-top:8px">${c.sharedSongs} song${c.sharedSongs === 1 ? "" : "s"} in both your collections</div>` : ""}
        </div>
        <div class="pixel-box cmp-card cmp-radar">
          <h3>taste radar</h3>
          ${MELO.radarSVG(c.meTaste.radar.axes, [
            { values: c.themTaste.radar.values, color: THEM_COLOR, label: c.them },
            { values: c.meTaste.radar.values, color: ME_COLOR, label: "you" }], 250)}
          <div class="legend-mini"><span><i style="background:${ME_COLOR}"></i>you</span>
            <span><i style="background:${THEM_COLOR}"></i>${esc(c.them)}</span></div>
        </div>
        <div class="pixel-box cmp-card">
          <h3>on the taste map</h3>
          <div class="map-frame cat cmp-map" id="cMap"><canvas id="cCanvas"></canvas><div class="map-labels" id="cLabels"></div></div>
          <div class="legend-mini"><span><i style="background:${ME_COLOR}"></i>you</span>
            <span><i style="background:${THEM_COLOR}"></i>${esc(c.them)}</span></div>
        </div>
      </div>
      <div class="pixel-box cmp-card">
        <h3>in common</h3>
        ${c.sharedArtists.length || c.sharedGenres.length ? `
          <div class="chips">${chips(c.sharedArtists)}${chips(c.sharedGenres, "chip-g")}</div>` :
          `<p class="page-sub">no overlap yet, which means more to swap</p>`}
      </div>
      <div class="cmp-swap">
        <div class="pixel-box cmp-card">
          <h3>${esc(c.them)} loves these, you haven't heard them</h3>
          <div class="track-list" id="forYou">${c.forYou.map(s => songRow(s, true)).join("") || `<p class="page-sub">you already have everything they love!</p>`}</div>
        </div>
        <div class="pixel-box cmp-card">
          <h3>send ${esc(c.them)} these</h3>
          <div class="track-list">${c.forThem.map(s => songRow(s, false)).join("") || `<p class="page-sub">they've got all of yours</p>`}</div>
        </div>
      </div>
      <div class="result-actions">
        <button class="pixel-btn" id="toProf">&#9664; ${esc(c.them)}'s profile</button>
        <button class="pixel-btn" id="toPeople">people</button>
      </div>`;
    view.querySelector("#toProf").onclick = () => MELO.go("u/" + encodeURIComponent(c.them));
    view.querySelector("#toPeople").onclick = () => MELO.go("people");
    view.querySelectorAll("#forYou .heart-btn").forEach(b => b.onclick = () => {
      b.classList.toggle("on");
      if (b.classList.contains("on")) SFX.pick();
      MELO.setLike(b.closest(".trk").dataset.id, b.classList.contains("on"));
    });

    // both of you on the cat map
    const g = await MELO.orbitMap.getGrid();
    const cv = view.querySelector("#cCanvas");
    cv.width = g.cat.W; cv.height = g.cat.H;
    MELO.orbitMap.paintCat(cv, g);
    const lab = view.querySelector("#cLabels");
    [[c.themTaste, c.them, THEM_COLOR], [c.meTaste, "you", ME_COLOR]].forEach(([t, name, col]) => {
      const sp = MELO.orbitMap.spotOnCat(g, t.orbitPos);
      if (sp) lab.appendChild(MELO.el(`<div class="you who" style="left:${sp.left}%;top:${sp.top}%;color:${col}" title="${esc(name)}">♥<span>${esc(name)}</span></div>`));
    });
  };
})();
