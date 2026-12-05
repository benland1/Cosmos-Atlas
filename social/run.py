#!/usr/bin/env python3
"""Daily driver: keep the next few days of Cosmos Atlas social clips rendered.

For each of the next DAYS dates (America/Los_Angeles) that has no clip yet, pick
the next unused clip from catalog.json, render it, upload it to the GitHub
release `social`, and record it in queue.json (also on that release). The n8n
workflow reads queue.json and posts the entry for today.

Nothing here posts anything; it only renders and publishes files.
"""
import argparse, datetime, http.server, json, os, socketserver, subprocess, sys, threading, time, traceback
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import capture  # noqa: E402
import screen  # noqa: E402

TAG = "social"
TZ = ZoneInfo("America/Los_Angeles")
KEEP_DAYS = 21          # videos older than this are removed from the release (their queue rows stay, for the no-repeat rule)
REPO = os.environ.get("GITHUB_REPOSITORY", "benland1/Cosmos-Atlas")


def sh(*a, check=True, **kw):
    r = subprocess.run(a, capture_output=True, text=True, **kw)
    if check and r.returncode != 0:
        raise RuntimeError(f"{' '.join(a[:4])}… failed: {r.stderr.strip()[:400]}")
    return r


def serve():
    class Q(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k): super().__init__(*a, directory=ROOT, **k)
        def log_message(self, *a): pass
    class S(socketserver.ThreadingMixIn, socketserver.TCPServer):
        allow_reuse_address = True; daemon_threads = True
    srv = S(("127.0.0.1", 0), Q)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/index.html"


def load_queue(work):
    if sh("gh", "release", "view", TAG, "-R", REPO, check=False).returncode != 0:
        sh("gh", "release", "create", TAG, "-R", REPO, "--title", "Social clips",
           "--notes", "Daily vertical clips for the Cosmos Atlas social accounts, and queue.json, the list the posting workflow reads. Made by .github/workflows/social.yml.",
           "--latest=false")
    r = sh("gh", "release", "download", TAG, "-R", REPO, "-p", "queue.json", "-D", work, "--clobber", check=False)
    p = os.path.join(work, "queue.json")
    if r.returncode == 0 and os.path.exists(p):
        return json.load(open(p))
    return {"version": 1, "items": [], "failures": []}


def save_queue(q, work, cat):
    used = {i["id"] for i in q["items"]}
    q["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    q["catalog"] = {"total": len(cat["order"]), "never_used": len([c for c in cat["order"] if c not in used])}
    q["failures"] = q.get("failures", [])[-30:]
    p = os.path.join(work, "queue.json")
    json.dump(q, open(p, "w"), indent=1, ensure_ascii=False)
    sh("gh", "release", "upload", TAG, p, "-R", REPO, "--clobber")


def pick(cat, q, skip):
    """Least-used clip first, then catalogue order: nothing repeats until everything has run once."""
    uses = {}
    for it in q["items"]:
        uses[it["id"]] = uses.get(it["id"], 0) + 1
    recent = [it["id"] for it in sorted(q["items"], key=lambda x: x["date"])[-10:]]
    cands = [c for c in cat["order"] if c in cat["clips"] and c not in skip and c not in recent]
    if not cands:
        return None, 0
    cid = min(cands, key=lambda c: (uses.get(c, 0), cat["order"].index(c)))
    return cid, uses.get(cid, 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3, help="how many days ahead to keep ready, counting today")
    ap.add_argument("--max-renders", type=int, default=3)
    ap.add_argument("--clip", help="force this clip id for the first missing date")
    ap.add_argument("--work", default=os.path.join(ROOT, ".social-work"))
    a = ap.parse_args()
    os.makedirs(a.work, exist_ok=True)
    cat = json.load(open(os.path.join(HERE, "catalog.json")))
    q = load_queue(a.work)
    today = datetime.datetime.now(TZ).date()
    have = {i["date"] for i in q["items"]}
    missing = [d for d in ((today + datetime.timedelta(days=k)).isoformat() for k in range(a.days)) if d not in have]
    print(f"today {today} · ready {sorted(d for d in have if d >= today.isoformat())} · to render {missing}", flush=True)
    site = serve()
    made, errors = [], []
    for date in missing[: a.max_renders]:
        skip, done = set(), False
        for attempt in range(3):                      # a clip that will not render is skipped for the next one
            cid, n_used = (a.clip, 0) if (a.clip and not made and attempt == 0) else pick(cat, q, skip)
            if not cid:
                errors.append(f"{date}: no clip left to pick"); break
            c = cat["clips"][cid]
            hook = c["hooks"][n_used % len(c["hooks"])]
            spec = dict(c["spec"], hook=hook, name=cid)
            name = f"{date}_{cid}.mp4"
            out = os.path.join(a.work, name)
            try:
                t0 = time.time()
                if spec.get("type") == "screen":
                    meta = screen.render(spec["scene"], out, site, hook=hook)
                else:
                    meta = capture.render(spec, out, site, 2, "swiftshader")
                if not (12 <= meta["seconds"] <= 46):
                    raise RuntimeError(f"clip is {meta['seconds']}s, outside 12–46 s")
                if meta["bytes"] < 400_000:
                    raise RuntimeError("clip file is implausibly small")
                sh("gh", "release", "upload", TAG, out, "-R", REPO, "--clobber")
                tags = " ".join(dict.fromkeys(c.get("tags", []) + cat["base_tags"]))
                q["items"].append({
                    "date": date, "id": cid, "hook": hook, "title": meta.get("title") or cid, "style": spec.get("type", "doc"),
                    "caption": f"{c['caption']}\n\n{cat['cta']}\n\n{tags}",
                    "url": f"https://github.com/{REPO}/releases/download/{TAG}/{name}", "file": name,
                    "seconds": meta["seconds"], "bytes": meta["bytes"], "use": n_used + 1,
                    "rendered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                    "render_minutes": round((time.time() - t0) / 60, 1)})
                save_queue(q, a.work, cat)
                made.append(f"{date}: {cid} ({meta['seconds']}s)")
                done = True
                break
            except BaseException as e:               # SystemExit from capture included
                if isinstance(e, KeyboardInterrupt):
                    raise
                traceback.print_exc()
                q.setdefault("failures", []).append({"date": date, "id": cid, "error": str(e)[:300],
                                                      "at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")})
                skip.add(cid)
        if not done:
            errors.append(f"{date}: could not render a clip")
    # prune old videos
    cutoff = (today - datetime.timedelta(days=KEEP_DAYS)).isoformat()
    for it in q["items"]:
        if it["date"] < cutoff and it.get("file"):
            sh("gh", "release", "delete-asset", TAG, it["file"], "-R", REPO, "-y", check=False)
            it["file"] = None; it["url"] = None
    save_queue(q, a.work, cat)
    summary = ["## Cosmos Atlas social clips", "", f"Rendered: {made or 'nothing needed'}", f"Problems: {errors or 'none'}",
               f"Catalogue: {q['catalog']['never_used']} of {q['catalog']['total']} clips not yet used"]
    print("\n".join(summary), flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write("\n".join(summary) + "\n")
    still = [d for d in missing if d not in {i["date"] for i in q["items"]}]
    if errors or (still and today.isoformat() in still):
        sys.exit(1)


if __name__ == "__main__":
    main()
