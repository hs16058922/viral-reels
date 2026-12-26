"""Four reel formats, one picked at random per reel: a true story or mystery, a money/business story, a fictional
horror story, a three-question quiz. True stories are written only from the Wikipedia article's own text, and
illustrated with that article's photos plus Wikimedia Commons search results (free licences, credited in the
caption). Free models only (automation.llm)."""
from __future__ import annotations

import datetime as dt
import html
import json
import logging
import os
import random
import re
import time
import zlib
from urllib.parse import quote

import requests

from automation import llm

log = logging.getLogger("viral_reels.comedy.formats")
UA = {"User-Agent": "viral-reels-bot/1.0 (automated reel builder; github.com/hs16058922/viral-reels)"}
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿]")
NOT_A_PHOTO = re.compile(r"\bmaps?\b|locator|location|\bflag\b|logo|coat of arms|emblem|diagram|chart|graph|signature|seal of", re.I)
FREE = re.compile(r"^(public domain|pd|cc0|cc by(-sa)?( \d\.\d)?)", re.I)

FORMATS = {
    "story": {"label": "सच्ची कहानी", "tags": ["#sachchikahani", "#rahasya", "#mystery", "#hindistory", "#facts"],
              "brief": "strange true events, unsolved mysteries, bizarre history, incredible survival stories and "
                       "mysterious places; mix India and the world",
              "payoff": "The last beat is the payoff: the twist, the unanswered question, or the number nobody expects."},
    "money": {"label": "पैसे का खेल", "tags": ["#business", "#businessstory", "#paisa", "#startup", "#hindi"],
              "brief": "business stories Indians love: how a famous company rose or crashed, big scams, brand "
                       "rivalries, surprising money facts; Indian companies and people preferred",
              "payoff": "The last beat is the lesson a viewer can use with their own money, taken from the story: "
                        "the kind of line people save and send to a friend."},
    "horror": {"label": "डरावनी कहानी", "tags": ["#horrorstory", "#bhoot", "#darrkikahani", "#hindihorror", "#scary"]},
    "quiz": {"label": "दिमाग़ लगाओ", "tags": ["#paheli", "#quiz", "#riddles", "#dimaag", "#brainteaser"]},
}

# Openings that stop the scroll: all 80 hook templates from the carousel in research_notes/ig_ideas, plus our own
# for horror and quiz. Each script sees 6 drawn at random from its format's pools and picks the best fit.
HOOKS = json.load(open(os.path.join(os.path.dirname(__file__), "hooks.json"), encoding="utf-8"))
POOLS = {"story": ("instant", "storytelling"), "money": ("instant", "tips", "beginners", "storytelling"),
         "horror": ("horror", "instant", "storytelling"), "quiz": ("quiz",)}


def hooks(fmt: str) -> str:
    pool = [h for k in POOLS[fmt] for h in HOOKS[k]]
    return "\n".join(f"  - {h}" for h in random.sample(pool, min(6, len(pool))))


TOPICS = """Suggest 12 English Wikipedia article titles for a Hindi Instagram Reels channel. Theme: {brief}.
Each must be a real, existing English Wikipedia article with a gripping story an Indian viewer would stop scrolling
for. Not these (already done): {recent}.
Return ONLY JSON: {{"titles": ["exact article title", ...]}}"""

TRUE_STORY = """You write a 35-50 second Hindi Instagram Reel narrated over photos. Format: {label}.
TOPIC: {title}
USE ONLY FACTS FROM THIS SOURCE TEXT (never invent a fact, name, quote or number):
\"\"\"{text}\"\"\"
PHOTOS AVAILABLE (index: description):
{images}
TODAY: {today}.
{playbook}
SHAPE:
- Beat 1 is the hook: the single most shocking fact or question, said in the first 3 seconds. No greeting, no
  "दोस्तों", no "आज हम बात करेंगे". Shape it like the best fit of these openings, said in Hindi about this story ("I/my" becomes the story's person):
{hooks}
- Then the story in order, each beat raising the stakes. Every beat must make the viewer want the next one.
- {payoff}
7-9 beats, 100-130 words in total, each beat 18 words at most.
LANGUAGE: spoken Hindi as a sharp YouTuber narrates: casual Hinglish in Devanagari, English words where people use
them. Never formal or literary Hindi. Numbers written in digits, exactly as in the source.
Per beat: "text" (narration), "image" (an index from PHOTOS that fits and is not used by another beat, or null),
"image_query" (always: 2-3 plain English words to search Wikimedia Commons for a real photo that fits this beat:
a common, often-photographed place or object, e.g. "Bombay Stock Exchange", "rupee notes", "Roopkund lake",
"railway station", "court building"; no adjectives like dramatic or shocking; vary them across beats),
"scene" (always: one English sentence describing a realistic photo of this beat for an AI image generator: place,
objects, light, mood; no real or famous person, people only as silhouettes or from behind; no text or logos),
{stat}
Return ONLY JSON: {{"title": "2-5 word Hindi title", "hook_text": "max 6 Hindi words on the first frame: the hook as a
teaser", "cover_text": "2-4 big Hindi words for the cover", "beats": [...], "caption": "one Hindi line ending in an open
question to the viewer; never ask for likes, shares, follows or comments", "hashtags": ["#...", ... 6 in total]}}"""

