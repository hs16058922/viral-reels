#!/usr/bin/env python3
"""Posting is decoupled from rendering: reel runs render whenever GitHub starts them (its cron runs hours late)
and park the finished reel as a run artifact (topic status "rendered"). This picks, at a prime-time slot, the
oldest parked reel to post, so reels go out when people scroll, not whenever a render happened to finish.

    python -m automation.post_slot [--force]   -> writes topic=<id> and run=<run id> to $GITHUB_OUTPUT
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# UTC. 13:00 = 6:30 PM India / 1 PM UK; 18:30 = midnight India / 1:30 PM US East; 23:30 = 5 AM India / 6:30 PM
# US East. Our best reels so far went out at 12:47 AM and 3:50 AM India time (US/EU daytime).
SLOTS = os.getenv("POST_SLOTS_UTC", "13:00,18:30,23:30")
EARLY, LATE = dt.timedelta(minutes=10), dt.timedelta(minutes=100)  # GitHub's cron fires late; accept a window
MIN_GAP = dt.timedelta(hours=3)  # never two posts in one slot


def in_slot(now: dt.datetime, slots: str = SLOTS) -> bool:
    for s in slots.split(","):
        h, m = map(int, s.strip().split(":"))
        for day in (-1, 0, 1):
            t = (now + dt.timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0)
            if t - EARLY <= now <= t + LATE:
                return True
    return False


def seconds_to_next_slot(now: dt.datetime, slots: str = SLOTS) -> float:
    """0 inside a slot window, else seconds until the next slot opens."""
    if in_slot(now, slots):
        return 0.0
    starts = []
    for s in slots.split(","):
        h, m = map(int, s.strip().split(":"))
        for day in (0, 1):
            t = (now + dt.timedelta(days=day)).replace(hour=h, minute=m, second=0, microsecond=0) - EARLY
            if t > now:
                starts.append(t)
    return (min(starts) - now).total_seconds()


def last_post(history: list[dict]) -> dt.datetime | None:
    times = [dt.datetime.fromisoformat(h["published_at"][:19]).replace(tzinfo=dt.timezone.utc)
             for h in history if h.get("published_at")]  # CI runners write UTC
    return max(times, default=None)


def next_reel(topics: list[dict], history: list[dict]) -> dict | None:
    done = {h["id"].lower() for h in history}
    parked = [t for t in topics if t.get("status") == "rendered" and t.get("run_id") and t["id"].lower() not in done]
    return min(parked, key=lambda t: t.get("rendered_at", 0), default=None)


def pick(now: dt.datetime, topics: list[dict], history: list[dict], force: bool = False) -> dict | None:
    if (ROOT / "automation" / "PAUSED").exists():  # channel pivot: nothing posts until this file is removed
        return None
    if not force:
        if not in_slot(now):
            return None
        last = last_post(history)
        if last and now - last < MIN_GAP:
            return None
    return next_reel(topics, history)


def wait_seconds(now: dt.datetime, topics: list[dict], history: list[dict]) -> float:
    """0 if a reel can go out now; else until the next slot opens, skipping the current window when it has
    nothing left to post (just posted, or nothing parked) so the loop never spins."""
    if pick(now, topics, history):
        return 0.0
    base = now + EARLY + LATE if in_slot(now) else now
    return (base - now).total_seconds() + seconds_to_next_slot(base)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="post now, outside the slots")
    ap.add_argument("--sleep", type=float, default=0, metavar="MAX_HOURS",
                    help="first sleep until the next slot opens (at most MAX_HOURS), then exit")
    a = ap.parse_args()
    topics = json.loads((ROOT / "automation" / "topics.json").read_text())
    history = json.loads((ROOT / "automation" / "published_history.json").read_text())
    if a.sleep:
        wait = min(wait_seconds(dt.datetime.now(dt.timezone.utc), topics, history), a.sleep * 3600)
        print(f"sleeping {wait / 3600:.2f} h until the next posting slot", flush=True)
        import time
        time.sleep(wait)
        sys.exit(0)
    now = dt.datetime.now(dt.timezone.utc)
    t = pick(now, topics, history, a.force)
    print(f"{now:%H:%M} UTC: " + (f"posting {t['id']} (run {t['run_id']})" if t else "not a posting slot / nothing parked"))
    if t and os.getenv("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"topic={t['id']}\nrun={t['run_id']}\n")
    sys.exit(0)
