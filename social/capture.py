#!/usr/bin/env python3
"""Render one vertical social clip from Cosmos Atlas, frame by frame.

The page runs on a virtual clock (vclock.js), so the film is a true 30 fps at
1080 x 1920 however slow the machine's WebGL is. The app's own vertical-video
recorder composes each frame (captions, wordmark, end card); this script reads
that canvas, pipes the frames to ffmpeg, and rebuilds the soundtrack from the
narration cues the page logged plus the recorded score.

    python3 capture.py --spec clip.json --out clip.mp4 [--site URL] [--scale 2]
"""
import argparse, base64, json, os, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FPS = 30

HOOK_JS = r"""
(h) => { const M = window.__MIS__, cv = M.REC.cv; if (!cv || !h || !h.text) return;
  const ctx = cv.getContext('2d'), W = cv.width, H = cv.height, s = H / 1920;
  const a = Math.max(0, Math.min(1, h.t / 0.18, (h.dur - h.t) / 0.45)); if (a <= 0) return;
  ctx.save(); ctx.globalAlpha = a;
  const font = `800 ${Math.round(92 * s)}px ${M.REC.font || 'Inter, sans-serif'}`;
  ctx.font = font; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
  const words = h.text.split(/\s+/), lines = []; let line = '';
  for (const w of words) { const t = line ? line + ' ' + w : w;
    if (ctx.measureText(t).width > W - 150 * s && line) { lines.push(line); line = w; } else line = t; }
  if (line) lines.push(line);
  const lh = 112 * s, y0 = H * 0.30 - (lines.length - 1) * lh / 2;
  const g = ctx.createLinearGradient(0, y0 - 260 * s, 0, y0 + lines.length * lh + 200 * s);
  g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(.5, 'rgba(0,0,0,.55)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; ctx.fillRect(0, y0 - 260 * s, W, lines.length * lh + 460 * s);
  ctx.lineJoin = 'round'; ctx.lineWidth = 14 * s; ctx.strokeStyle = 'rgba(0,0,0,.85)'; ctx.fillStyle = '#ffffff';
  ctx.shadowColor = 'rgba(0,0,0,.8)'; ctx.shadowBlur = 24 * s;
  lines.forEach((l, i) => { ctx.strokeText(l, W / 2, y0 + i * lh); ctx.fillText(l, W / 2, y0 + i * lh); });
  ctx.restore(); }
"""


CAP_JS = r"""
(c) => { const M = window.__MIS__, cv = M.REC.cv; if (!cv || !c.text || c.a <= 0) return;
  const ctx = cv.getContext('2d'), W = cv.width, H = cv.height, s = H / 1920;
  const F = M.REC.font || 'Inter, sans-serif', Mo = M.REC.mono || 'monospace';
  ctx.save(); ctx.globalAlpha = Math.min(1, c.a); ctx.textAlign = 'center'; ctx.textBaseline = 'alphabetic';
  ctx.font = `600 ${Math.round(50 * s)}px ${F}`;
  const words = c.text.split(/\s+/), lines = []; let line = '';
  for (const w of words) { const t = line ? line + ' ' + w : w;
    if (ctx.measureText(t).width > W - 170 * s && line) { lines.push(line); line = w; } else line = t; }
  if (line) lines.push(line);
  const lh = 66 * s, y0 = H * 0.665;
  const g = ctx.createLinearGradient(0, y0 - 190 * s, 0, y0 + 6 * lh);
  g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(.35, 'rgba(0,0,0,.42)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; ctx.fillRect(0, y0 - 190 * s, W, 6 * lh + 190 * s);
  ctx.shadowColor = 'rgba(0,0,0,.9)'; ctx.shadowBlur = 16 * s;
  if (c.label) { ctx.font = `600 ${Math.round(27 * s)}px ${Mo}`; ctx.fillStyle = 'rgba(150,205,255,.95)';
    ctx.fillText(c.label.toUpperCase().split('').join(' '), W / 2, y0 - 84 * s); }
  ctx.font = `600 ${Math.round(50 * s)}px ${F}`; ctx.fillStyle = '#ffffff';
  ctx.lineJoin = 'round'; ctx.lineWidth = 8 * s; ctx.strokeStyle = 'rgba(0,0,0,.6)';
  lines.forEach((l, i) => { ctx.strokeText(l, W / 2, y0 + i * lh); ctx.fillText(l, W / 2, y0 + i * lh); });
  ctx.restore(); }
"""

