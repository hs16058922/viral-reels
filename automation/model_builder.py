#!/usr/bin/env python3
"""Model builder (its own GitHub Action, runs ahead of the reel runs): for the next queued topics, and for topics
parked because no 3D model showed them, build the device's moving CAD model and fetch a real model of it. Results
are saved in specs/generated/models_index.json, which the reel run reads, so the reel run never waits on CAD.

    python -m automation.model_builder [--limit 3] [--minutes 70]
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation.topic_queue import TopicQueue  # noqa: E402

log = logging.getLogger("viral_reels.model_builder")
INDEX = ROOT / "engine" / "studio" / "specs" / "generated" / "models_index.json"


def load_index() -> dict:
    return json.loads(INDEX.read_text()) if INDEX.exists() else {}


def run(limit: int = 3, minutes: float = 70, queue: TopicQueue | None = None) -> int:
    from engine.studio import director, kit_author

    q = queue or TopicQueue()
    topics, index = q.load_topics(), load_index()
    todo = [t for t in topics if t.get("status") == "pending" and t["id"] not in index]
    todo += [t for t in topics if t.get("status") == "needs_spec" and t["id"] not in index]
    end, done = time.time() + minutes * 60, 0
    for t in todo[:limit]:
        if time.time() > end - 15 * 60:  # a CAD build can take ~10 min: don't start one we can't finish
            break
        kit_author._TRIED.clear()  # here, every topic may build its machine
        director._DEADLINE[0] = end
        res = director.prepare_models(t, ROOT / "tmp" / "model_builder" / t["id"])
        index[t["id"]] = {k: res.get(k) for k in ("kit", "real")} | {"checked": time.strftime("%Y-%m-%d")}
        INDEX.parent.mkdir(parents=True, exist_ok=True)
        INDEX.write_text(json.dumps(index, indent=1))
        if t.get("status") == "needs_spec" and (res.get("kit") or res.get("real")):
            fresh = q.load_topics()  # the reel run may have changed the queue meanwhile
            for x in fresh:
                if x["id"] == t["id"] and x.get("status") == "needs_spec":
                    x["status"] = "pending"  # it can be shown now: back in the queue
            q.save_topics(fresh)
        log.info("models for %s: %s", t["id"], index[t["id"]])
        done += 1
    director._DEADLINE[0] = float("inf")
    return done


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=3)
    ap.add_argument("--minutes", type=float, default=70)
    a = ap.parse_args()
    print(f"built models for {run(a.limit, a.minutes)} topic(s)")
