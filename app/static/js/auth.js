// Auth page: log in / sign up (pixel card). On success the app opens on "mix".
(function () {
  const { api, esc, setCaption } = MELO;

  MELO.pages.auth = async function (view) {
    let tab = "login";

    function paint(err = "") {
      setCaption(tab === "login" ? "welcome back" : "nice to meet you");
      view.innerHTML = `
        <div class="auth-wrap">
          <div class="auth-card">
            <div class="auth-tabs">
              <button class="auth-tab ${tab === "login" ? "on" : ""}" data-t="login">log in</button>
              <button class="auth-tab ${tab === "signup" ? "on" : ""}" data-t="signup">sign up</button>
            </div>
            <h1 class="auth-title">${tab === "login" ? "welcome back" : "make your melo"}</h1>
            <p class="page-sub auth-sub">${tab === "login"
              ? "your stash is waiting"
              : "save your mixes, find friends, compare tastes"}</p>
            <form id="authForm" autocomplete="on" novalidate>
              <label class="auth-lab" for="aUser">username</label>
              <input class="search auth-in" id="aUser" name="username" autocomplete="username"
                     maxlength="20" spellcheck="false" autocapitalize="none" required>
              ${tab === "signup" ? `<div class="tiny auth-hint">3-20 letters, numbers, _ or .</div>` : ""}
              <label class="auth-lab" for="aPass">password</label>
              <div class="pw-row">
                <input class="search auth-in" id="aPass" name="password" type="password" maxlength="72"
                       autocomplete="${tab === "login" ? "current-password" : "new-password"}" required>
                <button type="button" class="pixel-btn pw-eye" id="aEye" title="show password">👁</button>
              </div>
              ${tab === "signup" ? `
                <div class="tiny auth-hint">at least 8 characters</div>
                <label class="auth-lab" for="aPass2">password again</label>
                <input class="search auth-in" id="aPass2" type="password" maxlength="72" autocomplete="new-password" required>` : ""}
              <div class="auth-err" id="aErr" role="alert">${esc(err)}</div>
              <button class="pixel-btn primary auth-go" id="aGo" type="submit">
                ${tab === "login" ? "log in &#9654;" : "create account &#9654;"}</button>
            </form>
          </div>
        </div>`;
      view.querySelectorAll(".auth-tab").forEach(b => b.onclick = () => {
        if (b.dataset.t !== tab) { tab = b.dataset.t; SFX.blip(); paint(); }
      });
      const pass = view.querySelector("#aPass");
      view.querySelector("#aEye").onclick = () => {
        const show = pass.type === "password";
        pass.type = show ? "text" : "password";
        const p2 = view.querySelector("#aPass2"); if (p2) p2.type = pass.type;
      };
      view.querySelector("#aUser").focus();
      view.querySelector("#authForm").onsubmit = submit;
    }

    async function submit(e) {
      e.preventDefault();
      const errBox = view.querySelector("#aErr");
      const go = view.querySelector("#aGo");
      const username = view.querySelector("#aUser").value.trim();
      const password = view.querySelector("#aPass").value;
      const p2 = view.querySelector("#aPass2");
      if (!username || !password) { errBox.textContent = "fill in both boxes"; return; }
      if (p2 && p2.value !== password) { errBox.textContent = "passwords don't match"; return; }
      go.disabled = true; errBox.textContent = "";
      try {
        const user = await api.post(tab === "login" ? "/api/auth/login" : "/api/auth/signup",
                                    { username, password });
        SFX.pick();
        await MELO.onLogin(user);
      } catch (err) {
        errBox.textContent = err.message || String(err);
        go.disabled = false;
        view.querySelector("#aPass").select();
      }
    }

    paint();
  };
})();