STAT = """"stat" (optional, at most 3 beats: a big number from the source shown on screen, e.g. "₹9,000 करोड़")."""

HORROR = """You write a 35-50 second Hindi horror story for Instagram Reels, narrated over dark photos.
It is FICTION told by a first-person narrator, set somewhere real-feeling in India (a village road, a highway dhaba,
a hostel, an old haveli, a night train, a hill station). Not these settings/ideas (already done): {recent}.
TODAY: {today}.
{playbook}
SHAPE:
- Beat 1 is the hook: the creepiest moment teased in the first 3 seconds. No greeting. Shape it like the best fit of
  these openings, said in Hindi:
{hooks}
- Build dread slowly with small concrete details (a sound, a smell, a door that was closed).
- One beat is the scare ("scare": true), then the final beat is a twist that makes the viewer replay it.
8-10 beats, 110-140 words in total, each beat 18 words at most.
LANGUAGE: casual spoken Hindi in Devanagari, like telling a friend at night. No gore, no religion, no real people.
Per beat: "text" (narration), "image_query" (2 plain English words naming a common, often-photographed place or
object in this beat, e.g. "railway platform", "train corridor", "oil lamp", "forest fog", "old haveli", "village
well": never people, faces or ghosts; a different one for every beat), "scene" (one English sentence describing a
dark, realistic photo of this beat's moment for an AI image generator: place, objects, light; people only as
silhouettes or from behind, never faces, gore or ghosts; no text), "scare" (true on one beat only).
Return ONLY JSON: {{"title": "2-5 word Hindi title", "hook_text": "max 6 Hindi words on the first frame",
"cover_text": "2-4 big Hindi words for the cover", "setting": "one English line: the setting and idea",
"beats": [...], "caption": "one Hindi line ending in an open question; never ask for likes, shares, follows or
comments", "hashtags": ["#...", ... 6 in total]}}"""

QUIZ = """You write a 3-question Hindi brain-teaser Reel for Instagram. Viewers try to answer before a 3-second timer.
Question 1 easy, question 2 medium, question 3 hard (most people get it wrong). Mix types: a Hindi paheli, a logic
puzzle, a maths trick, a "what comes next" sequence. NO OPTIONS ARE SHOWN: the viewer must think of the answer
alone, so every question must make sense with no choices (never "इनमें से", "which of these", odd one out or
true/false). Every question has exactly ONE correct answer, a single word or number anyone can check; no trivia
that can go out of date. Family-friendly: no smoking, alcohol, drugs, weapons
or violence in questions or answers. Not these (already done): {recent}.
The intro and hook_text open like one of these, said in Hindi:
{hooks}
{playbook}
Hindi in Devanagari, casual and clear; each question 20 words at most, each option 4 words at most.
Return ONLY JSON: {{"title": "2-5 word Hindi title", "hook_text": "max 6 Hindi words on the first frame (a challenge,
e.g. 'तीसरा सवाल 90% गलत करते हैं')", "cover_text": "2-4 big Hindi words for the cover",
"intro": "one short spoken line that throws the challenge (max 12 words)",
"questions": [{{"q": "question", "options": ["the answer and 2 tempting wrong answers, only for our answer check;
never shown"], "answer": index of the correct option,
"why": "the reason in max 12 words"}}, ...3], "caption": "one Hindi line ending in an open question; never ask for
likes, shares, follows or comments", "hashtags": ["#...", ... 6 in total]}}"""

SOLVE = """Solve each multiple-choice question independently. Think carefully; some are tricky.
{qs}
Return ONLY JSON: {{"answers": [index of the correct option for each question, in order]}}"""


