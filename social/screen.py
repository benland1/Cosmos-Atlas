#!/usr/bin/env python3
"""Record cosmos.cool being used, as a 1080 x 1920 screen recording.

Each scene (scenes.py) is a script of real interactions with the live page:
taps on its buttons, typing in its search box, and camera flights through its
own shot engine. Every frame is a full screenshot of the page (the 3D view and
the interface on top of it), taken on a virtual clock (vclock.js), so the film
is a true 30 fps however slow the machine's WebGL is. A tap marker shows where
the "finger" lands. The soundtrack is the site's own score.

    python3 screen.py --scene saturn --out saturn.mp4 [--site URL]
"""
import argparse, base64, json, os, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import scenes as SCENES  # noqa: E402

FPS = 30
VW, VH, DPR = 405, 720, 1080 / 405          # a 9:16 phone; frames come out at 1080 x 1920
END_CARD = 2.4                               # seconds of end card at the close of every clip


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


# Drawn over the page and captured with it: hook text, tap marker, end card.
OVERLAY_JS = r"""
(() => {
  if (window.__ov) return;
  const css = document.createElement('style');
  css.textContent = `
  #__ov{position:fixed;inset:0;z-index:2147483000;pointer-events:none;font-family:"Exo 2",sans-serif}
  #__ov .hook{position:absolute;left:22px;right:22px;top:21%;text-align:center;color:#fff;
    font:800 31px/1.12 "Exo 2",sans-serif;letter-spacing:-.005em;
    text-shadow:0 2px 3px rgba(0,0,0,.9),0 0 26px rgba(0,0,0,.75);opacity:0}
  #__ov .tap{position:absolute;width:46px;height:46px;margin:-23px 0 0 -23px;border-radius:50%;
    background:rgba(255,255,255,.28);border:2px solid rgba(255,255,255,.9);box-shadow:0 0 18px rgba(140,200,255,.6);opacity:0}
  #__ov .end{position:absolute;inset:0;background:radial-gradient(ellipse at 50% 45%,rgba(6,12,28,.86),rgba(2,4,10,.97));
    opacity:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px}
  #__ov .end b{font:400 29px/1 Michroma,"Exo 2",sans-serif;color:#fff;letter-spacing:.02em}
  #__ov .end i{font:500 13px/1.3 "Exo 2",sans-serif;font-style:normal;color:rgba(190,215,255,.85);letter-spacing:.06em}
  #__ov .end u{text-decoration:none;font:400 10px/1 "Share Tech Mono",monospace;color:rgba(150,190,240,.7);letter-spacing:.3em;margin-top:18px}
  #hint,#toast,#install,#btnHomeScreen,.obx,#onboard{visibility:hidden!important}`;
  document.head.appendChild(css);
  const ov = document.createElement('div'); ov.id = '__ov';
  ov.innerHTML = '<div class="hook"></div><div class="tap"></div>' +
    '<div class="end"><b>cosmos.cool</b><i>the whole universe, in your browser</i><u>FREE · NO DOWNLOAD</u></div>';
  document.body.appendChild(ov);
  window.__ov = (s) => {
    const h = ov.querySelector('.hook'), t = ov.querySelector('.tap'), e = ov.querySelector('.end');
    h.textContent = s.hook || ''; h.style.opacity = s.hookA || 0;
    h.style.transform = `translateY(${(1 - Math.min(1, s.hookA || 0)) * 10}px)`;
    if (s.tap) { t.style.left = s.tap.x + 'px'; t.style.top = s.tap.y + 'px';
      const k = s.tap.age; t.style.opacity = k < 0.08 ? k / 0.08 : Math.max(0, 1 - (k - 0.08) / 0.4);
      t.style.transform = `scale(${0.72 + Math.min(1, k / 0.35) * 0.55})`; }
    else t.style.opacity = 0;
    e.style.opacity = s.end || 0;
  };
})();
"""

