#!/usr/bin/env python3
"""Daily learning loop: what do OUR viewers and the Hindi comedy niche reward? -> data/comedy_playbook.json.

1. Our reels: live Instagram insights (views, avg watch time vs length, shares, saves, comments) joined with what
   we made (joke engine, judge score, place, voices, hook text, length) from data/comedy_history.json.
2. The niche: top posts under Hindi comedy hashtags right now (captions + likes/comments).
3. A free Gemini model turns both into a playbook the writer, judge and stager read before every reel:
   which joke engines / settings / hooks / lengths to lean into, what to drop, what's trending.
   Instagram ranks Reels mostly on watch-through, sends (shares) and saves, so those are weighted highest.

    python -m automation.comedy.learn
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation import llm  # noqa: E402

log = logging.getLogger("viral_reels.comedy.learn")
B = "https://graph.facebook.com/v21.0"
MADE = ROOT / "data" / "comedy_history.json"
POSTED = ROOT / "automation" / "published_history.json"
STATS = ROOT / "data" / "comedy_stats.json"
PLAYBOOK = ROOT / "data" / "comedy_playbook.json"
# Unique hashtags count against Instagram's 30-per-week search limit: keep this list short and stable.
NICHE_TAGS = [t for t in os.getenv("COMEDY_NICHE_TAGS", "hindijokes,darkhumour,hindicomedy,desijokes,cartooncomedy").split(",") if t]
METRICS = "views,reach,saved,shares,comments,likes,ig_reels_avg_watch_time"


def _get(path: str, **params) -> dict:
    r = requests.get(f"{B}/{path}", params={**params, "access_token": os.environ["INSTAGRAM_ACCESS_TOKEN"]}, timeout=30)
    r.raise_for_status()
    return r.json()


def our_reels() -> list[dict]:
    """Every comedy reel we posted, with live stats and what it was made of."""
    made = {m["id"]: m for m in (json.loads(MADE.read_text()) if MADE.exists() else [])}
    by_link = {p.get("permalink", "").rstrip("/"): p for p in (json.loads(POSTED.read_text()) if POSTED.exists() else [])
               if p.get("kind") == "hindi_comedy"}
    uid = os.environ["INSTAGRAM_ACCOUNT_ID"]
    rows = []
    for it in _get(f"{uid}/media", fields="id,caption,permalink,timestamp", limit=50).get("data", []):
        post = by_link.get((it.get("permalink") or "").rstrip("/"))
        if not post:
            continue
        try:
            m = {d["name"]: d["values"][0]["value"] for d in _get(f"{it['id']}/insights", metric=METRICS).get("data", [])}
        except requests.HTTPError as e:
            log.warning("insights for %s: %s", it["permalink"], e)
            continue
        info = made.get(post["id"], {})
        age_h = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(it["timestamp"].replace("+0000", "+00:00"))).total_seconds() / 3600
        views, secs = m.get("views", 0), info.get("seconds") or 0
        watch = m.get("ig_reels_avg_watch_time", 0) / 1000
        rows.append({
            "title": post.get("title"), "posted": it["timestamp"], "age_hours": round(age_h),
            "views": views, "reach": m.get("reach", 0), "likes": m.get("likes", 0), "comments": m.get("comments", 0),
            "shares": m.get("shares", 0), "saves": m.get("saved", 0), "avg_watch_s": round(watch, 1),
            "watch_through": round(watch / secs, 2) if secs else None,
            "share_rate": round(m.get("shares", 0) / views, 4) if views else 0,
            **{k: info.get(k) for k in ("engine", "score", "place", "voices", "hook_text", "cover_text", "punchline",
                                        "seconds", "tts", "end_sound", "theme")},
        })
    return rows


def niche() -> list[dict]:
    """What's winning in the Hindi comedy niche today (top posts per hashtag)."""
    uid, out = os.environ["INSTAGRAM_ACCOUNT_ID"], []
    for tag in NICHE_TAGS:
        try:
            hid = _get("ig_hashtag_search", user_id=uid, q=tag)["data"][0]["id"]
            for x in _get(f"{hid}/top_media", user_id=uid, limit=25,
                          fields="caption,like_count,comments_count,media_type,timestamp").get("data", []):
                cap = " ".join((x.get("caption") or "").split())[:220]
                if cap:
                    out.append({"tag": tag, "type": x.get("media_type"), "likes": x.get("like_count"),
                                "comments": x.get("comments_count"), "caption": cap})
        except (requests.HTTPError, KeyError, IndexError) as e:
            log.warning("niche #%s: %s", tag, str(e)[:120])
    out.sort(key=lambda x: (x["likes"] or 0) + 5 * (x["comments"] or 0), reverse=True)
    return out[:60]


