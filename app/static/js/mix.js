// Mix page: choose mode -> pick 1-10 artists -> describe the vibe -> brewing -> playlist.
// Modes: "artists" (only songs by the picks) or "fresh" (other artists, `freshness` out).
(function () {
  const { api, store, session, icon, hearts, esc, setCaption, mascotBounce } = MELO;

  const MAX_PICKS = 10;

  function initialsAvatar(name) {
    const letters = name.split(/\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();
    let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
    return `<div class="avatar" style="background:hsl(${h} 45% 55%)">${esc(letters || "?")}</div>`;
  }

  // ------------------------------------------------------------- MIX page
  MELO.pages.mix = async function (view) {
    const selected = new Set();
    let artists = [];
    let moodText = "";
    const mode = session.get("melo_mode");
    if (mode !== "artists" && mode !== "fresh") { MELO.go("mode"); return; }
    let freshness = 0.5;

    // ---- Step A: artists -------------------------------------------------
    async function stepArtists() {
      setCaption("picky");
      view.innerHTML = `
        <div class="page-title"><h1>pick your artists</h1><span class="tag">${mode === "artists" ? "one is enough" : "a few you love"}</span></div>
        <div class="mode-chip">mode: <b>${mode === "artists" ? "only my artists" : "fresh finds"}</b>
          <button id="mChange">change</button></div>
        <div class="pick-head">
          <div class="counter">picked <b id="cnt">0</b> / ${MAX_PICKS} <span id="cntHint" class="tiny"></span></div>
          <div class="pick-controls">
            <input class="search" id="aSearch" placeholder="search...">
            <button class="pixel-btn" id="aShuffle">shuffle</button>
            <button class="pixel-btn primary" id="aNext" disabled>next &#9654;</button>
          </div>
        </div>
        <div class="artist-grid" id="aGrid"></div>`;
      const grid = view.querySelector("#aGrid");
      const next = view.querySelector("#aNext");
      const refreshCount = () => {
        view.querySelector("#cnt").textContent = selected.size;
        view.querySelector("#cntHint").textContent = selected.size ? "" :
          (mode === "artists" ? "pick one or a few" : "pick a few you love");
        next.disabled = selected.size < 1;
      };
      view.querySelector("#mChange").onclick = () => { SFX.blip(); MELO.go("mode"); };
      if (!artists.length) artists = await api.get("/api/artists");

      function paint(list) {
        grid.innerHTML = "";
        list.forEach(a => {
          const card = MELO.el(`<div class="artist ${selected.has(a.name) ? "sel" : ""}">
            ${a.image ? `<img class="avatar" src="${esc(a.image)}" alt="">` : initialsAvatar(a.name)}
            <div class="nm">${esc(a.name)}</div><div class="gn">${esc(a.genre)}</div>
            <span class="sticker">&#9829;</span></div>`);
          const img = card.querySelector("img");
          if (img) img.onerror = () => img.outerHTML = initialsAvatar(a.name);
          card.onclick = () => {
            if (selected.has(a.name)) selected.delete(a.name);
            else if (selected.size >= MAX_PICKS) { setCaption(`max ${MAX_PICKS} artists`); return; }
            else { selected.add(a.name); SFX.pick(); }
            card.classList.toggle("sel"); refreshCount();
          };
          grid.appendChild(card);
        });
      }
      const shuffle = arr => arr.map(v => [Math.random(), v]).sort((a, b) => a[0] - b[0]).map(x => x[1]);
      paint(artists);
      refreshCount();
      view.querySelector("#aShuffle").onclick = () => { SFX.blip(); paint(shuffle(artists)); };
      // search: grid matches first, then anyone else in the full catalog
      let sTimer = null, sSeq = 0;
      view.querySelector("#aSearch").oninput = e => {
        const q = e.target.value.trim().toLowerCase();
        const local = artists.filter(a => a.name.toLowerCase().includes(q));
        paint(local);
        clearTimeout(sTimer);
        if (q.length < 2) return;
        const my = ++sSeq;
        sTimer = setTimeout(async () => {
          let remote = [];
          try { remote = await api.get("/api/artists/search?q=" + encodeURIComponent(q)); } catch { return; }
          if (my !== sSeq) return;
          const seen = new Set(local.map(a => a.name));
          paint(local.concat(remote.filter(a => !seen.has(a.name))));
        }, 220);
      };
      next.onclick = () => { SFX.blip(); stepVibe(); };
    }

    // ---- Step A2: free-text vibe (optional) ------------------------------
    function stepVibe() {
      setCaption("tell me the vibe");
      const ideas = ["rainy night drive", "locking in for exams", "just got dumped lol",
                     "sunday morning coffee", "villain arc", "gym, no mercy"];
      const picks = [...selected];
      view.innerHTML = `
        <div class="quiz-wrap vibe-wrap">
          <h1 class="q-title">describe your vibe</h1>
          <p class="page-sub" style="text-align:center">${mode === "artists"
            ? `only songs by ${esc(picks.slice(0, 3).join(", "))}${picks.length > 3 ? " +" + (picks.length - 3) : ""}, picked to fit your words`
            : "new artists, same vibe. say it in your own words"}</p>
          <textarea class="search vibe-in" id="vText" maxlength="300" rows="2"
            placeholder="e.g. rainy night drive with my thoughts">${esc(moodText)}</textarea>
          <div class="vibe-ideas">${ideas.map(i => `<button class="vibe-idea" data-t="${esc(i)}">${esc(i)}</button>`).join("")}</div>
          <div class="vibe-read" id="vRead"><span class="tiny">i'll read your vibe as you type...</span></div>
          ${mode === "fresh" ? `
          <div class="fresh-row">
            <span class="tiny">safe</span>
            <input type="range" id="vFresh" min="0" max="1" step="0.05" value="${freshness}">
            <span class="tiny">adventurous</span>
            <span class="fresh-val" id="vFreshVal"></span>
          </div>` : ""}
          <div class="quiz-nav">
            <button class="pixel-btn" id="vBack">&#9664; back</button>
            <button class="pixel-btn primary" id="vNext" disabled>brew my mix &#9654;</button>
          </div>
        </div>`;
      const ta = view.querySelector("#vText");
      const read = view.querySelector("#vRead");
      let timer = null, seq = 0;
      async function preview() {
        const t = ta.value.trim(), my = ++seq;
        if (!t) { read.innerHTML = `<span class="tiny">i'll read your vibe as you type...</span>`; return; }
        let r;
        try { r = await api.post("/api/mood", { text: t }); } catch { return; }
        if (my !== seq) return;            // a newer keystroke already won
        if (!r.confident) { read.innerHTML = `<span class="tiny">hmm, not sure what vibe that is. try a feeling, place or activity?</span>`; return; }
        const feats = Object.entries(r.targets).map(([f, v]) =>
          `<span class="vfeat"><b>${esc(f)}</b><span class="vbar"><i style="width:${Math.round(v * 100)}%"></i></span></span>`).join("");
        read.innerHTML = `
          <div class="tiny">reading this as</div>
          <div class="vibe-chips">${r.matches.map(m => `<span class="vchip">${esc(m.mood)} <small>${Math.round(m.weight * 100)}%</small></span>`).join("")}</div>
          <div class="vfeats">${feats}</div>`;
      }
      const go = view.querySelector("#vNext");
      const canGo = () => { go.disabled = ta.value.trim().length < 2; };
      ta.oninput = () => { canGo(); clearTimeout(timer); timer = setTimeout(preview, 250); };
      view.querySelectorAll(".vibe-idea").forEach(b => b.onclick = () => { ta.value = b.dataset.t; SFX.pick(); canGo(); preview(); });
      const fr = view.querySelector("#vFresh");
      if (fr) {
        const label = () => {
          const v = +fr.value;
          view.querySelector("#vFreshVal").textContent =
            v < 0.25 ? "stay in my lane" : v < 0.6 ? "a few surprises" : "take me somewhere new";
        };
        fr.oninput = () => { freshness = +fr.value; label(); };
        label();
      }
      if (moodText) preview();
      canGo();
      ta.focus();
      view.querySelector("#vBack").onclick = () => { SFX.blip(); moodText = ta.value; stepArtists(); };
      go.onclick = () => { if (go.disabled) return; SFX.blip(); moodText = ta.value.trim(); stepBrewing(); };
      ta.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go.click(); } };
    }


    // ---- brewing ---------------------------------------------------------
    async function stepBrewing() {
      setCaption("brewing your mix");
      view.innerHTML = `
        <div class="brewing">
          <div style="font-size:52px">🫖 ☕</div>
          <h2>brewing your mix...</h2>
          <div class="brew-bar"><i id="brewFill"></i></div>
        </div>`;
      const fill = view.querySelector("#brewFill");
      requestAnimationFrame(() => fill.style.width = "60%");
      let res;
      try {
        res = await api.post("/api/recommend", { mode, artists: [...selected], vibe: moodText, freshness });
      } catch (e) {
        view.innerHTML = `<div class="brewing"><h2>couldn't brew that one</h2>
          <p class="page-sub">${esc(e.message || e)}</p>
          <button class="pixel-btn" id="bBack">&#9664; back</button></div>`;
        view.querySelector("#bBack").onclick = () => stepVibe();
        return;
      }
      fill.style.width = "100%";
      setTimeout(() => finishMix(res), 300);
    }

    // ---- finish: the server already saved it to the stash ------------------
    function finishMix(record) {
      session.set("melo_last", record);
      MELO.setMeters(record.meters);
      MELO.addXP(50);
      confetti();
      MELO.renderResult(view, record, { justMade: true });
    }

    stepArtists();
  };

  // "melo learned: ..." banner above a tunable playlist
  function tuneBarHTML(rec, changedN) {
    const f = rec.feedback || { liked: [], disliked: [] };
    const rounds = rec.tuneRounds || 0;
    if (!rounds) return `<span class="tb-ic">♥</span><span>heart songs you love, ✕ the ones you don't.
      melo learns from every click and re-tunes the mix.</span>`;
    const learned = (rec.learned || []).length ? rec.learned.map(w => `<b>${MELO.esc(w)}</b>`).join(" · ") : "<b>your taste</b>";
    return `<span class="tb-ic">✦</span><span>melo learned: ${learned}
      <span class="tiny tb-meta">round ${rounds} · ${f.liked.length} ♥ · ${f.disliked.length} ✕${
        changedN ? ` · ${changedN} new song${changedN > 1 ? "s" : ""}` : ""}</span></span>`;
  }

  // ------------------------------------------------------- shared tracklist
  MELO.renderResult = function (view, rec, opts = {}) {
    opts = opts || {};
    setCaption(opts.justMade ? "cozy and curious" : opts.owner ? `listening to ${opts.owner}'s mix` : "replaying a saved mix");
    // your own mixes learn from ♥ / ✕ (not someone else's, not old imported ones)
    const tunable = !opts.owner && (rec.mode === "artists" || rec.mode === "fresh");
    view.innerHTML = `
      <div class="page-title"><h1>${esc(rec.name)}</h1></div>
      <div class="now">
        <div class="cassette"><div class="reel"></div><div class="reel"></div></div>
        <div>
          <div class="np-tag">YOUR TASTE ARCHETYPE</div>
          <div class="np-title">${esc(rec.archetype)}</div>
          <div class="np-sub">${rec.tracks.length}-song mix &middot; ${rec.mode === "artists"
            ? "only your artists"
            : `fresh finds${rec.lanes ? ` &middot; ${rec.lanes.fresh} from new lanes` : ""}`}</div>
          ${rec.short ? `<div class="np-vibe">that's every song that fit. pick more artists for a longer mix</div>` : ""}
          ${rec.mood && rec.mood.confident ? `<div class="np-vibe">“${esc(rec.moodText)}” &rarr; ${rec.mood.matches.map(m => esc(m.mood)).join(" + ")}</div>` : ""}
        </div>
      </div>
      ${tunable ? `<div class="tune-bar" id="tuneBar">${tuneBarHTML(rec)}</div>` : ""}
      <div class="track-list" id="trkList"></div>
      <div class="result-actions">
        ${opts.justMade
          ? `<button class="pixel-btn" id="actRename">✎ rename</button>
             <button class="pixel-btn" id="actAgain">↺ another one</button>`
          : `<button class="pixel-btn" id="actBack">◀ ${opts.owner ? esc(opts.owner) + "'s profile" : "stash"}</button>`}
        <button class="pixel-btn primary" id="actOrbit">see on orbit →</button>
      </div>`;
    const list = view.querySelector("#trkList");
    const fb = () => rec.feedback || { liked: [], disliked: [] };

    function paintList(changed = []) {
      list.innerHTML = "";
      const isNew = new Set(changed);
      rec.tracks.forEach((s, i) => {
        const liked = tunable ? fb().liked.includes(s.track_id) : MELO.likes.has(s.track_id);
        const row = MELO.el(`<div class="trk ${isNew.has(s.track_id) ? "fresh-in" : ""} ${liked && tunable ? "pinned" : ""}"
            style="${isNew.has(s.track_id) ? `animation-delay:${(changed.indexOf(s.track_id) * 0.07).toFixed(2)}s` : ""}">
          <span class="no">${i + 1}</span>
          <div class="mid">
            <div class="tt">${esc(s.track)}${isNew.has(s.track_id) ? ` <span class="new-tag">new</span>` : ""}</div>
            <div class="ar">${esc(s.artist)}</div>
            ${s.why ? `<div class="why">${esc(s.why)}</div>` : ""}
          </div>
          <span class="gtag">${esc(s.genre)}</span>
          <a class="open" href="${esc(s.spotify_url)}" target="_blank" rel="noopener">spotify ▸</a>
          ${tunable ? `<button class="skip-btn" title="not for me: swap it out">✕</button>` : ""}
          <button class="heart-btn ${liked ? "on" : ""}" title="${tunable ? "love it: more like this" : "like"}">♥</button></div>`);
        row.onmouseenter = () => s.why && setCaption(s.why.replace(/\.$/, ""));
        const hb = row.querySelector(".heart-btn");
        if (!s.track_id) hb.disabled = true;
        hb.onclick = () => {
          const on = !hb.classList.contains("on");
          hb.classList.toggle("on", on);
          if (on) SFX.pick();
          if (tunable) tune(s.track_id, on ? "like" : "unlike", row);
          else MELO.setLike(s.track_id, on);
        };
        const sk = row.querySelector(".skip-btn");
        if (sk) sk.onclick = () => { SFX.blip(); row.classList.add("leaving"); tune(s.track_id, "skip", row); };
        list.appendChild(row);
      });
    }

    // clicks are applied one after another, each re-tuning from the full history
    let queue = Promise.resolve(), pending = 0;
    function tune(trackId, action, row) {
      pending++;
      const bar = view.querySelector("#tuneBar");
      if (bar) bar.classList.add("busy");
      setCaption("listening to your taste...");
      queue = queue.then(async () => {
        try {
          const upd = await api.post(`/api/mixes/${rec.id}/tune`, { track_id: trackId, action });
          const changed = upd.changed || [];
          Object.assign(rec, upd);
          session.set("melo_last", rec);
          if (action === "like") MELO.likes.add(trackId);
          if (action === "unlike") MELO.likes.delete(trackId);
          if (--pending === 0) {
            paintList(changed);
            if (bar) { bar.innerHTML = tuneBarHTML(rec, changed.length); bar.classList.remove("busy"); }
            setCaption(rec.learned && rec.learned.length ? "learned: " + rec.learned.join(", ") : "noted ♥");
            if (changed.length) MELO.mascotBounce();
          }
        } catch (err) {
          pending = Math.max(0, pending - 1);
          if (row) row.classList.remove("leaving");
          if (bar) bar.classList.remove("busy");
          setCaption(err.message);
        }
      });
    }
    paintList();
    if (opts.justMade) {
      view.querySelector("#actRename").onclick = async () => {
        const nn = await MELO.promptBox("name this mix:", rec.name);
        if (!nn) return;
        try {
          const upd = await api.patch("/api/mixes/" + rec.id, { name: nn });
          rec.name = upd.name; session.set("melo_last", rec);
          view.querySelector(".page-title h1").textContent = upd.name;
        } catch (err) { setCaption(err.message); }
      };
      view.querySelector("#actAgain").onclick = () => { SFX.blip(); MELO.pages.mix(view); };
    } else {
      view.querySelector("#actBack").onclick = () =>
        MELO.go(opts.owner ? "u/" + encodeURIComponent(opts.owner) : "stash");
    }
    view.querySelector("#actOrbit").onclick = () => { session.set("melo_last", rec); MELO.go("orbit"); };
  };

  // ------------------------------------------------------------- confetti
  function confetti() {
    let c = document.getElementById("confetti");
    if (!c) { c = document.createElement("div"); c.id = "confetti"; document.body.appendChild(c); }
    const notes = ["♥", "♪", "✧", "♫"];
    const colors = ["#E8749B", "#9C86C8", "#7FB08A", "#E8C55A"];
    for (let i = 0; i < 26; i++) {
      const s = document.createElement("span");
      s.textContent = notes[i % notes.length];
      s.style.cssText = `position:absolute;left:${20 + Math.random() * 60}%;top:30%;font-size:${16 + Math.random() * 14}px;color:${colors[i % 4]};transition:all 1.1s steps(8);`;
      c.appendChild(s);
      requestAnimationFrame(() => {
        s.style.top = (70 + Math.random() * 25) + "%";
        s.style.left = (Math.random() * 100) + "%";
        s.style.opacity = "0";
        s.style.transform = `rotate(${Math.random() * 360}deg)`;
      });
      setTimeout(() => s.remove(), 1200);
    }
  }
})();
