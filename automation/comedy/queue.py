#!/usr/bin/env python3
"""Ready-made reels: built ahead of time and kept as assets on the GitHub release `reel-queue`, so a posting slot
only has to post. A Gemini outage or a crashed render then costs a spare reel, not a slot.

    python -m automation.comedy.queue            # top the stock up to COMEDY_QUEUE reels (default 2)
    python -m automation.comedy.queue --if-idle  # same, unless a slot opens within 30 min (the loop calls this)

Needs GITHUB_REPOSITORY + GH_TOKEN (GitHub Actions); without them it does nothing and posts build live.
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

log = logging.getLogger("viral_reels.comedy.queue")
TAG = "reel-queue"
KEEP = int(os.getenv("COMEDY_QUEUE", "2"))
EXPORT = ROOT / "export"


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args, "-R", os.environ["GITHUB_REPOSITORY"]], check=True, capture_output=True,
                          text=True, cwd=ROOT).stdout


def enabled() -> bool:
    return bool(os.getenv("GITHUB_REPOSITORY") and os.getenv("GH_TOKEN"))


def ready() -> list[str]:
    """Ids of the ready episodes, oldest first. Reels from before the series format are deleted from the stock."""
    from automation.comedy.cast import SERIES
    if not enabled():
        return []
    try:
        assets = json.loads(_gh("release", "view", TAG, "--json", "assets"))["assets"]
    except subprocess.CalledProcessError:
        return []  # no release yet
    out = []
    for a in sorted(assets, key=lambda a: a["createdAt"]):
        if a["name"].startswith(tuple(SERIES)):
            out += [a["name"][:-5]] if a["name"].endswith(".json") else []
        else:
            log.info("dropping old-format reel file %s", a["name"])
            subprocess.run(["gh", "release", "delete-asset", TAG, a["name"], "-y", "-R", os.environ["GITHUB_REPOSITORY"]],
                           capture_output=True)
    return out


def add(r: dict) -> None:
    if subprocess.run(["gh", "release", "view", TAG, "-R", os.environ["GITHUB_REPOSITORY"]], capture_output=True).returncode:
        _gh("release", "create", TAG, "--title", "Ready reels", "--prerelease",
            "--notes", "Reels built ahead of time; the posting loop takes the oldest at each slot. Managed by automation.")
    meta = EXPORT / f"{r['id']}.json"
    meta.write_text(json.dumps({**r, "video": Path(r["video"]).name, "cover": Path(r["cover"]).name}, ensure_ascii=False))
    _gh("release", "upload", TAG, r["video"], r["cover"], str(meta), "--clobber")  # the .json last: it marks the reel ready
    log.info("ready reel stored: %s", r["id"])


def take() -> dict | None:
    """The oldest ready reel, downloaded to export/ and removed from the stock (None when empty).
    Removed on take, not after posting: a reel Instagram rejects must not block every later slot."""
    for rid in ready():
        try:
            EXPORT.mkdir(exist_ok=True)
            _gh("release", "download", TAG, "-p", f"{rid}*", "-D", str(EXPORT), "--clobber")
            for name in (f"{rid}.json", f"{rid}_reel.mp4", f"{rid}_cover.jpg"):
                subprocess.run(["gh", "release", "delete-asset", TAG, name, "-y", "-R", os.environ["GITHUB_REPOSITORY"]],
                               capture_output=True)
            r = json.loads((EXPORT / f"{rid}.json").read_text())
            r["video"], r["cover"] = str(EXPORT / r["video"]), str(EXPORT / r["cover"])
            if Path(r["video"]).exists():
                log.info("posting ready reel %s", rid)
                return r
        except (subprocess.CalledProcessError, OSError, ValueError, KeyError) as e:
            log.warning("ready reel %s unusable (%s)", rid, str(e)[:160])
    return None


def fill(keep: int = KEEP) -> int:
    """Build reels until `keep` are ready (a failed build just ends this round)."""
    if not enabled():
        return 0
    from automation.comedy import learn
    from automation.comedy.build import build
    made = 0
    while len(ready()) < keep and made < keep:
        learn.refresh()
        add(build(strict=True))  # stock waits for Gemini's voices; only a live slot may use the fallback
        made += 1
    return made


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    if "--if-idle" in sys.argv:
        from automation.comedy import post
        if post.wait_seconds(dt.datetime.now(dt.timezone.utc), post._load_history()) < 1800:
            print("a slot is about to open: posting first, building later")
            sys.exit(0)
    print(f"built {fill()} ready reel(s); in stock: {len(ready())}")
