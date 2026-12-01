// Mode choice: two big cards. "only my artists" or "fresh finds" -> artist picker.
(function () {
  const { session, setCaption } = MELO;

  MELO.pages.mode = async function (view) {
    setCaption("what are we brewing?");
    view.innerHTML = `
      <div class="mode-wrap">
        <div class="page-title"><h1>what kind of mix?</h1></div>
        <p class="page-sub">pick a mode. either way, you'll choose artists and type the vibe in your own words.</p>
        <div class="mode-cards">
          <button class="mode-card artists" data-m="artists">
            <div class="mc-art"><span class="rec">💿</span><span>🎤</span></div>
            <div class="mc-title">only my artists</div>
            <div class="mc-desc">a playlist made only of the artists you choose (even just one),
              with the songs that fit your vibe picked out for you.</div>
            <div class="mc-ex">e.g. arctic monkeys + "3am can't sleep"</div>
            <div class="mc-go">choose &#9654;</div>
          </button>
          <button class="mode-card fresh" data-m="fresh">
            <div class="mc-art"><span class="orbit-ring"></span><span class="dot"></span><span class="wander">✨</span></div>
            <div class="mc-title">fresh finds</div>
            <div class="mc-desc">new artists on the same vibe. turn the freshness dial to stay in
              your lane or drift a little out of bounds.</div>
            <div class="mc-ex">e.g. taylor swift + mitski + "rainy night drive"</div>
            <div class="mc-go">choose &#9654;</div>
          </button>
        </div>
      </div>`;
    view.querySelectorAll(".mode-card").forEach(c => c.onclick = () => {
      SFX.pick();
      session.set("melo_mode", c.dataset.m);
      MELO.go("mix");
    });
    view.querySelector(".mode-card").focus();
  };
})();