def _json(text: str) -> dict:
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def _clip(s, n: int) -> str:
    return EMOJI.sub("", str(s or "")).strip()[:n]


def choose(recent: list[dict]) -> str:
    """Random, never the previous reel's format; formats our viewers respond to more come up more often."""
    from automation.comedy.learn import series_weights
    last = next((r.get("series") for r in reversed(recent) if r.get("series") in FORMATS), None)
    pool = [f for f in FORMATS if f != last]
    w = series_weights()
    return random.choices(pool, [w.get(f, 1.0) for f in pool])[0]


# ---- Wikipedia / Commons ----------------------------------------------------------------------------------------

_last_call = 0.0


def _api(url: str, tries: int = 4, **params) -> dict:
    """Wikimedia API call, at most one a second; a rate limit (429) is waited out (Retry-After, or longer)."""
    global _last_call
    for i in range(tries):
        time.sleep(max(0.0, _last_call + 1.0 - time.monotonic()))
        _last_call = time.monotonic()
        r = requests.get(url, params={"action": "query", "format": "json", **params}, headers=UA, timeout=30)
        if r.status_code not in (429, 503) or i == tries - 1:
            r.raise_for_status()
            return r.json()
        after = r.headers.get("Retry-After", "")
        time.sleep(max(int(after) if after.isdigit() else 0, 8 * (i + 1)))
    raise RuntimeError("unreachable")


def _photos(pages: dict) -> list[dict]:
    """Usable photos from an imageinfo query: freely licensed bitmaps at least 700 px wide, with their credit."""
    out = []
    for pg in pages.values():
        ii = (pg.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata", {})
        lic = meta.get("LicenseShortName", {}).get("value", "")
        if ii.get("mime") not in ("image/jpeg", "image/png") or (ii.get("width") or 0) < 700 or not FREE.match(lic) \
                or NOT_A_PHOTO.search(pg["title"]):
            continue
        strip = lambda k: " ".join(html.unescape(re.sub("<[^>]+>", " ", meta.get(k, {}).get("value", ""))).split())  # noqa: E731
        out.append({"url": ii.get("thumburl") or ii["url"], "w": ii["width"], "h": ii["height"],
                    "desc": (strip("ImageDescription") or pg["title"][5:])[:120],
                    "credit": f"{strip('Artist')[:40] or 'Wikimedia Commons'} ({lic})", "file": pg["title"]})
    return out


IMAGEINFO = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1280}  # a standard thumbnail size: odd sizes are throttled harder


def article(title: str) -> dict | None:
    """{title, text, photos} of an English Wikipedia article, or None if it doesn't exist or is too thin."""
    pages = _api("https://en.wikipedia.org/w/api.php", prop="extracts|images", explaintext=1, titles=title,
                 imlimit=50, redirects=1)["query"]["pages"]
    p = next(iter(pages.values()))
    text = p.get("extract") or ""
    if "missing" in p or len(text) < 2500:
        return None
    files = [i["title"] for i in p.get("images", []) if i["title"].lower().endswith((".jpg", ".jpeg", ".png"))][:40]
    photos = _photos(_api("https://en.wikipedia.org/w/api.php", titles="|".join(files), **IMAGEINFO)
                     .get("query", {}).get("pages", {})) if files else []
    return {"title": p["title"], "text": text, "photos": photos}


def commons(query: str, n: int = 6) -> list[dict]:
    """Freely licensed Commons photos for a search; a search that finds nothing is retried with fewer words
    ("old bus foggy mountain road" -> "old bus foggy" -> "old bus")."""
    words = query.split()
    while words:
        try:
            found = _photos(_api("https://commons.wikimedia.org/w/api.php", generator="search", gsrnamespace=6,
                                 gsrsearch=f"{' '.join(words)} filemime:image/jpeg", gsrlimit=n * 2, **IMAGEINFO)
                            .get("query", {}).get("pages", {}))[:n]
        except (requests.RequestException, ValueError) as e:
            log.warning("commons search %r failed: %s", query, str(e)[:120])
            return []
        found = [p for p in found if relevant(p, words)]
        if found:
            return found
        words = words[:-1] if len(words) > 2 else []  # one word alone ("old") finds noise
    return []


GENERIC = {"india", "indian", "the", "and", "with", "photo", "image"}  # not "dark", "night", "old": horror needs them


