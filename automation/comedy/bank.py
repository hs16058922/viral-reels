#!/usr/bin/env python3
"""Joke bank: Hindi jokes people are actually sharing, scraped from Amar Ujala's daily joke galleries
(https://www.amarujala.com/humour, collected there from viral WhatsApp jokes) into data/joke_bank.json.

The writer gets a few of them per reel as PREMISES to remix (new characters, a darker twist, a new punchline),
never to copy. Each reel draws from a different world, so the feed stops circling one topic.

    python -m automation.comedy.bank            # add today's galleries (+ the galleries they link to)
    python -m automation.comedy.bank --pages 200
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import logging
import random
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]
BANK = ROOT / "data" / "joke_bank.json"
SITE = "https://www.amarujala.com"
log = logging.getLogger("viral_reels.comedy.bank")
UA = {"User-Agent": "Mozilla/5.0 (compatible; joke-bank/1.0)"}
GALLERY = re.compile(r'/photo-gallery/humour/[a-z0-9-]+')
SLIDE = re.compile(r'id="image_caption_\d+"[^>]*>(.*?)</div>', re.S)
LINE = re.compile(r"^\s*([^\-–:]{1,25}?)\s*[-–:]\s*(.+)$")  # "डॉक्टर - आपको क्या तकलीफ है?"

# World of a joke, from the gallery's url slug (Amar Ujala files every gallery under one).
WORLDS = {
    "pati_patni": ("husband-wife", "pati-patni", "wife", "husband"),
    "school": ("teacher", "student", "school", "exam"),
    "doctor": ("doctor", "patient"),
    "office": ("boss", "office", "employee", "interview"),
    "family": ("father-son", "baap-beta", "dad", "mother", "maa", "papa", "family"),
    "siblings": ("brother-sister", "sibling", "bhai", "behan"),
    "saas_bahu": ("saas", "bahu", "devrani", "jethani", "nanad", "bhabhi", "devar", "jija", "sali", "sasur"),
    "love": ("boyfriend", "girlfriend", "love", "dating", "shadi", "marriage"),
    "friends": ("friend", "dost"),
    "police_chor": ("police", "chor", "thief", "judge", "court"),
    "shop": ("shopkeeper", "customer", "dukandar", "doodhwala", "sabzi", "maid", "naukar", "waiter"),
    "kids": ("kid", "child", "bachcha", "pappu", "chintu", "golu"),
}


def world_of(url: str) -> str:
    slug = url.rsplit("/", 1)[-1]
    return next((w for w, keys in WORLDS.items() if any(k in slug for k in keys)), "misc")


def parse(page: str) -> list[list[str]]:
    """Jokes on one gallery page; each joke is its dialogue lines 'speaker - text'."""
    jokes = []
    for slide in SLIDE.findall(page):
        text = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br\s*/?>", "\n", slide)))
        lines = [ln for ln in (" ".join(x.split()) for x in text.split("\n")) if LINE.match(ln) and "डिस्क्लेमर" not in ln]
        if 2 <= len(lines) <= 10 and len(" ".join(lines)) < 600:
            jokes.append(lines)
    return jokes


def load() -> dict:
    return json.loads(BANK.read_text()) if BANK.exists() else {"pages": [], "jokes": []}


def scrape(pages: int = 40, delay: float = 1.5) -> int:
    """Crawl the humour listing and the galleries each page links to; returns how many new jokes were added."""
    bank = load()
    seen_pages, seen_jokes = set(bank["pages"]), {j["id"] for j in bank["jokes"]}
    queue = list(dict.fromkeys(GALLERY.findall(requests.get(f"{SITE}/humour", headers=UA, timeout=30).text)))
    added = fetched = 0
    while queue and fetched < pages:
        path = queue.pop(0)
        if path in seen_pages:
            continue
        seen_pages.add(path)
        try:
            r = requests.get(SITE + path, headers=UA, timeout=30)
            r.raise_for_status()
        except requests.RequestException as e:
            log.warning("%s: %s", path, e)
            continue
        fetched += 1
        bank["pages"].append(path)
        queue += [p for p in dict.fromkeys(GALLERY.findall(r.text)) if p not in seen_pages]
        for lines in parse(r.text):
            jid = hashlib.sha1(" ".join(lines).encode()).hexdigest()[:12]
            if jid not in seen_jokes:
                seen_jokes.add(jid)
                bank["jokes"].append({"id": jid, "world": world_of(path), "lines": lines, "src": path,
                                      "added": dt.date.today().isoformat(), "used": False})
                added += 1
        time.sleep(delay)  # be polite: one page at a time
    BANK.parent.mkdir(exist_ok=True)
    BANK.write_text(json.dumps(bank, ensure_ascii=False, indent=0))
    log.info("joke bank: +%d jokes from %d pages (total %d)", added, fetched, len(bank["jokes"]))
    return added


def seeds(worlds: list[str], per_world: int = 2) -> list[dict]:
    """A few unused bank jokes from each of these worlds (freshest first, so trending jokes get remixed)."""
    jokes = [j for j in load()["jokes"] if not j.get("used")]
    out = []
    for w in worlds:
        pool = [j for j in jokes if j["world"] == w] or [j for j in jokes if j["world"] == "misc"]
        pool.sort(key=lambda j: j["added"], reverse=True)
        out += random.sample(pool[:30], min(per_world, len(pool[:30])))
    return out


def mark_used(ids: list[str]) -> None:
    ids = [i for i in ids if i]
    if not ids or not BANK.exists():
        return
    bank = load()
    for j in bank["jokes"]:
        if j["id"] in ids:
            j["used"] = True
    BANK.write_text(json.dumps(bank, ensure_ascii=False, indent=0))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=40)
    scrape(ap.parse_args().pages)
    sys.exit(0)
