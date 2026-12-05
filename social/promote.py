#!/usr/bin/env python3
"""Put reviewed sample renders (the social-samples release) into the posting queue.

    python3 social/promote.py 2026-12-05=earth-to-edge 2026-12-06=pillars-zoom

Each date's existing queue entry, and its video, are replaced. Runs inside GitHub
Actions (needs gh with a token that can write releases).
"""
import datetime, json, os, subprocess, sys

REPO = os.environ.get("GITHUB_REPOSITORY", "benland1/Cosmos-Atlas")
HERE = os.path.dirname(os.path.abspath(__file__))


def sh(*a, check=True):
    r = subprocess.run(a, capture_output=True, text=True)
    if check and r.returncode:
        raise SystemExit(f"{' '.join(a[:5])}: {r.stderr.strip()[:400]}")
    return r


def main(pairs):
    cat = json.load(open(os.path.join(HERE, "catalog.json")))
    work = "promote-work"; os.makedirs(work, exist_ok=True)
    sh("gh", "release", "download", "social", "-R", REPO, "-p", "queue.json", "-D", work, "--clobber")
    q = json.load(open(os.path.join(work, "queue.json")))
    for pair in pairs:
        date, cid = pair.split("=")
        c = cat["clips"][cid]
        sh("gh", "release", "download", "social-samples", "-R", REPO, "-p", f"sample_{cid}.mp4", "-D", work, "--clobber")
        name = f"{date}_{cid}.mp4"
        os.replace(os.path.join(work, f"sample_{cid}.mp4"), os.path.join(work, name))
        secs = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                        os.path.join(work, name)).stdout.strip())
        for old in [i for i in q["items"] if i["date"] == date]:
            if old.get("file") and old["file"] != name:
                sh("gh", "release", "delete-asset", "social", old["file"], "-R", REPO, "-y", check=False)
            q["items"].remove(old)
        sh("gh", "release", "upload", "social", os.path.join(work, name), "-R", REPO, "--clobber")
        tags = " ".join(dict.fromkeys(c.get("tags", []) + cat["base_tags"]))
        q["items"].append({"date": date, "id": cid, "hook": c["hooks"][0], "title": cid, "style": "screen",
                           "caption": f"{c['caption']}\n\n{cat['cta']}\n\n{tags}",
                           "url": f"https://github.com/{REPO}/releases/download/social/{name}", "file": name,
                           "seconds": round(secs, 2), "bytes": os.path.getsize(os.path.join(work, name)), "use": 1,
                           "rendered_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                           "render_minutes": None, "promoted": True})
        print(f"{date}: {cid} ({secs:.1f}s)")
    q["items"].sort(key=lambda i: i["date"])
    used = {i["id"] for i in q["items"]}
    q["catalog"] = {"total": len(cat["order"]), "never_used": len([x for x in cat["order"] if x not in used])}
    q["updated"] = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    p = os.path.join(work, "queue.json")
    json.dump(q, open(p, "w"), indent=1, ensure_ascii=False)
    sh("gh", "release", "upload", "social", p, "-R", REPO, "--clobber")
    for i in q["items"]:
        print(i["date"], i["id"], i.get("file"))


if __name__ == "__main__":
    main(sys.argv[1:])
