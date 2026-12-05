/* Virtual clock for frame-exact capture of Cosmos Atlas.
   Until __VC.freeze() everything is real time. After it, time only moves when
   __VC.step(ms) is called: timers, requestAnimationFrame, performance.now and
   Date all follow the virtual clock, so a slow renderer still yields a smooth
   30 fps film. Audio elements never really play: each play() is logged as a cue
   (the soundtrack is rebuilt from the cues with ffmpeg) and "ended" fires on
   the virtual clock after the file's known duration. */
(() => {
  const R = { now: performance.now.bind(performance), dnow: Date.now.bind(Date),
    st: window.setTimeout.bind(window), ct: window.clearTimeout.bind(window),
    si: window.setInterval.bind(window), ci: window.clearInterval.bind(window),
    raf: window.requestAnimationFrame.bind(window), caf: window.cancelAnimationFrame.bind(window), D: Date };
  const VC = { frozen: false, t: 0, d0: 0, timers: new Map(), rafs: new Map(), id: 1e9, cues: [], dur: {}, t0: 0, R };
  window.__VC = VC;
  performance.now = () => VC.frozen ? VC.t : R.now();
  class VDate extends R.D {
    constructor(...a) { if (a.length === 0 && VC.frozen) super(VC.d0 + VC.t); else super(...a); }
    static now() { return VC.frozen ? VC.d0 + VC.t : R.dnow(); }
  }
  window.Date = VDate;
  window.setTimeout = (fn, ms, ...a) => {
    if (!VC.frozen) return R.st(fn, ms, ...a);
    const id = ++VC.id; VC.timers.set(id, { at: VC.t + Math.max(0, +ms || 0), fn, a, every: 0 }); return id;
  };
  window.setInterval = (fn, ms, ...a) => {
    if (!VC.frozen) return R.si(fn, ms, ...a);
    const id = ++VC.id; const e = Math.max(1, +ms || 0); VC.timers.set(id, { at: VC.t + e, fn, a, every: e }); return id;
  };
  window.clearTimeout = id => { if (VC.timers.delete(id)) return; R.ct(id); };
  window.clearInterval = id => { if (VC.timers.delete(id)) return; R.ci(id); };
  window.requestAnimationFrame = fn => {
    if (!VC.frozen) return R.raf(ts => { if (VC.frozen) VC.rafs.set(++VC.id, fn); else fn(ts); });
    const id = ++VC.id; VC.rafs.set(id, fn); return id;
  };
  window.cancelAnimationFrame = id => { if (VC.rafs.delete(id)) return; R.caf(id); };
  /* CSS transitions and animations run on the real clock; pin each one to the
     virtual clock so panels slide and fade at true speed in the film. */
  VC.syncAnims = () => {
    if (!document.getAnimations) return;
    for (const an of document.getAnimations()) {
      try {
        if (an.__vc == null) { an.__vc = VC.t - (an.currentTime || 0); an.pause(); }
        const ct = VC.t - an.__vc;
        const end = an.effect && an.effect.getComputedTiming ? an.effect.getComputedTiming().endTime : Infinity;
        if (isFinite(end) && ct >= end) { an.finish(); continue; }
        an.currentTime = ct;
      } catch (e) {}
    }
  };
  VC.freeze = () => { if (VC.frozen) return; VC.t = R.now(); VC.d0 = R.dnow() - VC.t; VC.frozen = true; };
  VC.step = ms => {
    const end = VC.t + ms;
    for (let guard = 0; guard < 5000; guard++) {
      let nid = 0, nt = Infinity;
      for (const [id, tm] of VC.timers) if (tm.at <= end && tm.at < nt) { nt = tm.at; nid = id; }
      if (!nid) break;
      const tm = VC.timers.get(nid);
      VC.t = Math.max(VC.t, tm.at);
      if (tm.every) tm.at += tm.every; else VC.timers.delete(nid);
      try { typeof tm.fn === 'function' && tm.fn(...tm.a); } catch (e) { console.error('[vc timer]', e && e.message); }
    }
    VC.t = end;
    VC.syncAnims();
    const fr = [...VC.rafs.values()]; VC.rafs.clear();
    for (const fn of fr) { try { fn(VC.t); } catch (e) { console.error('[vc raf]', e && e.stack || e); } }
  };
  /* ---- audio: log cues instead of playing */
  const P = HTMLMediaElement.prototype;
  const base = el => { try { return new URL(el.getAttribute("src") || el.src || el.currentSrc, location.href).pathname.replace(/^.*\/(?=(narr|music)\/)/, ''); } catch (e) { return ''; } };
  P.play = function () {
    const el = this, key = base(el), tok = el.__tok = (el.__tok || 0) + 1;
    el.__playing = true;
    const cue = { src: key, t: performance.now(), muted: !!el.muted, loop: !!el.loop, end: null };
    el.__cue = cue; VC.cues.push(cue);
    const d = VC.dur[key];
    if (d && !el.loop) window.setTimeout(() => {
      if (el.__tok !== tok || !el.__playing) return;
      el.__playing = false; cue.end = performance.now();
      try { el.dispatchEvent(new Event('ended')); } catch (e) {}
    }, d * 1000);
    else if (!d && !el.loop) window.setTimeout(() => { if (el.__tok === tok) el.dispatchEvent(new Event('error')); }, 50);
    return Promise.resolve();
  };
  P.pause = function () { if (this.__playing && this.__cue && this.__cue.end == null) this.__cue.end = performance.now(); this.__playing = false; this.__tok = (this.__tok || 0) + 1; };
  Object.defineProperty(P, 'paused', { get() { return !this.__playing; }, configurable: true });
})();
