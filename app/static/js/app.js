// Melo core: hash router, HUD (clock, meters, XP), sidebar, shared helpers.
// Page modules (mix/stash/orbit) register themselves on MELO.pages.
window.MELO = (function () {
  const API = "";

  // ---- pixel icons (emoji inside pixel frames keeps it offline + readable)
  const ICON = {
    cassette: "📼", folder: "📁", planet: "🪐",
    sun: "☀️", "cloud-rain": "🌧️", disco: "🎉", book: "📖",
    spark: "✨", vinyl: "💿", cloud: "☁️", moon: "🌙",
    car: "🚗", dumbbell: "🏋️", window: "🪟", friends: "👯",
    piano: "🎹", synth: "🎛️", guitar: "🎸", speaker: "🔊",
    mic: "🎤", bubble: "💬", note: "🎵", feather: "🪶",
  };
  const icon = n => ICON[n] || "♥";

  // ---- storage (localStorage, resilient) ---------------------------------
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  // one-time move of settings saved under the project's old name (tb_* keys)
  try {
    for (const k of ["xp", "meters"]) {
      const v = localStorage.getItem("tb_" + k);
      if (v !== null && localStorage.getItem("melo_" + k) === null) localStorage.setItem("melo_" + k, v);
      localStorage.removeItem("tb_" + k);
    }
    sessionStorage.removeItem("tb_last"); sessionStorage.removeItem("tb_mode");
  } catch {}
  const session = {
    get(k, d) { try { const v = sessionStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
    set(k, v) { try { sessionStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };

  // throws Error(detail) on non-2xx so callers can show the server's message
  async function asJson(res) {
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const d = data.detail;
      throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map(x => x.msg).join("; ") : `error ${res.status}`);
    }
    return data;
  }
  const send = (method, p, body) => fetch(API + p, {
    method, headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  }).then(asJson);
  const api = {
    async get(p) { return asJson(await fetch(API + p)); },
    post: (p, body) => send("POST", p, body ?? {}),
    patch: (p, body) => send("PATCH", p, body),
    del: p => send("DELETE", p),
  };

  // ---- the logged-in user + their liked songs -----------------------------
  let me = null;
  const likes = new Set();
  async function loadMe() {
    try { me = await api.get("/api/auth/me"); } catch { me = null; }
    return me;
  }
  async function loadLikes() {
    likes.clear();
    try { (await api.get("/api/likes")).forEach(l => likes.add(l.track_id)); } catch {}
  }
  async function setLike(trackId, liked) {
    if (!trackId) return;
    liked ? likes.add(trackId) : likes.delete(trackId);
    try { await api.post("/api/likes", { track_id: trackId, liked }); }
    catch { liked ? likes.delete(trackId) : likes.add(trackId); }
  }
  // a stash saved before accounts existed lived only in this browser: move it once
  async function importLocalStash() {
    const old = store.get("tb_stash", []);   // legacy key from before accounts existed
    if (!old.length) return 0;
    try {
      const r = await api.post("/api/mixes/import", { mixes: old.slice(0, 50) });
      localStorage.removeItem("tb_stash");
      return r.imported;
    } catch { return 0; }
  }
  async function onLogin(user) {
    me = user;
    renderUser();
    const n = await importLocalStash();
    await loadLikes();
    if (n) setCaption(`moved ${n} mix${n > 1 ? "es" : ""} from this browser into your stash`);
    location.hash = "#/mode";
    if (current() === "mode") route();
  }
  async function logout() {
    try { await api.post("/api/auth/logout"); } catch {}
    me = null; likes.clear();
    sessionStorage.removeItem("melo_last");
    renderUser();
    location.hash = "#/auth";
  }
  function renderUser() {
    const u = document.getElementById("hudUser");
    if (!u) return;
    if (!me) { u.innerHTML = ""; return; }
    u.innerHTML = `<button class="hud-out" id="hudOut" title="log out">log out</button>`;
    u.querySelector("#hudOut").onclick = async () => {
      if (await confirmBox("log out?")) { SFX.blip(); logout(); }
    };
  }

  // ---- small DOM + hearts helpers ----------------------------------------
  function hearts(n, max = 5) {
    n = Math.max(0, Math.min(max, Math.round(n)));
    return `<span class="hearts"><span class="f">${"♥".repeat(n)}</span>` +
           `<span class="e">${"♡".repeat(max - n)}</span></span>`;
  }
  function el(html) { const t = document.createElement("template"); t.innerHTML = html.trim(); return t.content.firstChild; }
  function esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  // ---- caption strip ------------------------------------------------------
  function setCaption(text) {
    const c = document.getElementById("caption");
    if (c) c.innerHTML = `feeling: ${esc(text)} <span class="hb">♥</span>`;
  }

  // ---- mascot bounce ------------------------------------------------------
  function mascotBounce() {
    const m = document.querySelector(".mascot");
    if (!m) return; m.classList.remove("bounce"); void m.offsetWidth; m.classList.add("bounce");
  }

  // ---- pixel modal (native prompt/confirm are blocked in-app) -------------
  function modal(opts) {
    return new Promise(resolve => {
      const ov = el(`<div class="modal-ov"></div>`);
      const card = el(`<div class="modal pixel-box"></div>`);
      const h = el(`<h3 class="modal-t"></h3>`); h.textContent = opts.title; card.appendChild(h);
      if (opts.message) { const p = el(`<p class="modal-msg"></p>`); p.textContent = opts.message; card.appendChild(p); }
      let input = null;
      if (opts.input !== undefined) { input = el(`<input class="search modal-in">`); input.value = opts.input || ""; card.appendChild(input); }
      const cancelV = opts.cancelValue === undefined ? null : opts.cancelValue;
      function done(v) { ov.remove(); document.removeEventListener("keydown", onkey); resolve(v); }
      if (opts.choices) {
        const box = el(`<div class="modal-list"></div>`);
        opts.choices.forEach(c => { const b = el(`<button class="pixel-btn modal-choice"></button>`); b.textContent = c.label; b.onclick = () => done(c.value); box.appendChild(b); });
        card.appendChild(box);
      }
      const row = el(`<div class="modal-btns"></div>`);
      (opts.buttons || []).forEach(b => { const btn = el(`<button class="pixel-btn ${b.primary ? "primary" : ""}"></button>`); btn.textContent = b.label; btn.onclick = () => done(b.getValue ? b.getValue() : b.value); row.appendChild(btn); });
      card.appendChild(row);
      ov.appendChild(card); document.body.appendChild(ov);
      function onkey(e) { if (e.key === "Escape") done(cancelV); else if (e.key === "Enter" && input) { e.preventDefault(); done(input.value.trim() || null); } }
      document.addEventListener("keydown", onkey);
      ov.onclick = e => { if (e.target === ov) done(cancelV); };
      if (input) setTimeout(() => { input.focus(); input.select(); }, 0);
    });
  }
  const promptBox = (title, def = "") => modal({ title, input: def, cancelValue: null,
    buttons: [{ label: "cancel", value: null },
      { label: "ok", primary: true, getValue: () => { const i = document.querySelector(".modal-in"); return i && i.value.trim() ? i.value.trim() : null; } }] });
  const confirmBox = title => modal({ title, cancelValue: false,
    buttons: [{ label: "no", value: false }, { label: "yes", primary: true, value: true }] });
  const chooseBox = (title, choices, message) => modal({ title, message, choices, cancelValue: null,
    buttons: [{ label: "cancel", value: null }] });

  // ---- HUD: clock, date, meters, XP --------------------------------------
  function pad(n) { return String(n).padStart(2, "0"); }
  function tickClock() {
    const d = new Date();
    const dd = document.getElementById("hudDate");
    const cc = document.getElementById("hudClock");
    if (dd) dd.textContent = `${pad(d.getDate())}/${pad(d.getMonth() + 1)}`;
    if (cc) cc.textContent = `${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }
  function renderMeters() {
    const m = store.get("melo_meters", { hype: 0, joy: 0, calm: 0 });
    const box = document.getElementById("meters");
    if (!box) return;
    const row = (lab, v) => `<div class="meter"><span class="lab">${lab}</span>${hearts(v)}</div>`;
    box.innerHTML = row("HYPE", m.hype) + row("JOY", m.joy) + row("CALM", m.calm);
  }
  function renderXP() {
    const xp = store.get("melo_xp", 0);
    const lvl = Math.floor(xp / 150) + 1, into = xp % 150;
    const L = document.getElementById("hudLevel"), X = document.getElementById("hudXp"), F = document.getElementById("xpFill");
    if (L) L.textContent = pad(lvl); if (X) X.textContent = xp;
    if (F) F.style.width = (into / 150 * 100) + "%";
    const bat = document.getElementById("hudBattery");
    if (bat) { const bars = 1 + Math.round(into / 150 * 2); [...bat.children].forEach((b, i) => b.classList.toggle("off", i >= bars)); }
  }
  function addXP(amount) {
    const before = store.get("melo_xp", 0);
    const after = before + amount;
    store.set("melo_xp", after);
    if (Math.floor(after / 150) > Math.floor(before / 150)) SFX.level();
    renderXP();
  }
  function setMeters(m) { store.set("melo_meters", m); renderMeters(); }

  // ---- sidebar ------------------------------------------------------------
  const NAV = [
    { route: "mix", go: "mode", icon: "cassette", label: "mix" },
    { route: "stash", icon: "folder", label: "stash" },
    { route: "orbit", icon: "planet", label: "orbit" },
    { route: "people", icon: "friends", label: "people" },
  ];
  // bitmap -> <rect> grid for cells matching `ch`
  function bmpRects(rows, ch = "1") {
    let r = "";
    for (let y = 0; y < rows.length; y++) { const row = rows[y]; for (let x = 0; x < row.length; x++) if (row[x] === ch) r += `<rect x="${x}" y="${y}" width="1" height="1"/>`; }
    return r;
  }
  // pink forward-facing cat for the sidebar mascot (outline=3, body=1, eyes=2)
  function mascotSVG() {
    const m = window.CAT_MASCOT;
    if (!m) return "";
    return `<svg class="mascot" viewBox="0 0 ${m.w} ${m.h}" shape-rendering="crispEdges">
      <g fill="var(--ink)">${bmpRects(m.rows, "3")}</g>
      <g fill="var(--pink)">${bmpRects(m.rows, "1")}</g>
      <g class="eye" fill="#fff">${bmpRects(m.rows, "2")}</g></svg>`;
  }
  // every person gets their own colour of the mascot cat (stable per username)
  function hue(name) { let h = 0; for (const c of String(name)) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
  function userCat(name, cls = "ucat") {
    const m = window.CAT_MASCOT;
    if (!m) return "";
    const head = m.rows.slice(0, 19);   // just the head + shoulders for avatars
    return `<svg class="${cls}" viewBox="0 0 ${m.w} 19" shape-rendering="crispEdges" aria-hidden="true">
      <g fill="var(--ink)">${bmpRects(head, "3")}</g>
      <g fill="hsl(${hue(name)} 55% 62%)">${bmpRects(head, "1")}</g>
      <g fill="#fff">${bmpRects(head, "2")}</g></svg>`;
  }

  // pixel radar: axes[] + series [{values:[0..1], color, label}]
  function radarSVG(axes, series, size = 260) {
    const n = axes.length, R = 100, C = 130, pt = (i, r) => {
      const a = -Math.PI / 2 + i * 2 * Math.PI / n;
      return [C + Math.cos(a) * r, C + Math.sin(a) * r];
    };
    const ring = f => axes.map((_, i) => pt(i, R * f).map(v => v.toFixed(1)).join(",")).join(" ");
    const grid = [0.25, 0.5, 0.75, 1].map(f =>
      `<polygon points="${ring(f)}" fill="none" stroke="var(--ink)" stroke-opacity=".18" stroke-width="1.5"/>`).join("");
    const spokes = axes.map((a, i) => {
      const [x, y] = pt(i, R), [lx, ly] = pt(i, R + 18);
      return `<line x1="${C}" y1="${C}" x2="${x}" y2="${y}" stroke="var(--ink)" stroke-opacity=".18"/>
        <text x="${lx}" y="${ly}" text-anchor="middle" dominant-baseline="middle" class="rad-lab">${esc(a)}</text>`;
    }).join("");
    const shapes = series.map(s => {
      const pts = s.values.map((v, i) => pt(i, R * Math.max(0.04, Math.min(1, v))).map(q => q.toFixed(1)).join(",")).join(" ");
      return `<polygon points="${pts}" fill="${s.color}" fill-opacity=".28" stroke="${s.color}" stroke-width="3" stroke-linejoin="bevel"/>` +
        s.values.map((v, i) => { const [x, y] = pt(i, R * Math.max(0.04, Math.min(1, v)));
          return `<rect x="${(x - 4).toFixed(1)}" y="${(y - 4).toFixed(1)}" width="8" height="8" fill="${s.color}" stroke="var(--ink)" stroke-width="1.5"/>`; }).join("");
    }).join("");
    return `<svg class="radar" viewBox="-34 -6 328 272" width="${Math.round(size * 1.26)}" height="${size}" role="img"
      aria-label="${esc(series.map(s => s.label).join(" vs "))} taste radar">${grid}${spokes}${shapes}</svg>`;
  }

  function buildSidebar(active) {
    const el2 = document.getElementById("sidebar");
    if (!el2) return;
    if (!me) { el2.innerHTML = `<div class="mascot-wrap">${mascotSVG()}</div>`; return; }
    el2.innerHTML = NAV.map(n => `
      <button class="navbtn ${n.route === active ? "active" : ""}" data-route="${n.go || n.route}">
        <span class="ic" style="font-size:24px">${icon(n.icon)}</span>${n.label}</button>`).join("") +
      `<div class="mascot-wrap">${mascotSVG()}</div>`;
    el2.querySelectorAll(".navbtn").forEach(b => b.onclick = () => { SFX.blip(); location.hash = "#/" + b.dataset.route; });
  }

  // ---- HUD cat parade (little black cats strolling left -> right) --------
  function buildParade() {
    const box = document.getElementById("catParade");
    if (!box || !window.CAT_SPRITES || !window.CAT_SPRITES.length) return;
    const S = window.CAT_SPRITES, N = 16, HPX = 28;   // every cat the same height
    // random order, never the same cat twice in a row (incl. the loop seam)
    const order = [];
    let prev = -1;
    for (let i = 0; i < N; i++) {
      let k;
      do { k = Math.floor(Math.random() * S.length); }
      while (S.length > 1 && (k === prev || (i === N - 1 && k === order[0])));
      order.push(k); prev = k;
    }
    const one = sp => {
      const w = Math.round(HPX * sp.w / sp.h);
      return `<span class="pslot"><svg class="pcat" viewBox="0 0 ${sp.w} ${sp.h}" width="${w}" height="${HPX}" shape-rendering="crispEdges">${bmpRects(sp.rows)}</svg></span>`;
    };
    const html = order.map(k => one(S[k])).join("");
    box.innerHTML = `<div class="cat-track">${html}${html}</div>`;
  }

  // ---- router -------------------------------------------------------------
  // start (splash) -> auth (if logged out) -> mode -> mix (artists -> vibe -> playlist)
  const pages = {};
  function current() { return (location.hash.replace(/^#\//, "") || "start").split("?")[0].split("/")[0]; }
  function routeArg() { return decodeURIComponent((location.hash.replace(/^#\//, "").split("?")[0].split("/").slice(1).join("/")) || ""); }
  const PUBLIC = new Set(["start", "auth"]);
  let leaveFns = [];
  function onLeave(fn) { leaveFns.push(fn); }
  async function route() {
    let name = current();
    if (!me && !PUBLIC.has(name)) { location.hash = "#/auth"; return; }
    if (me && name === "auth") { location.hash = "#/mode"; return; }
    leaveFns.forEach(f => { try { f(); } catch {} });
    leaveFns = [];
    const splash = document.getElementById("splash");
    const isSplash = name === "start";
    document.body.classList.toggle("is-splash", isSplash);
    if (isSplash) { await pages.start(splash); return; }
    splash.innerHTML = "";
    const view = document.getElementById("view");
    buildSidebar(name === "mode" ? "mix" : (name === "u" || name === "compare") ? "people" : name);
    const fn = pages[name] || pages.mode;
    view.innerHTML = "";
    try { await fn(view, routeArg()); } catch (e) { view.innerHTML = `<p>oops: ${esc(e.message || e)}</p>`; }
  }

  async function start() {
    tickClock(); setInterval(tickClock, 15000);
    renderMeters(); renderXP(); buildParade();
    if (await loadMe()) { renderUser(); await loadLikes(); }
    const spk = document.getElementById("spkToggle");
    if (spk) spk.onclick = () => { const on = SFX.toggle(); spk.innerHTML = on ? "🔊" : "🔇"; spk.title = on ? "sound on" : "sound off"; };
    window.addEventListener("hashchange", route);
    const home = document.getElementById("hudHome");
    if (home) home.onclick = () => { SFX.blip(); location.hash = "#/start"; };
    const logo = document.querySelector("#hud .title");
    if (logo) { logo.style.cursor = "pointer"; logo.title = "back to the start"; logo.onclick = () => { location.hash = "#/start"; }; }
    if (!location.hash || location.hash === "#/") location.hash = "#/start";
    else route();
  }

  return { api, store, session, icon, hearts, el, esc, setCaption, mascotBounce,
           onLogin, logout, likes, setLike, onLeave, userCat, radarSVG, get me() { return me; },
           addXP, setMeters, renderMeters, pages, start, go: r => location.hash = "#/" + r,
           promptBox, confirmBox, chooseBox };
})();