PROMPT = """You are the growth strategist for @ulti__hasi, an Instagram + YouTube Shorts channel of short Hindi
2D-cartoon DARK jokes (2-3 characters, a hook, a dark punchline, a laugh track and a follow CTA).
How Instagram ranks Reels: watch-through (avg watch time / length) and replays first, then sends/shares per view,
saves, comments; likes matter least. Fresh posts (< 24 h) are still being tested by the algorithm: weigh them less.

OUR REELS (what we made + how they did):
{ours}

TOP POSTS IN THE HINDI COMEDY NICHE RIGHT NOW (likes/comments only; Instagram hides their views):
{niche}

PREVIOUS PLAYBOOK (keep what still holds, change what the numbers contradict):
{old}

Write tomorrow's playbook. Keep the channel varied: recommend several different worlds and joke engines,
never one setting for every reel (a feed of only hospital jokes loses followers even if one did well).
Relatability drives shares: trending_angles must be everyday Indian family/office/friends situations people
have personally lived (never crime, violence, organ trades or absurd scams), with the dark twist on top. Be concrete and evidence-based; with fewer than 5 reels of ours, lean on the niche
and comedy craft and say confidence is low. Never suggest softening the dark tone or breaking the hard limits
(no suicide/self-harm, sexual content, slurs, religion, caste, politics, body-shaming, real people).
Return ONLY JSON:
{{"confidence": "low|medium|high",
  "evidence": "2-3 lines: what the numbers show",
  "lean_into": ["max 6 short, concrete instructions for the joke writer, e.g. 'afterlife bureaucracy jokes hold
                 viewers 2x longer'"],
  "avoid": ["max 5 things that underperformed or feel stale"],
  "engines_ranked": ["joke engines from best to worst"],
  "trending_angles": ["max 5 topics/situations the niche is laughing at now that we could make dark"],
  "hook_advice": "one line on what the first 2 seconds + on-screen hook text should do",
  "cover_advice": "one line on cover text that makes people tap",
  "ideal_seconds": number between 12 and 35,
  "caption_advice": "one line"}}
"""


def make_playbook(ours: list[dict], top: list[dict]) -> dict:
    old = PLAYBOOK.read_text() if PLAYBOOK.exists() else "(none yet)"
    text = llm.ask(PROMPT.format(ours=json.dumps(ours, ensure_ascii=False, indent=0) if ours else "(no reels yet)",
                                 niche="\n".join(f"- #{x['tag']} {x['type']} {x['likes']} likes {x['comments']} comments: "
                                                 f"{x['caption']}" for x in top) or "(unavailable)",
                                 old=old[:3000]), temperature=0.4)
    pb = json.loads(text[text.index("{"):text.rindex("}") + 1])
    pb["updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    pb["reels_analysed"] = len(ours)
    return pb


def playbook_prompt() -> str:
    """The playbook as a prompt block for the writer/judge ('' if there's none yet)."""
    if not PLAYBOOK.exists():
        return ""
    pb = json.loads(PLAYBOOK.read_text())
    lines = [f"WHAT OUR AUDIENCE AND THE NICHE REWARD (daily analysis, confidence {pb.get('confidence', 'low')}):"]
    for key, label in (("lean_into", "Lean into"), ("avoid", "Avoid"), ("trending_angles", "Trending angles to make dark"),
                       ("engines_ranked", "Best joke engines first")):
        if pb.get(key):
            lines.append(f"{label}: " + "; ".join(map(str, pb[key])))
    lines.append("Still try one fresh idea in every batch: the algorithm also rewards novelty.")
    return "\n".join(lines) + "\n"


def advice(key: str, default: str = "") -> str:
    return str(json.loads(PLAYBOOK.read_text()).get(key) or default) if PLAYBOOK.exists() else default


def refresh(max_age_hours: float = 1) -> None:
    """Called by every posting run before it writes: re-learn from the latest stats unless the playbook is fresh.
    Never blocks a post: on any failure the last playbook is used."""
    try:
        if PLAYBOOK.exists():
            age = dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(json.loads(PLAYBOOK.read_text())["updated"])
            if age < dt.timedelta(hours=max_age_hours):
                log.info("playbook is %.1f h old: using it", age.total_seconds() / 3600)
                return
        main()
    except Exception as e:  # noqa: BLE001
        log.warning("analytics refresh failed (%s): using the last playbook", str(e)[:160])


def main() -> int:
    ours = our_reels()
    log.info("our reels with stats: %d", len(ours))
    STATS.write_text(json.dumps(ours, ensure_ascii=False, indent=1))
    top = niche()
    log.info("niche posts: %d", len(top))
    pb = make_playbook(ours, top)
    PLAYBOOK.write_text(json.dumps(pb, ensure_ascii=False, indent=1))
    log.info("playbook (%s): %s", pb.get("confidence"), json.dumps(pb, ensure_ascii=False)[:600])
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    sys.exit(main())
