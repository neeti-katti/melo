// Stash page: saved playlists as big pixel folders (stored on the server, per account).
(function () {
  const { api, session, icon, esc, setCaption } = MELO;

  function fmtDate(ts) {
    const d = new Date(ts);
    return `${String(d.getDate()).padStart(2, "0")}/${String(d.getMonth() + 1).padStart(2, "0")}`;
  }

  MELO.pages.stash = async function (view) {
    setCaption("browsing the stash");
    let order = "new";
    let query = "";
    let selId = null;
    let all = [];
    try { all = await api.get("/api/mixes"); }
    catch (e) { view.innerHTML = `<p>couldn't load your stash: ${esc(e.message)}</p>`; return; }

    function list() {
      let items = all;
      if (query) items = items.filter(x => x.name.toLowerCase().includes(query));
      items = items.slice().sort((a, b) => order === "new" ? b.createdAt - a.createdAt : a.createdAt - b.createdAt);
      return items;
    }

    function paint() {
      const items = list();
      view.innerHTML = `
        <div class="page-title"><h1>stash</h1><span class="tag">your saved mixes</span></div>
        <div class="stash-head">
          <input class="search" id="sSearch" placeholder="search mixes..." value="${esc(query)}">
          <button class="pixel-btn" id="sSort">sort: ${order === "new" ? "newest" : "oldest"}</button>
        </div>
        <div id="sBody"></div>`;
      const body = view.querySelector("#sBody");
      if (!items.length) {
        body.innerHTML = `<div class="empty"><div class="em-mascot">😴 📁</div>
          <p>nothing here yet, go make a mix <span style="color:var(--pink)">♥</span></p>
          <button class="pixel-btn primary" id="sMake">make a mix</button></div>`;
        body.querySelector("#sMake").onclick = () => MELO.go("mix");
      } else {
        const grid = document.createElement("div");
        grid.className = "folder-grid";
        items.forEach(rec => grid.appendChild(folder(rec)));
        body.appendChild(grid);
      }
      view.querySelector("#sSearch").oninput = e => { query = e.target.value.toLowerCase(); repaintBody(); };
      view.querySelector("#sSort").onclick = () => { SFX.blip(); order = order === "new" ? "old" : "new"; paint(); };
    }
    function repaintBody() {
      // keep focus in search: only redraw the grid
      const items = list();
      const body = view.querySelector("#sBody");
      body.innerHTML = "";
      if (!items.length) { body.innerHTML = `<div class="empty"><p>no match</p></div>`; return; }
      const grid = document.createElement("div"); grid.className = "folder-grid";
      items.forEach(rec => grid.appendChild(folder(rec)));
      body.appendChild(grid);
    }

    function folder(rec) {
      const fs = rec.folderStyle || { color: "pink", sticker: "sun", badge: "spark" };
      const f = MELO.el(`<div class="folder ${selId === rec.id ? "sel" : ""}" tabindex="0">
        <div class="glyph fcolor-${fs.color}">
          <span class="fsticker">${icon(fs.sticker)}</span>
          <span class="fbadge">${icon(fs.badge)}</span>
        </div>
        <div class="fname" title="${esc(rec.name)}">${esc(rec.name)}</div>
        <div class="fdate">${fmtDate(rec.createdAt)} &middot; ${rec.tracks.length} songs
          &middot; <span class="fvis" title="${rec.isPublic ? "friends can see this mix" : "only you can see this mix"}">${rec.isPublic ? "public" : "🔒 private"}</span></div>
        <div class="fmenu">
          <button data-a="open">open</button>
          <button data-a="orbit">orbit</button>
          <button data-a="rename">rename</button>
          <button data-a="vis">${rec.isPublic ? "hide" : "share"}</button>
          <button data-a="del">delete</button>
        </div></div>`);
      const open = () => { SFX.blip(); session.set("melo_last", rec); MELO.renderResult(view, rec, { fromStash: true }); };
      f.onclick = () => { selId = rec.id; view.querySelectorAll(".folder").forEach(x => x.classList.remove("sel")); f.classList.add("sel"); };
      f.ondblclick = open;
      f.onkeydown = e => { if (e.key === "Enter") open(); };
      f.querySelectorAll(".fmenu button").forEach(b => b.onclick = async e => {
        e.stopPropagation();
        const a = b.dataset.a;
        if (a === "open") open();
        else if (a === "orbit") { session.set("melo_last", rec); MELO.go("orbit"); }
        try {
          if (a === "rename") {
            const nn = await MELO.promptBox("rename mix:", rec.name);
            if (nn) { Object.assign(rec, await api.patch("/api/mixes/" + rec.id, { name: nn })); paint(); }
          } else if (a === "vis") {
            Object.assign(rec, await api.patch("/api/mixes/" + rec.id, { is_public: !rec.isPublic }));
            setCaption(rec.isPublic ? `"${rec.name}" is visible to friends` : `"${rec.name}" is private now`);
            paint();
          } else if (a === "del") {
            if (await MELO.confirmBox(`delete "${rec.name}"?`)) {
              await api.del("/api/mixes/" + rec.id);
              all = all.filter(x => x.id !== rec.id);
              if (session.get("melo_last", {}).id === rec.id) sessionStorage.removeItem("melo_last");
              paint();
            }
          }
        } catch (err) { setCaption(err.message); }
      });
      return f;
    }

    paint();
  };
})();
