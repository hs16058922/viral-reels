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
            # > 1: the average viewer heard the whole punchline; < 1: they left before it landed
            "reached_punch": round(watch / info["punch_at"], 2) if info.get("punch_at") else None,
            **{k: info.get(k) for k in ("engine", "score", "place", "voices", "hook_text", "cover_text", "punchline",
                                        "seconds", "tts", "end_sound", "theme", "world")},
        })
    return rows


def by_world(rows: list[dict]) -> dict[str, dict]:
    """Average views / watch-through / shares per world, from reels older than a day (computed, not guessed)."""
    out: dict[str, dict] = {}
    for r in rows:
        if r.get("world") and r.get("age_hours", 0) >= 24:
            g = out.setdefault(r["world"], {"reels": 0, "views": 0, "watch": [], "shares": 0})
            g["reels"] += 1
            g["views"] += r["views"]
            g["shares"] += r["shares"] + r["saves"]
            if r.get("watch_through"):
                g["watch"].append(r["watch_through"])
    return {w: {"reels": g["reels"], "avg_views": round(g["views"] / g["reels"]), "shares_saves": g["shares"],
                "avg_watch_through": round(sum(g["watch"]) / len(g["watch"]), 2) if g["watch"] else None}
            for w, g in out.items()}


def world_weights() -> dict[str, float]:
    """How often each world should come up: its average views against ours overall (0.6-2.0); worlds with one
    reel or none are left to the caller's exploration bonus."""
    if not STATS.exists():
        return {}
    worlds = by_world(json.loads(STATS.read_text()))
    known = {w: g for w, g in worlds.items() if g["reels"] >= 2}
    if not known:
        return {}
    mean = sum(g["avg_views"] for g in known.values()) / len(known) or 1
    return {w: max(0.6, min(2.0, g["avg_views"] / mean)) for w, g in known.items()}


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

PER-WORLD AVERAGES, computed from the numbers above (reels older than 24 h). Trust these over impressions, and
don't draw conclusions from a world with fewer than 3 reels:
{worlds}

TOP POSTS IN THE HINDI COMEDY NICHE RIGHT NOW (likes/comments only; Instagram hides their views):
{niche}

PREVIOUS PLAYBOOK (keep what still holds, change what the numbers contradict):
{old}

KEY METRIC: reached_punch = avg watch time / second the punchline finishes. Below 1.0 the average viewer
leaves before the joke lands, and nothing else matters until that is fixed.
SMALL NUMBERS: shares and saves are 0-2 per reel; never claim a pattern "drives shares" from them. Views of
~1000-1500 are Instagram's standard first test batch: a reel only breaks out when watch-through and shares beat it.

Write tomorrow's playbook. The writer already rotates worlds (pati-patni, school, office, siblings, saas-bahu,
friends, shop, money, neighbours, afterlife...) and caps death jokes: your job is HOW to make jokes land in any
world (hooks, pacing, punchline style, character dynamics), not which single topic or joke formula to repeat (never prescribe a formula like "₹ amounts" or "bills": the
feed then turns into one joke). Never recommend
death, funerals, hospitals or one setting as the thing to lean into.
Relatability drives shares: trending_angles must be everyday Indian family/office/friends situations people
have personally lived (never crime, violence, organ trades or absurd scams), with the dark twist on top. Be concrete and evidence-based; with fewer than 5 reels of ours, lean on the niche
and comedy craft and say confidence is low. Never suggest softening the dark tone or breaking the hard limits
(no suicide/self-harm, explicit sexual content (innuendo and double meaning are fine, explicit words or acts are not), anything sexual involving kids or students, slurs, religion, caste, politics, body-shaming, real people).
Return ONLY JSON:
{{"confidence": "low|medium|high",
  "evidence": "2-3 lines: what the numbers show",
  "lean_into": ["max 6 short, concrete instructions for the joke writer, e.g. 'afterlife bureaucracy jokes hold
                 viewers 2x longer'"],
  "avoid": ["max 5 things that underperformed or feel stale"],
  "trending_angles": ["max 5 topics/situations the niche is laughing at now that we could make dark"],
  "hook_advice": "one line on what the first 2 seconds + on-screen hook text should do, for ANY joke topic
                  (never tied to one subject such as money amounts)",
  "cover_advice": "one line on cover text that makes people tap, for ANY joke topic",
  "ideal_seconds": number between 10 and 18,
  "caption_advice": "one line"}}
"""


def make_playbook(ours: list[dict], top: list[dict]) -> dict:
    old = PLAYBOOK.read_text() if PLAYBOOK.exists() else "(none yet)"
    text = llm.ask(PROMPT.format(ours=json.dumps(ours, ensure_ascii=False, indent=0) if ours else "(no reels yet)",
                                 worlds=json.dumps(by_world(ours), ensure_ascii=False) or "(none yet)",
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
    for key, label in (("lean_into", "Lean into"), ("avoid", "Avoid"), ("trending_angles", "Trending angles to make dark")):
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