def relevant(photo: dict, words: list[str]) -> bool:
    """Commons full-text search is loose ("banking ledger" finds a Soviet passbook): keep a photo only if its
    title or description has the search's words (all of a 1-2 word search, else at least two). Years and words
    like "Indian" don't count: "Indian stock market 1992" once matched "1992 Indian Ocean cyclone"."""
    text = f"{photo['file']} {photo['desc']}".lower()
    keys = [w.lower() for w in words if len(w) > 2 and not w.isdigit() and w.lower() not in GENERIC]
    hits = sum(w in text for w in keys)
    return bool(keys) and hits >= min(len(keys), 2)


AI_STYLE = {"horror": "cinematic night photo, dark and eerie, mist, film grain, realistic",
            "money": "cinematic photo, realistic, dramatic light, shallow depth of field",
            "story": "realistic documentary photo, natural light"}


FETCHED: dict[str, bytes] = {}  # AI pictures already drawn; build.download takes them from here
_ai_fails = 0


def ai_image(scene: str, fmt: str) -> list[dict]:
    """A free AI picture of the beat's scene (Pollinations, no key), drawn right away so a refusal falls through
    to Commons instead of repeating a neighbour's picture. The free tier returns 576x1024 with a small mark and
    is often at capacity: after 3 failures this run stops asking."""
    global _ai_fails
    if not scene or _ai_fails >= 3:  # ponytail: per-process give-up; a key (enter.pollinations.ai) lifts the limit
        return []
    prompt = f"{scene}, {AI_STYLE[fmt]}, vertical 9:16, no text, no logos, no famous people"
    seed = zlib.crc32(prompt.encode()) % 1_000_000
    size = f"width=1080&height=1920&nologo=true&seed={seed}"
    if key := os.getenv("POLLINATIONS_KEY"):  # a free account (enter.pollinations.ai): reliable, full size, no mark
        url, headers = f"https://gen.pollinations.ai/image/{quote(prompt)}?model=flux&{size}", {**UA, "Authorization": f"Bearer {key}"}
    else:
        url, headers = f"https://image.pollinations.ai/prompt/{quote(prompt)}?{size}", UA
    for i in range(3):
        try:
            r = requests.get(url, headers=headers, timeout=120)
            if r.status_code in (429, 503) and i < 2:
                time.sleep(12 * (i + 1))
                continue
            r.raise_for_status()
            if not r.headers.get("content-type", "").startswith("image/"):
                raise ValueError(f"not an image: {r.headers.get('content-type')}")
            FETCHED[url] = r.content
            _ai_fails = 0
            return [{"url": url, "w": 1080, "h": 1920, "desc": scene[:120], "credit": "AI-generated (Pollinations)",
                     "file": f"ai-{seed}"}]
        except (requests.RequestException, ValueError) as e:
            log.warning("AI picture for %r failed: %s", scene[:40], str(e)[:100])
            break
    _ai_fails += 1
    return []


def illustrate(beats: list[dict], photos: list[dict], topic: str = "", fmt: str = "story") -> None:
    """Give every beat a different picture. After the beat's chosen article photo:
    true stories take real photos of the topic first, then an AI picture of the beat's scene, then the beat's own
    Commons search; horror and money the AI picture first. Every picture any search turns up joins the reel's
    pool, so a beat whose own search came back empty takes an unused one found for another beat (all on the
    story's theme). Only when the reel has fewer pictures than beats are they cycled in turn (never one picture
    for the whole reel, never the same one twice in a row); the renderer frames each repeat as a new shot."""
    used: set[str] = set()
    found: list[dict] = []  # every picture this reel's searches turned up
    topic_pool: list[dict] = []

    def keep(ps: list[dict]) -> list[dict]:
        found.extend(p for p in ps if all(p["file"] != f["file"] for f in found))
        return ps

    def topic_photos() -> list[dict]:
        nonlocal topic_pool
        topic_pool = topic_pool or (keep(commons(topic, 12)) if topic else [])
        return topic_pool

    fresh = lambda ps: next((p for p in ps if p["file"] not in used), None)  # noqa: E731
    for b in beats:
        i = b.pop("image", None)
        q = b.get("image_query") or ""
        pick = photos[i] if isinstance(i, int) and 0 <= i < len(photos) and photos[i]["file"] not in used else None
        ai = lambda: ai_image(b.get("scene") or q, fmt)  # noqa: E731
        own = lambda: keep(commons(q)) if q else []  # noqa: E731
        for find in [topic_photos, ai, own] if fmt == "story" else [ai, own, topic_photos]:
            if pick:
                break
            pick = fresh(find())
        if pick:
            used.add(pick["file"])
            b["photo"] = pick
    spare = [p for p in found + photos if p["file"] not in used]
    for b in beats:  # an empty search borrows what the other beats' searches found
        if not b.get("photo") and spare:
            b["photo"] = spare.pop(0)
            used.add(b["photo"]["file"])
    have = list({b["photo"]["file"]: b["photo"] for b in beats if b.get("photo")}.values())
    if not have:
        raise ValueError("no usable photos")
    k = 0
    for j, b in enumerate(beats):  # fewer pictures than beats: take turns
        if not b.get("photo"):
            prev = beats[j - 1].get("photo") if j else None
            while len(have) > 1 and have[k % len(have)] is prev:
                k += 1
            b["photo"] = have[k % len(have)]
            k += 1


