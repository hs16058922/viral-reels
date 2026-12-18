#!/usr/bin/env python3
"""Daily learning loop: what do OUR viewers and the Hindi comedy niche reward? -> data/comedy_playbook.json.

1. Our reels: live Instagram insights (views, skip rate, watch time vs length, sends, saves, comments) joined with
   what we made (series, episode, game, pair, place, hook, length) from data/comedy_history.json.
2. The niche: top posts under Hindi comedy hashtags right now (captions + likes/comments).
3. A free Gemini model turns both into a playbook the writer, judge and stager read before every reel:
   which games / situations / hooks to lean into, what to drop, what's trending.
   Instagram ranks Reels on watch time, likes and sends (shares); sends count most for reaching new people.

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
NICHE_TAGS = [t for t in os.getenv("COMEDY_NICHE_TAGS", "desifamily,indianmom,hindicomedy,desicomedy,cartooncomedy").split(",") if t]
METRICS = "views,reach,viewers,saved,shares,comments,likes,reposts,ig_reels_avg_watch_time,reels_skip_rate"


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
            "views": views, "viewers": m.get("viewers", 0), "reach": m.get("reach", 0), "likes": m.get("likes", 0),
            "comments": m.get("comments", 0), "shares": m.get("shares", 0), "saves": m.get("saved", 0),
            "reposts": m.get("reposts", 0), "skip_rate": m.get("reels_skip_rate"), "avg_watch_s": round(watch, 1),
            "completion": round(watch / secs, 2) if secs else None,
            "sends_per_1k": round(1000 * m.get("shares", 0) / views, 2) if views else 0,
            # > 1: the average viewer heard the whole button; < 1: they left before it landed
            "reached_punch": round(watch / info["punch_at"], 2) if info.get("punch_at") else None,
            **{k: info.get(k) for k in ("series", "label", "game", "pair", "idea_family", "place", "hook_text",
                                        "cover_text", "punchline", "words", "seconds", "tts", "engine", "world")},
        })
    return rows


def by_series(rows: list[dict]) -> dict[str, dict]:
    """Per-series averages from episodes older than a day (computed, not guessed)."""
    out: dict[str, list[dict]] = {}
    for r in rows:
        if r.get("series") and r.get("age_hours", 0) >= 24:
            out.setdefault(r["series"], []).append(r)
    avg = lambda g, k: round(sum(r[k] for r in g if r.get(k) is not None) / max(1, sum(r.get(k) is not None for r in g)), 2)  # noqa: E731
    return {s: {"episodes": len(g), "avg_views": round(avg(g, "views")), "sends_per_1k": avg(g, "sends_per_1k"),
                "completion": avg(g, "completion"), "skip_rate": avg(g, "skip_rate"),
                "comments": sum(r["comments"] for r in g)} for s, g in out.items()}


def series_weights() -> dict[str, float]:
    """How often each series should come up: its average views against the others' (0.5-2.0), once it has 3
    episodes; newer series are left at 1."""
    if not STATS.exists():
        return {}
    known = {s: g for s, g in by_series(json.loads(STATS.read_text())).items() if g["episodes"] >= 3}
    if not known:
        return {}
    mean = sum(g["avg_views"] for g in known.values()) / len(known) or 1
    return {s: max(0.5, min(2.0, g["avg_views"] / mean)) for s, g in known.items()}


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


PROMPT = """You are the growth strategist for @ulti__hasi, an Instagram + YouTube Shorts channel: "बंटी का घर", a
Hindi 2D-cartoon sitcom about one desi family (Mummy, Papa, Dadi, Bunty, Khabri Aunty, a pressure cooker) in four
series: Mummy Logic, Dadi Ka Verdict, Ghar Ki Adalat (ends with no verdict) and Rishta Aaya Hai (a serial).
How Instagram ranks Reels: watch time, likes and sends (shares); sends count most for reaching non-followers.
skip_rate = % who swipe away in the first 3 seconds (lower is better). completion = avg watch / length.
Reels younger than 24 h are still being tested: weigh them less. Reels without a series are the OLD one-off joke
format, kept only as the baseline to beat.

OUR REELS (what we made + how they did):
{ours}

PER-SERIES AVERAGES, computed from the numbers above (episodes older than 24 h). Trust these over impressions,
and draw no conclusion from a series with fewer than 3 episodes:
{series}

TOP POSTS IN THE DESI FAMILY / HINDI COMEDY NICHE RIGHT NOW (likes/comments only; Instagram hides their views):
{niche}

PREVIOUS PLAYBOOK (keep what still holds, change what the numbers contradict):
{old}

SMALL NUMBERS: shares and comments are 0-2 per reel; never claim a pattern from them alone. ~1000-1500 views is
Instagram's first test batch: a reel breaks out only when its skip rate, completion and sends beat that batch.

Write tomorrow's playbook for the writers: which kinds of GAMES and situations land (specific, true-to-life
household moments people send to their family group), what makes the first 3 seconds stop the scroll, what to drop.
Never prescribe one topic or formula to repeat; the feed must stay varied. Keep it affectionate: no innuendo,
religion, caste, region, politics, body-shaming or real people. With fewer than 5 episodes, lean on the niche and
comedy craft and say confidence is low.
Return ONLY JSON:
{{"confidence": "low|medium|high",
  "evidence": "2-3 lines: what the numbers show",
  "lean_into": ["max 6 short, concrete instructions for the writers"],
  "avoid": ["max 5 things that underperformed or feel stale"],
  "trending_angles": ["max 5 everyday household situations the niche is laughing at now"],
  "hook_advice": "one line on what the first 3 seconds and the on-screen title should do"}}
"""


def make_playbook(ours: list[dict], top: list[dict]) -> dict:
    old = PLAYBOOK.read_text() if PLAYBOOK.exists() else "(none yet)"
    text = llm.ask(PROMPT.format(ours=json.dumps(ours, ensure_ascii=False, indent=0) if ours else "(no reels yet)",
                                 series=json.dumps(by_series(ours), ensure_ascii=False) or "(none yet)",
                                 niche="\n".join(f"- #{x['tag']} {x['type']} {x['likes']} likes {x['comments']} comments: "
                                                 f"{x['caption']}" for x in top) or "(unavailable)",
                                 old=old[:3000]), temperature=0.4)
    pb = json.loads(text[text.index("{"):text.rindex("}") + 1])
    pb["updated"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
    pb["reels_analysed"] = len(ours)
    return pb


def playbook_prompt() -> str:
    """The playbook as a prompt block for the writers ('' if there's none yet)."""
    if not PLAYBOOK.exists():
        return ""
    pb = json.loads(PLAYBOOK.read_text())
    lines = [f"WHAT OUR AUDIENCE AND THE NICHE REWARD (daily analysis, confidence {pb.get('confidence', 'low')}):"]
    for key, label in (("lean_into", "Lean into"), ("avoid", "Avoid"), ("trending_angles", "Situations trending now"),
                       ("hook_advice", "First 3 seconds")):
        if pb.get(key):
            lines.append(f"{label}: " + ("; ".join(map(str, pb[key])) if isinstance(pb[key], list) else str(pb[key])))
    return "\n".join(lines) + "\n"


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
