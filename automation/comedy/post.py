#!/usr/bin/env python3
"""At each prime-time slot: post the next reel (a story, money story, horror story or quiz) to Instagram + YouTube Shorts.

    python -m automation.comedy.post --sleep 5.5   # sleep until the next slot (at most 5.5 h), then exit
    python -m automation.comedy.post [--force]     # build + post now if it's a slot (or --force)

Kill switch: while automation/PAUSED exists nothing is posted.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import os
import sys
import time
from pathlib import Path

from automation.comedy.build import HANDLE

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

log = logging.getLogger("viral_reels.comedy.post")
HISTORY = ROOT / "automation" / "published_history.json"
PAUSED = ROOT / "automation" / "PAUSED"
# UTC. India: 1:30 PM lunch scroll and 9:00 PM evening scroll (IST). Two a day: quality over volume.
SLOTS = os.getenv("POST_SLOTS_UTC", "08:00,15:30")
EARLY, LATE = dt.timedelta(minutes=1), dt.timedelta(minutes=80)
MIN_GAP = dt.timedelta(minutes=60)  # slots are >= 2 h apart; an extra post_now reel must not cost the next slot


def _slot_times(now: dt.datetime):
    for s in SLOTS.split(","):
        h, m = map(int, s.strip().split(":"))
        for day in (-1, 0, 1):
            yield (now + dt.timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)


def in_slot(now: dt.datetime) -> bool:
    return any(t - EARLY <= now <= t + LATE for t in _slot_times(now))


def last_post(history: list[dict]) -> dt.datetime | None:
    times = [dt.datetime.fromisoformat(h["published_at"][:19]).replace(tzinfo=dt.timezone.utc)
             for h in history if h.get("published_at")]
    return max(times, default=None)


def due(now: dt.datetime, history: list[dict]) -> bool:
    last = last_post(history)
    return in_slot(now) and not (last and now - last < MIN_GAP) and not PAUSED.exists()


def wait_seconds(now: dt.datetime, history: list[dict]) -> float:
    """0 when a reel is due; else until the next slot opens (skipping a window already used, so no spinning)."""
    if due(now, history):
        return 0.0
    base = now + EARLY + LATE if in_slot(now) else now
    nxt = min(t - EARLY for t in _slot_times(base) if t - EARLY > base)
    return (nxt - now).total_seconds()


def _load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def live_last_post() -> dt.datetime | None:
    """Time of the newest post on the Instagram account itself."""
    from automation.comedy.learn import _get
    data = _get(f"{os.environ['INSTAGRAM_ACCOUNT_ID']}/media", fields="timestamp", limit=1).get("data", [])
    return dt.datetime.fromisoformat(data[0]["timestamp"].replace("+0000", "+00:00")) if data else None


def caption(r: dict) -> str:
    """Title, an open question, the source and photo credits (their licences require it). Never an ask for
    likes/shares/tags/comments: Instagram stops recommending posts that ask."""
    tags = " ".join(dict.fromkeys(["#hindi", *r.get("hashtags", [])][:10]))
    credit = "\n".join(x for x in (f"स्रोत: {r['source']}" if r.get("source") else "",
                                   "Photos: " + "; ".join(r["credits"]) if r.get("credits") else "") if x)
    return "\n\n".join(x for x in (f"{r['title']} | {r['label']}", r["caption"], HANDLE, tags, credit) if x)[:2200]


def already_on_instagram(pub, first_line: str) -> str:
    """Permalink of a recent post whose caption starts with this line ('' if none). Raises if Instagram can't be
    checked: better to skip a slot than to post twice."""
    import requests
    r = requests.get(f"{pub.GRAPH_API_BASE}/{pub.ig_user_id}/media",
                     params={"fields": "caption,permalink", "limit": 30, "access_token": pub.access_token}, timeout=30)
    r.raise_for_status()
    key = " ".join(first_line.split())[:80]
    for m in r.json().get("data", []):
        if key and " ".join((m.get("caption") or "").split()).startswith(key):
            return m.get("permalink") or "(permalink unavailable)"
    return ""


def host_cover(path: str) -> str:
    """Public URL for the cover image (Instagram fetches covers by URL): the public repo's `covers` branch, which
    only ever holds the latest cover (force-pushed, so the repo doesn't grow). '' when not possible."""
    import subprocess
    import requests
    repo = os.getenv("GITHUB_REPOSITORY")
    if not (repo and Path(path).exists()):
        return ""
    name = Path(path).name
    try:
        who = {"GIT_AUTHOR_NAME": "GitHub Action Bot", "GIT_AUTHOR_EMAIL": "action@github.com",
               "GIT_COMMITTER_NAME": "GitHub Action Bot", "GIT_COMMITTER_EMAIL": "action@github.com"}
        git = lambda *a, **k: subprocess.run(["git", *a], cwd=ROOT, check=True, capture_output=True, text=True,  # noqa: E731
                                             env={**os.environ, **who}, **k).stdout.strip()
        blob = git("hash-object", "-w", path)
        tree = git("mktree", input=f"100644 blob {blob}\t{name}\n")
        commit = git("commit-tree", tree, "-m", "reel cover")
        git("push", "-f", "origin", f"{commit}:refs/heads/covers")
        url = f"https://raw.githubusercontent.com/{repo}/covers/{name}"
        for _ in range(6):
            if requests.head(url, timeout=15).status_code == 200:
                return url
            time.sleep(5)
    except Exception as e:  # noqa: BLE001 — no designed cover: Instagram uses a video frame
        log.warning("cover upload failed: %s", e)
    return ""


def post_instagram(r: dict) -> str:
    from automation.instagram_publisher import InstagramPublisher
    pub = InstagramPublisher()
    if not pub.is_configured():
        raise RuntimeError("Instagram secrets not set")
    text = caption(r)
    if live := already_on_instagram(pub, text.split("\n")[0]):  # never twice, even if the history was lost
        log.critical("already live at %s: not posting again", live)
        return live
    return pub.publish_reel(video_path_or_url=r["video"], caption=text, share_to_feed=True,
                            cover_url=host_cover(r.get("cover", "")))["permalink"]


def post_youtube(r: dict) -> str:
    from automation import youtube_publisher as yt
    if not yt.configured():
        return ""
    tags = [t.lstrip("#") for t in r.get("hashtags", [])][:12]
    meta = {"snippet": {"title": f"{r['title']} | {r['label']} #shorts"[:100], "description": f"{r['caption']}\n\n#Shorts " +
                        " ".join(r.get("hashtags", [])[:9]) + "".join(f"\n\n{x}" for x in [r.get("source"), "; ".join(r.get("credits", []))] if x), "tags": tags + ["hindi", "hindi story", "shorts"],
                        "categoryId": "24", "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": {"privacyStatus": os.getenv("YOUTUBE_PRIVACY") or "public", "selfDeclaredMadeForKids": False}}
    return f"https://youtube.com/shorts/{yt.upload(Path(r['video']), meta)}"


def told_before(r: dict, history: list[dict]) -> bool:
    """Was this reel's topic already posted? A reel built ahead of time can miss a post made minutes before it was
    built (two Roopkund reels went out 3 hours apart on 26 Dec): checked again here, against the fresh history."""
    from automation.comedy.build import load_history
    topic, posted = (r.get("made") or {}).get("topic"), {e.get("id") for e in history}
    return bool(topic) and any(m.get("topic") == topic and m.get("id") in posted and m.get("id") != r["id"]
                               for m in load_history())


def run(force: bool = False) -> int:
    history = _load_history()
    now = dt.datetime.now(dt.timezone.utc)
    if PAUSED.exists():
        log.info("posting paused (%s exists)", PAUSED.name)
        return 0
    if not force and not due(now, history):
        log.info("%s UTC: not a posting slot", f"{now:%H:%M}")
        return 0
    from automation.comedy import learn, queue
    if not force and (live := live_last_post()) and now - live < MIN_GAP:  # the history commit may have been lost
        log.info("Instagram already has a post from %s UTC: this slot is done", f"{live:%H:%M}")
        return 0
    r = queue.take()  # a reel built ahead of time: the slot doesn't depend on Gemini or a render
    while r and told_before(r, history):
        log.warning("ready reel %s retells %r, already posted: skipped", r["id"], r["made"]["topic"])
        r = queue.take()
    if not r:
        learn.refresh()  # apply the latest analytics (our reels + the niche) to this reel
        from automation.comedy.build import build
        r = build(strict=True)  # never the flat Edge voice on the channel: the slot retries rather than post it
    if r.get("made"):
        from automation.comedy.build import remember
        remember(r["made"])
    permalink = post_instagram(r)
    entry = {"id": r["id"], "title": r["title"], "permalink": permalink, "published_at": dt.datetime.utcnow().isoformat(),
             "account": HANDLE.lstrip("@"), "kind": "hindi_mix"}
    history.append(entry)
    HISTORY.write_text(json.dumps(history, indent=2, ensure_ascii=False))  # saved before YouTube: IG is the record
    try:
        entry["youtube_url"] = post_youtube(r)
        HISTORY.write_text(json.dumps(history, indent=2, ensure_ascii=False))
    except Exception as e:  # noqa: BLE001 — YouTube trouble never undoes the Instagram post
        log.error("YouTube upload failed: %s", e)
    log.info("posted %s: %s %s", r["id"], permalink, entry.get("youtube_url", ""))
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--sleep", type=float, default=0, metavar="MAX_HOURS")
    a = ap.parse_args()
    if a.sleep:
        w = min(wait_seconds(dt.datetime.now(dt.timezone.utc), _load_history()), a.sleep * 3600)
        print(f"sleeping {w / 3600:.2f} h until the next posting slot", flush=True)
        time.sleep(w)
        sys.exit(0)
    sys.exit(run(a.force))