ACT_JS = r"""
(a) => {
  const C = window.COSMOS, M = window.__MIS__, W = C.W;
  const q = s => document.querySelector(s);
  const obj = id => {
    if (id === '@iss') { const i = C.findSat('ISS (ZARYA)'); const o = i >= 0 ? C.satObject(i) : null;
      return o || W.byId.get('sat:25544') || W.byId.get('earth'); }
    if (id === '@hubble') { const i = C.findSat('HST'); const o = i >= 0 ? C.satObject(i) : null; return o || W.byId.get('sat:20580') || W.byId.get('earth'); }
    return W.byId.get(id);
  };
  const center = el => { const r = el.getBoundingClientRect(); return { x: r.left + r.width / 2, y: r.top + r.height / 2 }; };
  if (a.kind === 'where') {                       // where a tap will land
    const el = typeof a.sel === 'string' ? q(a.sel) : null;
    if (!el) return a.xy ? { x: a.xy[0], y: a.xy[1] } : null;
    return center(el);
  }
  if (a.kind === 'tap') {
    const el = q(a.sel); if (!el) return 'missing ' + a.sel;
    el.click(); return 'ok';
  }
  if (a.kind === 'focus') { const el = q(a.sel); el.focus(); return 'ok'; }
  if (a.kind === 'typed') {
    const el = q(a.sel); el.focus(); el.value = a.text; el.dispatchEvent(new Event('input')); return 'ok';
  }
  if (a.kind === 'fly') { const o = obj(a.id); if (!o) return 'missing ' + a.id; C.flyTo(o, a.d); if (a.info) C.showInfo(o); return 'ok'; }
  if (a.kind === 'shot') {
    const K = a.keys.map(k => { const o = obj(k.o); const r = Object.assign({}, k, { o: o ? o.id : 'earth',
      d: k.d === '@wall' ? C.cmbWallM() * 0.985 : k.d });
      if (k.toward && o) {                       // camera past another object, looking back at the target
        const b = obj(k.toward);
        const va = o.getPos(new (W.camPos.constructor)()), vb = b.getPos(new (W.camPos.constructor)());
        const dx = vb.x - va.x, dy = vb.y - va.y, dz = vb.z - va.z, L = Math.hypot(dx, dy, dz) || 1;
        r.y = Math.atan2(dx / L, dz / L) + (k.dy || 0); r.p = Math.asin(dy / L) + (k.dp || 0);
        r.d = L + (k.past || 0);                 // positions are in metres
      }
      if (k.lit && o) {                          // camera on the sunlit side of the target
        const b = W.byId.get('sun');
        const va = o.getPos(new (W.camPos.constructor)()), vb = b.getPos(new (W.camPos.constructor)());
        const dx = vb.x - va.x, dy = vb.y - va.y, dz = vb.z - va.z, L = Math.hypot(dx, dy, dz) || 1;
        r.y = Math.atan2(dx / L, dz / L) + (k.dy || 0); r.p = Math.asin(dy / L) + (k.dp || 0);
      }
      if (k.behind && o) {                       // put this object behind the target, as seen by the camera
        const b = obj(k.behind);
        const va = o.getPos(new (W.camPos.constructor)()), vb = b.getPos(new (W.camPos.constructor)());
        const dx = va.x - vb.x, dy = va.y - vb.y, dz = va.z - vb.z, L = Math.hypot(dx, dy, dz) || 1;
        r.y = Math.atan2(dx / L, dz / L) + (k.dy || 0); r.p = Math.asin(dy / L) + (k.dp || 0);
      }
      return r; });
    C.CINE.score = false;
    C.startShot(K, a.name || 'cosmos.cool');
    if (!C.CINE.on) return 'shot did not start';
    if (a.hud) { document.body.classList.remove('cinema'); const c = q('#cinema'); if (c) c.classList.remove('show'); }
    if (a.orbits) W.showOrbits = true;
    return 'ok';
  }
  if (a.kind === 'js') { return String((0, eval)(a.code)); }
  if (a.kind === 'tween') { const u = a.u; return String((0, eval)('(u)=>{' + a.code + '}')(u)); }
  return 'unknown ' + a.kind;
}
"""


