#!/usr/bin/env python3
"""Cross-post a finished reel to YouTube Shorts (YouTube Data API v3, free quota: ~6 uploads/day).

CI:     python -m automation.youtube_publisher --topic <id>     (no-op when the secrets aren't set)
Setup:  python -m automation.youtube_publisher --auth           (one time, on your laptop: prints the refresh token)

Env: YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN, optional YOUTUBE_PRIVACY (public).
"""
import argparse
import http.server
import json
import logging
import os
import sys
import urllib.parse
import webbrowser
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation.topic_queue import TopicQueue  # noqa: E402
from automation.viral_captions import ViralCaptionGenerator  # noqa: E402

log = logging.getLogger("viral_reels.youtube")
TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def configured() -> bool:
    return all(_env(k) for k in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN"))


def access_token() -> str:
    r = requests.post(TOKEN_URL, timeout=30, data={
        "client_id": _env("YOUTUBE_CLIENT_ID"), "client_secret": _env("YOUTUBE_CLIENT_SECRET"),
        "refresh_token": _env("YOUTUBE_REFRESH_TOKEN"), "grant_type": "refresh_token"})
    if r.status_code != 200:
        raise RuntimeError(f"YouTube token refresh failed ({r.status_code}): {r.text[:300]} — "
                           "re-run `python -m automation.youtube_publisher --auth` and update YOUTUBE_REFRESH_TOKEN")
    return r.json()["access_token"]


def metadata(topic: dict) -> dict:
    tags = [t.lstrip("#") for t in topic.get("niche_tags") or []]
    title = (topic.get("title") or topic["id"].replace("_", " ")).strip()
    title = title[:100 - len(" #Shorts")] + " #Shorts"
    desc = ViralCaptionGenerator.generate(topic_title=topic["title"], hook=topic.get("hook", ""),
                                          bullet_points=topic.get("bullets") or [], niche_tags=topic.get("niche_tags"))
    body, _, tagline = desc.rpartition("\n.\n")  # Instagram puts its hashtag block after the dots
    keep = [h for h in tagline.split() if h.startswith("#") and "reel" not in h.lower() and h != "#ExplorePage"]
    body = (body or desc).rstrip(".\n ").replace("Follow @curio__motion for", "Subscribe for").replace("@curio__motion", "")
    body = body.replace("this reel", "this Short").replace("Save this", "Like this")
    desc = (body + "\n\n" + " ".join(["#Shorts"] + keep[:9]))[:4900]  # >15 hashtags and YouTube ignores them all
    return {"snippet": {"title": title, "description": desc, "tags": tags + ["shorts", "3d animation", "engineering"],
                        "categoryId": "28"},  # Science & Technology
            "status": {"privacyStatus": _env("YOUTUBE_PRIVACY") or "public", "selfDeclaredMadeForKids": False}}


def upload(video: Path, meta: dict) -> str:
    """Resumable upload in one PUT (reels are < 50 MB). Returns the video id."""
    tok = access_token()
    size = video.stat().st_size
    r = requests.post(UPLOAD_URL, timeout=60, json=meta, headers={
        "Authorization": f"Bearer {tok}", "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    if r.status_code != 200:
        raise RuntimeError(f"YouTube upload init failed ({r.status_code}): {r.text[:500]}")
    with video.open("rb") as f:
        up = requests.put(r.headers["Location"], data=f, timeout=900,
                          headers={"Authorization": f"Bearer {tok}", "Content-Type": "video/mp4"})
    if up.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload failed ({up.status_code}): {up.text[:500]}")
    return up.json()["id"]


def publish(topic_id: str) -> int:
    if not configured():
        log.info("YouTube secrets not set; skipping the Shorts cross-post.")
        return 0
    q = TopicQueue()
    topics = q.load_topics()
    topic = next((t for t in topics if t.get("id") == topic_id), None)
    if not topic:
        log.error("topic %s not in the queue", topic_id)
        return 1
    if topic.get("youtube_url"):
        log.info("already on YouTube: %s", topic["youtube_url"])
        return 0
    video = ROOT / "export" / f"{topic_id}_reel.mp4"
    if not video.exists() and topic.get("video_path"):
        video = ROOT / topic["video_path"]
    if not video.exists():
        log.error("no rendered reel at %s", video)
        return 1
    vid = upload(video, metadata(topic))
    url = f"https://youtube.com/shorts/{vid}"
    for t in topics:
        if t.get("id") == topic_id:
            t["youtube_url"] = url
    q.save_topics(topics)
    log.info("🎉 Posted to YouTube Shorts: %s", url)
    return 0


def auth() -> None:
    """One-time consent on your laptop -> prints the refresh token to store as the YOUTUBE_REFRESH_TOKEN secret."""
    cid, secret = _env("YOUTUBE_CLIENT_ID"), _env("YOUTUBE_CLIENT_SECRET")
    if not (cid and secret):
        sys.exit("Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET in .env first (Google Cloud OAuth client, type Desktop app).")
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            got.update(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"Done - you can close this tab and return to the terminal.")

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent"})
    print("Opening the Google consent page (pick the YouTube channel to post to):\n" + url)
    webbrowser.open(url)
    srv.handle_request()
    if "code" not in got:
        sys.exit(f"No code returned: {got}")
    r = requests.post(TOKEN_URL, timeout=30, data={"code": got["code"][0], "client_id": cid, "client_secret": secret,
                                                   "redirect_uri": redirect, "grant_type": "authorization_code"})
    r.raise_for_status()
    print("\nYOUTUBE_REFRESH_TOKEN =", r.json()["refresh_token"])
    print("Store it: gh secret set YOUTUBE_REFRESH_TOKEN --repo hs16058922/viral-reels  (and add it to .env)")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default="")
    ap.add_argument("--auth", action="store_true")
    a = ap.parse_args()
    if a.auth:
        auth()
    else:
        sys.exit(publish(a.topic))