# ---- guards -----------------------------------------------------------------------------------------------------

def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}


def invented_numbers(beats: list[dict], source: str) -> list[str]:
    """Numbers in the narration or on screen that the source never mentions (small counts are free)."""
    have = _numbers(source)
    said = set().union(*(_numbers(f"{b['text']} {b.get('stat', '')}") for b in beats))
    return sorted(n for n in said if n not in have and not (n.isdigit() and int(n) <= 12))


def beats_from(data: dict, lo: int, hi: int) -> list[dict]:
    beats = [b for b in data.get("beats") or [] if isinstance(b, dict) and _clip(b.get("text"), 400)]
    if not lo <= len(beats) <= hi + 1:
        raise ValueError(f"need {lo}-{hi} beats, got {len(beats)}")
    for b in beats:
        b["text"] = _clip(b["text"], 400)
        b["stat"] = _clip(b.get("stat"), 24)
        b["scare"] = b.get("scare") is True
    words = sum(len(b["text"].split()) for b in beats)
    if not 60 <= words <= 185:
        raise ValueError(f"{words} words: keep it to 100-140")
    return beats


def finish(data: dict, fmt: str) -> dict:
    out = {"format": fmt, "label": FORMATS[fmt]["label"]}
    for k, n in (("title", 60), ("hook_text", 60), ("cover_text", 40), ("caption", 300)):
        out[k] = _clip(data.get(k) or data.get("title"), n)
    out["hashtags"] = [h for h in data.get("hashtags") or [] if isinstance(h, str) and h.startswith("#")][:6]
    return out


# ---- writers ----------------------------------------------------------------------------------------------------

def _ask(prompt: str, check, attempts: int = 3, **kw):
    """Ask, validate with check(data) (raises ValueError with the reason), retry with the reason."""
    err = ""
    for _ in range(attempts):
        text = llm.ask(prompt + (f"\nYour last answer was rejected: {err}. Fix that." if err else ""), **kw)
        try:
            return check(_json(text))
        except (ValueError, TypeError, KeyError, AttributeError) as e:
            err = str(e)[:300]
            log.warning("rejected: %s", err)
    raise ValueError(f"no usable script after {attempts} tries: {err}")


def true_story(fmt: str, recent: list[dict], playbook: str) -> dict:
    done = [r.get("topic") for r in recent if r.get("topic")][-60:]
    titles = _ask(TOPICS.format(brief=FORMATS[fmt]["brief"], recent=done or "none"),
                  lambda d: [t for t in d["titles"] if isinstance(t, str)], temperature=1.0)
    art = None
    for t in titles:
        if t in done:
            continue
        try:
            art = article(t)
        except requests.RequestException as e:
            log.warning("wikipedia %r: %s", t, str(e)[:100])
        if art and art["title"] not in done:
            break
        art = None
    if not art:
        raise ValueError(f"none of the suggested articles is usable: {titles}")
    log.info("topic: %s (%d photos)", art["title"], len(art["photos"]))
    source = art["text"][:9000]

    def check(d: dict) -> dict:
        beats = beats_from(d, 7, 9)
        if bad := invented_numbers(beats, source):
            raise ValueError(f"these numbers are not in the source: {bad}; use only the source's numbers")
        return {**finish(d, fmt), "beats": beats}

    s = _ask(TRUE_STORY.format(label=FORMATS[fmt]["label"], title=art["title"], text=source, today=f"{dt.date.today():%d %B %Y}",
                               images="\n".join(f"{i}: {p['desc']}" for i, p in enumerate(art["photos"])) or "(none)",
                               playbook=playbook, stat=STAT if fmt == "money" else '"stat": ""',
                               hooks=hooks(fmt), payoff=FORMATS[fmt]["payoff"]), check, temperature=0.8)
    if fmt != "money":
        for b in s["beats"]:
            b["stat"] = ""
    illustrate(s["beats"], art["photos"], art["title"], fmt)
    s["topic"] = art["title"]
    s["source"] = f"https://en.wikipedia.org/wiki/{art['title'].replace(' ', '_')}"
    return s