def render(name, out, site, dpr=None, hook=None):
    sc = dict(SCENES.get(name))
    if hook:
        sc["hook"] = hook
    dur = float(sc["dur"])
    music = sc.get("music", "music/score1.mp3")
    tmp = tempfile.mkdtemp(prefix="cosmos-screen-")
    silent = os.path.join(tmp, "video.mp4")
    acts = sorted(SCENES.expand(sc), key=lambda a: a["at"])
    tweens = [a for a in acts if a["kind"] == "tween"]
    acts = [a for a in acts if a["kind"] != "tween"]
    with sync_playwright() as p:
        args = ["--ignore-gpu-blocklist", "--no-sandbox", "--enable-unsafe-swiftshader", "--use-gl=angle",
                "--use-angle=swiftshader", "--disable-background-timer-throttling",
                "--disable-renderer-backgrounding", "--mute-audio", "--hide-scrollbars"]
        kw = {"headless": True, "args": args}
        if os.environ.get("CHROME_PATH"):
            kw["executable_path"] = os.environ["CHROME_PATH"]
        else:
            kw["channel"] = "chrome"
        br = p.chromium.launch(**kw)
        ctx = br.new_context(viewport={"width": VW, "height": VH}, device_scale_factor=DPR,
                             is_mobile=True, has_touch=True)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.add_init_script("try{localStorage.setItem('cosmos.seen','2')}catch(e){}")
        pg.add_init_script(path=os.path.join(HERE, "vclock.js"))
        pg.goto(site, wait_until="load", timeout=180000)
        pg.wait_for_function("window.COSMOS && window.__MIS__ && window.COSMOS.W", timeout=180000)
        pg.wait_for_timeout(2500)
        pg.evaluate("()=>{const b=document.querySelector('#bootenter'); if(b) b.click();}")
        pg.wait_for_timeout(6000)
        pg.evaluate("""async () => { await document.fonts.ready;
          await Promise.all(['400 40px Michroma','800 40px "Exo 2"','500 20px "Exo 2"','400 20px "Share Tech Mono"']
            .map(f => document.fonts.load(f).catch(() => null))); }""")
        pg.evaluate(OVERLAY_JS)
        if sc.get("ladder"):
            pg.add_style_tag(content="#ladder{display:block!important;position:fixed!important;left:50%!important;right:auto!important;"
                             "transform:translateX(-50%);top:62px!important;bottom:auto!important;width:236px!important;z-index:40}")
        if sc.get("quiet_labels", True):
            pg.evaluate(r"""()=>{ for (const o of window.COSMOS.W.objects) {
              const id = String(o.id || '');
              if (/^(sb|exo|exop|con):/.test(id) || /\(\d{4} [A-Z]{2}/.test(o.name || '')) o.suppressLabel = true; } }""")
        want = dpr or sc.get("dpr", 2.4)
        pg.evaluate("(d)=>{ const W=window.COSMOS.W; W.quality='high'; W.renderer.setPixelRatio(d); if (W.composer) W.composer.setPixelRatio(d); window.dispatchEvent(new Event('resize')); }", want)
        pg.evaluate("()=>{ window.__VC.freeze(); }")
        # setup (camera placement etc.), then let textures arrive while time barely moves
        if sc.get("setup"):
            r = pg.evaluate(ACT_JS, {"kind": "js", "code": sc["setup"]})
            log("setup", r)
        for i in range(int(sc.get("preroll", 40))):
            pg.evaluate("()=>window.__VC.step(1000/30)")
            pg.wait_for_timeout(200)
        # after the camera has settled: close any card the fly-to opened, unless the scene keeps it
        pg.evaluate(ACT_JS, {"kind": "js", "code": sc.get("after", "document.querySelector('#info').classList.contains('show') && document.querySelector('#infoclose').click()")})
        for i in range(12):
            pg.evaluate("()=>window.__VC.step(1000/30)")
        pg.evaluate("(d)=>{ const W=window.COSMOS.W; W.renderer.setPixelRatio(d); if (W.composer) W.composer.setPixelRatio(d); window.dispatchEvent(new Event('resize')); }", want)
        cdp = ctx.new_cdp_session(pg)

        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                               "-c:v", "mjpeg", "-i", "-", "-vf", "scale=1080:1920:flags=lanczos,setsar=1",
                               "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                               "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart", silent],
                              stdin=subprocess.PIPE)
        n, ai, tap = 0, 0, None
        frames = int(round(dur * FPS))
        t_wall = time.time()
        hook, hook_dur = sc.get("hook", ""), float(sc.get("hook_dur", 2.6))
        while n < frames:
            t = n / FPS
            while ai < len(acts) and acts[ai]["at"] <= t + 1e-6:
                a = acts[ai]; ai += 1
                if a["kind"] == "tapmark":
                    xy = pg.evaluate(ACT_JS, {"kind": "where", "sel": a.get("sel"), "xy": a.get("xy")})
                    if xy:
                        tap = {"x": xy["x"], "y": xy["y"], "t0": t}
                    continue
                r = pg.evaluate(ACT_JS, a)
                if r != "ok" and a["kind"] != "js":
                    log(f"  {t:.2f}s {a['kind']} {a.get('sel') or a.get('id') or ''}: {r}")
            for tw in tweens:
                if tw["at"] <= t <= tw["until"]:
                    u = (t - tw["at"]) / max(1e-6, tw["until"] - tw["at"])
                    u = u * u * (3 - 2 * u) if tw.get("ease", True) else u
                    pg.evaluate(ACT_JS, {"kind": "tween", "code": tw["code"], "u": u})
            pg.evaluate("()=>window.__VC.step(1000/30)")
            ha = 0.0
            if hook and t < hook_dur:
                ha = min(1, t / 0.15, (hook_dur - t) / 0.35)
            end_a = max(0.0, min(1.0, (t - (dur - END_CARD)) / 0.55))
            st = {"hook": hook, "hookA": max(0, ha), "end": end_a}
            if tap and t - tap["t0"] < 0.6:
                st["tap"] = {"x": tap["x"], "y": tap["y"], "age": t - tap["t0"]}
            pg.evaluate("(s)=>window.__ov(s)", st)
            shot = cdp.send("Page.captureScreenshot", {"format": "jpeg", "quality": 92, "fromSurface": True,
                                                       "captureBeyondViewport": False})
            ff.stdin.write(base64.b64decode(shot["data"]))
            n += 1
            if n % 150 == 0:
                log(f"frame {n}/{frames} ({t:.1f}s) {n / (time.time() - t_wall):.2f} fps")
        ff.stdin.close()
        if ff.wait() != 0:
            raise SystemExit("ffmpeg (video) failed")
        br.close()
    length = n / FPS
    log(f"video: {n} frames, {length:.2f}s, page errors: {errs[:4]}")

    # soundtrack: the site's score, faded in and out under the end card
    moff = float(sc.get("music_offset", 20))
    fade_out = max(0.1, length - 2.6)
    filt = (f"[0:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{length:.3f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d=0.4,afade=t=out:st={fade_out:.3f}:d=2.6,loudnorm=I=-14:TP=-1.5:LRA=11,"
            f"atrim=0:{length:.3f}[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-stream_loop", "-1", "-ss", str(moff), "-i",
           os.path.join(ROOT, music), "-i", silent, "-filter_complex", filt, "-map", "1:v", "-map", "[a]",
           "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out]
    if subprocess.run(cmd).returncode != 0:
        raise SystemExit("ffmpeg (mux) failed")
    meta = {"frames": n, "seconds": round(length, 2), "music": music, "bytes": os.path.getsize(out), "errors": errs[:4]}
    log("done", json.dumps(meta)[:300])
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scene", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--site", default="http://localhost:8765/index.html")
    ap.add_argument("--dpr", type=float)
    ap.add_argument("--dur", type=float, help="cut the scene short (for tests)")
    a = ap.parse_args()
    if a.dur:
        SCENES.get(a.scene)["dur"] = a.dur
    render(a.scene, a.out, a.site, a.dpr)
