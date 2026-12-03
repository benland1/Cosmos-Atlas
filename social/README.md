# Daily social clips

Every day a GitHub Action renders short vertical films of Cosmos Atlas and an n8n
workflow posts one to the Cosmos Atlas Instagram and TikTok accounts.

| Step | Where | When |
| --- | --- | --- |
| Render the next 3 days of clips | `.github/workflows/social.yml` → `social/run.py` | daily, about 1:30 am Pacific |
| Publish clips + `queue.json` | the `social` release of this repository | same run |
| Post today's clip | n8n workflow "Cosmos Atlas — Daily Short" (via Zernio) | daily, late afternoon Pacific, with two retries |

## Files

- `catalog.json`: every clip that can be made (which film and stop, two hooks, the caption, hashtags) and the posting order.
- `capture.py`: renders one clip. The page runs on a virtual clock (`vclock.js`), so the film is an exact 30 fps at 1080 × 1920 on any machine; the soundtrack is rebuilt from the recorded narration and score.
- `run.py`: picks what to render, uploads, keeps `queue.json`.

## Rules

- A clip is not used again until every clip in `catalog.json` has run once; the second time round it gets its second hook.
- Three days are always rendered ahead, so one failed night does not miss a post.
- Videos older than 21 days are deleted from the release; their rows stay in `queue.json`.

## By hand

    python3 -m pip install playwright && sudo apt-get install ffmpeg
    python3 -m http.server 8765 &                       # from the repository root
    python3 social/capture.py --out saturn.mp4 --spec '{"type":"doc","film":"tour","stop":6,"hook":"Saturn’s rings are only 10 metres thick"}'

To add a clip, add it to `clips` and to `order` in `catalog.json`.