GRAB_JS = "() => window.__MIS__.REC.cv.toDataURL('image/jpeg', 0.93).slice(23)"


def durations():
    d = {}
    for sub in ("narr", "music"):
        p = os.path.join(ROOT, sub)
        for f in sorted(os.listdir(p)):
            if f.endswith(".mp3"):
                out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                      os.path.join(p, f)], capture_output=True, text=True).stdout.strip()
                d[f"{sub}/{f}"] = float(out)
    return d


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def render(spec, out, site, scale, gl):
    dur = durations()
    tmp = tempfile.mkdtemp(prefix="cosmos-clip-")
    silent = os.path.join(tmp, "video.mp4")
    max_s = float(spec.get("max", 45))
    hook = spec.get("hook") or ""
    hook_dur = float(spec.get("hook_dur", 2.8))
    with sync_playwright() as p:
        args = ["--ignore-gpu-blocklist", "--no-sandbox", "--autoplay-policy=no-user-gesture-required",
                "--enable-unsafe-swiftshader", "--use-gl=angle", f"--use-angle={gl}",
                "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--mute-audio"]
        kw = {"headless": True, "args": args}
        if os.environ.get("CHROME_PATH"):
            kw["executable_path"] = os.environ["CHROME_PATH"]
        else:
            kw["channel"] = "chrome"
        br = p.chromium.launch(**kw)
        ctx = br.new_context(viewport={"width": 540, "height": 960}, device_scale_factor=scale)
        pg = ctx.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
        pg.on("console", lambda m: errs.append(m.text[:300]) if m.text.startswith("[vc") else None)
        pg.add_init_script(path=os.path.join(HERE, "vclock.js"))
        pg.add_init_script("document.addEventListener('DOMContentLoaded',()=>{const s=document.createElement('style');"
                           "s.textContent='#cinettl{opacity:0!important;transition:none!important}';document.head.appendChild(s)})")
        pg.goto(site, wait_until="load", timeout=180000)
        pg.wait_for_function("window.COSMOS && window.__MIS__ && window.COSMOS.W", timeout=180000)
        pg.wait_for_timeout(2500)
        pg.evaluate("()=>{const b=[...document.querySelectorAll('button')].find(x=>/begin/i.test(x.textContent)); b.click();}")
        pg.wait_for_timeout(6000)          # render loop starts, shaders warm, first textures arrive
        pg.evaluate("""async () => { await document.fonts.ready;
          await Promise.all(['400 40px Michroma', '800 40px "Exo 2"', '600 40px "Exo 2"', '400 20px "Share Tech Mono"']
            .map(f => document.fonts.load(f).catch(() => null))); }""")
        pg.evaluate("(d)=>{ window.__VC.dur = d; window.__VC.freeze(); }", dur)

        setup = pg.evaluate(r"""(spec) => { const M = window.__MIS__, C = window.COSMOS, r = {};
          if (spec.time) { C.W.time = Date.parse(spec.time); }
          if (spec.type === 'doc') {
            M.docStart(spec.film || 'tour');
            if (!M.DOC.on) return { error: 'film did not start' };
            const st = M.DOC.stops, k = spec.stop;
            if (!st[k]) return { error: 'no such stop ' + k };
            M.DOC.cur = k - 1;
            M.CINE.t = Math.max(0, st[k].ta - (spec.lead == null ? 1.4 : spec.lead));
            r.title = st[k].ttl; r.say = st[k].say; r.stops = st.length; r.pin = M.CINE.t;
          } else {
            const iss = (() => { const i = C.findSat('ISS (ZARYA)'); if (i < 0) return null; const o = C.satObject(i); return o ? o.id : null; })();
            const wall = C.cmbWallM() * 0.985;
            const K = spec.keys.map(k => Object.assign({}, k, { o: k.o === '@iss' ? (iss || 'earth') : k.o,
              d: k.d === '@wall' ? wall : (k.o === '@iss' && !iss ? 2.6e7 : k.d) }));
            M.CINE.score = false;
            C.startShot(K, spec.name || 'Cosmos Atlas');
            if (!M.CINE.on) return { error: 'shot did not start' };
            r.pin = 0; r.dur = M.CINE.dur;
          }
          return r; }""", spec)
        if setup.get("error"):
            raise SystemExit("setup failed: " + setup["error"])
        log("setup", json.dumps(setup)[:300])

        # pre-roll: hold the opening pose while textures and shaders arrive
        for i in range(24):
            pg.evaluate("(pin)=>{ const M=window.__MIS__; M.CINE.t = pin; if (M.DOC.on) { M.DOC.cur = Math.min(M.DOC.cur, %d); } window.__VC.step(1000/30); M.CINE.t = pin; }"
                        % (spec.get("stop", 0) - 1), setup["pin"])
            pg.wait_for_timeout(250)
        st = pg.evaluate(r"""(spec) => { const M = window.__MIS__;
          if (M.DOC.on) { M.DOC.cur = spec.stop - 1; }
          window.__VC.cues.length = 0;
          const W = window.COSMOS.W; W.renderer.setPixelRatio(2); if (W.composer) W.composer.setPixelRatio(2);
          const ok = M.recStart({ title: spec.name || '', kind: 'cine' });
          window.__VC.t0 = performance.now();
          const r = { ok, w: M.REC.w, h: M.REC.h };
          /* heavy scenes (the black hole tracer) render below 1080 wide and are scaled up into the frame */
          if (ok && spec.render_scale && spec.render_scale < 2) {
            W.renderer.setPixelRatio(spec.render_scale); if (W.composer) W.composer.setPixelRatio(spec.render_scale);
            window.dispatchEvent(new Event('resize'));
            W.renderer.setPixelRatio(spec.render_scale); if (W.composer) W.composer.setPixelRatio(spec.render_scale);
          }
          r.cw = W.renderer.domElement.width; r.ch = W.renderer.domElement.height;
          return r; }""", spec)
        log("recording", st)
        if not st["ok"] or st["w"] != 1080:
            raise SystemExit(f"recorder did not start at 1080x1920: {st}")

        ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(FPS),
                               "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
                               "-pix_fmt", "yuv420p", "-r", str(FPS), "-movflags", "+faststart", silent],
                              stdin=subprocess.PIPE)
        n = 0
        cap = {"text": "", "label": "", "since": 0}
        ending = False
        t_wall = time.time()
        body_end = None
        while True:
            s = pg.evaluate(r"""() => { window.__VC.step(1000/30); const M = window.__MIS__;
              return { on: M.REC.on, cur: M.DOC.cur, sp: M.DOC.speaking, cine: M.CINE.on, t: M.CINE.t, dur: M.CINE.dur,
                       line: M.DOC.on ? M.DOC.line : '', ttl: M.DOC.on ? M.DOC.ttl : '', ending: !!M.REC.ending }; }""")
            if not s["on"]:
                break
            t = n / FPS
            # captions: the narrator's current line (doc) or the scripted cards (shot)
            if spec["type"] == "doc":
                text, label = s["line"], s["ttl"]
            else:
                text, label = "", ""
                for c in spec.get("captions", []):
                    if c["at"] <= t < c["at"] + c.get("dur", 4.5):
                        text, label = c["text"], c.get("label", "")
            if text != cap["text"]:
                cap = {"text": text, "label": label, "since": t}
            if text and not s["ending"] and not (hook and t < hook_dur - 0.3 and spec["type"] != "doc"):
                pg.evaluate(CAP_JS, {"text": text, "label": label, "a": (t - cap["since"]) / 0.22 + 0.05})
            if hook and t < hook_dur:
                pg.evaluate(HOOK_JS, {"text": hook, "t": t, "dur": hook_dur})
            ff.stdin.write(base64.b64decode(pg.evaluate(GRAB_JS)))
            n += 1
            if not ending:
                if spec["type"] == "doc":
                    done = (s["cur"] == spec["stop"] and not s["sp"] and t > 6) or s["cur"] > spec["stop"] or not s["cine"]
                    if done and body_end is None:
                        body_end = t
                    stop_now = (body_end is not None and t >= body_end + float(spec.get("tail", 0.9))) or t >= max_s - 2.0
                else:
                    stop_now = t >= float(spec.get("dur", s["dur"])) - 0.2 or not s["cine"] or t >= max_s - 2.0
                if stop_now:
                    pg.evaluate("()=>window.__MIS__.recStop()")
                    ending = True
            if n % 150 == 0:
                log(f"frame {n} ({t:.1f}s) {n / (time.time() - t_wall):.2f} fps  cur={s['cur']} speaking={s['sp']}")
            if n > FPS * (max_s + 6):
                raise SystemExit("clip ran past its maximum length")
        ff.stdin.close()
        if ff.wait() != 0:
            raise SystemExit("ffmpeg (video) failed")
        cues = pg.evaluate("()=>({ cues: window.__VC.cues, t0: window.__VC.t0 })")
        br.close()
    length = n / FPS
    log(f"video: {n} frames, {length:.2f}s, page errors: {errs[:5]}")

    # ---- soundtrack
    voice = [(c["src"], (c["t"] - cues["t0"]) / 1000.0) for c in cues["cues"]
             if c["src"].startswith("narr/") and not c["muted"] and c["t"] >= cues["t0"] - 5]
    if spec["type"] == "doc" and not voice:
        raise SystemExit("no narration cues were logged")
    mus = spec.get("music") or {}
    mfile = mus.get("file") or ("music/score2.mp3" if (spec.get("film") == "fall" or spec.get("stop", 0) >= 8) else "music/score1.mp3")
    moff = float(mus.get("offset", 20))
    inputs, filt, vlabels = [], [], []
    for i, (src, at) in enumerate(voice):
        inputs += ["-i", os.path.join(ROOT, src)]
        ms = max(0, int(at * 1000))
        filt.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo,adelay={ms}|{ms}[v{i}]")
        vlabels.append(f"[v{i}]")
    mi = len(voice)
    inputs += ["-stream_loop", "-1", "-ss", str(moff), "-i", os.path.join(ROOT, mfile)]
    fade_out = max(0.1, length - 2.2)
    mchain = (f"[{mi}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{length:.3f},"
              f"afade=t=in:d=0.6,afade=t=out:st={fade_out:.3f}:d=2.2")
    if voice:
        filt.append("".join(vlabels) + f"amix=inputs={len(voice)}:normalize=0,apad=whole_dur={length:.3f},asplit=2[vx][vk]")
        filt.append(mchain + ",volume=0.75[m]")
        filt.append("[m][vk]sidechaincompress=threshold=0.02:ratio=9:attack=120:release=900[md]")
        filt.append(f"[vx][md]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.5:LRA=11,atrim=0:{length:.3f}[a]")
    else:
        filt.append(mchain + f",loudnorm=I=-15:TP=-1.5:LRA=11,atrim=0:{length:.3f}[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"] + inputs + \
        ["-i", silent, "-filter_complex", ";".join(filt), "-map", f"{mi + 1}:v", "-map", "[a]",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest", "-movflags", "+faststart", out]
    if subprocess.run(cmd).returncode != 0:
        raise SystemExit("ffmpeg (mux) failed")
    meta = {"frames": n, "seconds": round(length, 2), "voice": voice, "music": mfile, "title": setup.get("title"),
            "say": setup.get("say"), "bytes": os.path.getsize(out)}
    log("done", json.dumps(meta)[:400])
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--site", default="http://localhost:8765/index.html")
    ap.add_argument("--scale", type=float, default=2)
    ap.add_argument("--gl", default="swiftshader")
    ap.add_argument("--meta")
    a = ap.parse_args()
    spec = json.load(open(a.spec)) if os.path.exists(a.spec) else json.loads(a.spec)
    m = render(spec, a.out, a.site, a.scale, a.gl)
    if a.meta:
        json.dump(m, open(a.meta, "w"), indent=1)