def horror(recent: list[dict], playbook: str) -> dict:
    done = [r.get("topic") for r in recent if r.get("series") == "horror" and r.get("topic")][-20:]

    def check(d: dict) -> dict:
        beats = beats_from(d, 8, 10)
        if not all(b.get("image_query") for b in beats):
            raise ValueError("every beat needs an image_query")
        return {**finish(d, "horror"), "beats": beats, "topic": _clip(d.get("setting"), 160)}

    s = _ask(HORROR.format(recent="; ".join(done) or "none", today=f"{dt.date.today():%d %B %Y}", playbook=playbook,
                           hooks=hooks("horror")), check, temperature=0.95)
    illustrate(s["beats"], [], fmt="horror")
    return s


def solved(qs: list[dict]) -> list[bool]:
    """Which questions a model from the other family answers the same way (a failed check keeps none)."""
    listing = "\n".join(f"{i + 1}. {q['q']} Options: " + "; ".join(f"{k}) {o}" for k, o in enumerate(q["options"]))
                        for i, q in enumerate(qs))
    try:
        got = _json(llm.ask(SOLVE.format(qs=listing), temperature=0.1, family="openrouter"))["answers"]
        return [i < len(got) and str(got[i]).strip() == str(q["answer"]) for i, q in enumerate(qs)]
    except Exception as e:  # noqa: BLE001
        log.warning("answer check failed (%s)", str(e)[:120])
        return [False] * len(qs)


NEEDS_OPTIONS = re.compile(r"इनमें से|इन में से|कौन सा विकल्प|कौनसा विकल्प|विकल्प|which of these|odd one|सही या गलत|true or false", re.I)


def quiz(recent: list[dict], playbook: str) -> dict:
    done = [r.get("topic") for r in recent if r.get("series") == "quiz" and r.get("topic")][-20:]

    def check(d: dict) -> dict:
        qs = []
        for q in d.get("questions") or []:
            opts = [_clip(o, 40) for o in q.get("options") or []]
            if len(opts) == 3 and all(opts) and q.get("answer") in (0, 1, 2) and _clip(q.get("q"), 200):
                qs.append({"q": _clip(q["q"], 200), "options": opts, "answer": q["answer"], "why": _clip(q.get("why"), 120)})
        if len(qs) != 3:
            raise ValueError(f"need exactly 3 valid questions with 3 options each, got {len(qs)}")
        if bad := [i + 1 for i, q in enumerate(qs) if NEEDS_OPTIONS.search(q["q"])]:
            raise ValueError(f"questions {bad} only make sense with choices, which viewers never see; ask them openly")
        if not all(ok := solved(qs)):
            raise ValueError(f"questions {[i + 1 for i, x in enumerate(ok) if not x]} have a disputed answer; "
                             "write questions with one clearly correct answer")
        return {**finish(d, "quiz"), "intro": _clip(d.get("intro") or d.get("hook_text"), 120), "questions": qs,
                "topic": " | ".join(q["q"][:40] for q in qs)}

    return _ask(QUIZ.format(recent="; ".join(done) or "none", playbook=playbook, hooks=hooks("quiz")), check, temperature=0.9)


def write(recent: list[dict]) -> dict:
    from automation.comedy.learn import playbook_prompt
    fmt = choose(recent)
    pb = playbook_prompt()
    s = true_story(fmt, recent, pb) if fmt in ("story", "money") else horror(recent, pb) if fmt == "horror" else quiz(recent, pb)
    s["hashtags"] = list(dict.fromkeys(FORMATS[fmt]["tags"] + s["hashtags"]))[:10]
    n = sum(r.get("series") == fmt for r in recent) + 1
    s.update(series=fmt, episode=n, label=f"{FORMATS[fmt]['label']} #{n}",
             id=f"{fmt}_{n}", credits=sorted({b["photo"]["credit"] for b in s.get("beats", [])}))
    log.info("%s: %s | %s", s["label"], s["title"], s.get("topic"))
    return s
