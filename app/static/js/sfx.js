// Optional 8-bit blips via WebAudio. Off by default; HUD speaker toggles it.
window.SFX = (function () {
  let on = false, ctx = null;
  function ac() { return ctx || (ctx = new (window.AudioContext || window.webkitAudioContext)()); }
  function beep(freq, dur) {
    if (!on) return;
    try {
      const a = ac(), o = a.createOscillator(), g = a.createGain();
      o.type = "square"; o.frequency.value = freq;
      g.gain.value = 0.05; o.connect(g); g.connect(a.destination);
      o.start(); o.stop(a.currentTime + dur);
    } catch (e) {}
  }
  return {
    isOn: () => on,
    toggle() { on = !on; if (on) beep(660, 0.06); return on; },
    blip() { beep(520, 0.05); },
    pick() { beep(720, 0.06); },
    level() { beep(440, 0.08); setTimeout(() => beep(880, 0.1), 90); },
  };
})();
