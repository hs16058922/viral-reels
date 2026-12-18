"""One episode of "बंटी का घर": pick the series, pick the game (ideas.py), stage it as a 15-20 s sketch, then a
second model family edits it tighter and a lint catches formal (shuddh) Hindi. Free models only (automation.llm)."""
from __future__ import annotations

import datetime as dt
import json
import logging
import random
import re

from automation import llm
from automation.comedy import ideas
from automation.comedy.cast import CAST, SERIES, SHOW, bible, topical

log = logging.getLogger("viral_reels.comedy.script")

SFX = ["none", "boing", "punch", "drum_roll", "gong", "whoosh_impact", "ui_pop"]
EMOTIONS = ["neutral", "happy", "angry", "shocked", "sad", "smug", "confused", "laughing", "scared", "shy"]
ACTIONS = ["none", "jump", "shake", "facepalm", "point", "fall", "dance", "wave", "laugh", "shrug", "nod", "walk_in",
           "run_away", "spin", "slap_table", "cry"]
SHOTS = ["close", "reaction", "wide"]
MAX_WORDS = 40
# Literary Hindi that real families never say at home (LLMs drift into it).
FORMAL = ("किंतु", "किन्तु", "परंतु", "परन्तु", "अत्यंत", "अत्यन्त", "कृपया", "अतः", "यद्यपि", "तथापि", "अवश्य",
          "हेतु", "उपरांत", "वार्तालाप", "कदापि", "शीघ्र", "अनुमति", "प्रतीक्षा", "आवश्यकता", "उत्तम", "सम्भव", "संभव")
EMOJI = re.compile(r"[\U0001F000-\U0001FAFF☀-➿]")

STAGE = """You write one episode of "{show}", a Hindi cartoon sitcom on Instagram Reels about one desi family.
EPISODE: {label}
THE GAME (already chosen by our judges): {game}
TODAY: {today}. What Indian homes are living through now: {topical}. Keep the season and details true to today.
ONLY THESE TWO SPEAK:
- {a}
- {b}
{serial}{playbook}
SHAPE (15-20 seconds; viewers decide in the first 3):
- Line 1 shows the game inside the situation: no greeting, no set-up chat. The viewer gets it in 3 seconds.
- The first laugh lands by line 2.
- Then 2-3 lines that escalate the SAME idea, bigger each time. Same joke, bigger, not a new joke.
- The last line is the button: {button}. Nothing after it, nothing explained.
A stranger scrolling past sees ONLY these lines, once: every line must follow from the one before, and any fact the
button depends on must be set up in an earlier line. No twist that needs knowing the story behind it.
4-6 lines, {max_words} words in total at most, each line 12 words at most.
LANGUAGE: exactly how a Delhi family talks at home: casual Hinglish written in Devanagari, with English words where
people really use them (WiFi, password, bill, AC, phone, reel, sorry, please). Never formal or literary Hindi.
Every character stays in character (their trait and voice above). Affectionate, never cruel. No innuendo, religion,
caste, region, politics, body-shaming or real people.

Per line: "who" (one of {ids}), "text", "emotion" (one of {emotions}), "action" (one of {actions}; "walk_in" never
on line 1), "shot": "close" (camera on the speaker), "reaction" (camera on the listener while this line is heard:
use it on escalation lines) or "wide" (both; only for physical moments), "sfx" (one of {sfx}; at most 2 lines),
"reactions": {{other_id: emotion}} (the listener's face during the line; big on the last line).
Return ONLY JSON:
{{"title": "this episode's own 2-4 word Hindi title (not the series name)", "hook_text": "max 6 Hindi words shown on the very first frame: the game as a teaser,
never the button", "cover_text": "2-4 big Hindi words for the cover", "place": one of {places},
"time": "day"|"evening"|"night", "lines": [...],
"summary": "one English sentence: what happened (and the cliffhanger, if any)",
"caption": "one Hindi line ending in an open question to the viewer (e.g. 'आपके घर में ये कौन है?'). Never ask for
likes, shares, tags, follows or comments.", "hashtags": ["#hindicomedy", ... 8 in total]}}
"""

EDIT = """You are the script editor of a Hindi family sitcom on Reels. Make these lines hit harder: cut filler words,
delete anything that explains the joke, and put the funniest word last in each line. Every line must stay a natural,
complete spoken sentence exactly as a Delhi family says it at home (casual Hinglish in Devanagari, English words
where people really use them): never telegraphic, never drop है/था/हूँ endings. {max_words} words in total at most,
12 per line. Keep the speakers, the order, the meaning and the button; if a line is already tight, keep it.{fix}
LINES:
{lines}
Return ONLY JSON: {{"lines": ["line text", ... same count and order]}}
"""


CLARITY = """A stranger scrolling Instagram sees this 15-second Hindi cartoon sketch once, with the on-screen title
"{hook}" and nothing else. Read it as that stranger.
{lines}
Answer in English. Return ONLY JSON: {{"joke": "the joke in one sentence (empty if you can't tell)",
"clear": true only if every line follows from the one before and the last line's twist is understood without any
explanation or outside story, "problem": "the line that loses the stranger and why (empty if clear)"}}
"""


def unclear(s: dict) -> str:
    """'' if a model from the other family can follow the sketch cold; else what loses it. A failed check passes."""
    listing = "\n".join(f"{CAST[ln['who']]['name']}: {ln['text']}" for ln in s["lines"])
    try:
        text = llm.ask(CLARITY.format(hook=s["hook_text"], lines=listing), temperature=0.2, family="openrouter")
        v = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except Exception as e:  # noqa: BLE001
        log.warning("clarity check failed (%s); not blocking", str(e)[:120])
        return ""
    log.info("clarity: %s | %s", v.get("joke"), v.get("problem") or "clear")
    return "" if v.get("clear") is True else str(v.get("problem") or "the joke is not understandable")[:300]


def formal_words(lines: list[dict]) -> list[str]:
    return sorted({w for ln in lines for w in FORMAL if w in ln["text"]})


def choose_series(recent: list[dict]) -> str:
    """Not the last two episodes' series; then the series our viewers respond to more (learn.series_weights)."""
    from automation.comedy.learn import series_weights
    last = [r.get("series") for r in recent if r.get("series")][-2:]
    pool = [s for s in SERIES if s not in last] or list(SERIES)
    w = series_weights()
    return random.choices(pool, [w.get(s, 1.0) for s in pool])[0]


def episode(series: str, recent: list[dict]) -> tuple[int, str]:
    """(episode number, serial context). Serials run in arcs of `parts`; a new arc starts after the last part."""
    eps = [r for r in recent if r.get("series") == series]
    n = len(eps) + 1
    parts = SERIES[series].get("parts")
    if not parts:
        return n, ""
    part = (n - 1) % parts + 1
    before = [r.get("summary", "") for r in eps[len(eps) - part + 1:]] if part > 1 else []
    story = " ".join(f"Part {i + 1}: {s}" for i, s in enumerate(before))
    serial = (f"THIS IS PART {part} OF {parts}. Story so far: {story}\nContinue it: this part must also work for a "
              f"viewer who missed the earlier ones. " if before else f"THIS IS PART 1 OF {parts}: start a new story. ")
    serial += "End on a cliffhanger." if part < parts else "This is the last part: the story ends with a twist."
    return part, serial + "\n"


def label(series: str, ep: int) -> str:
    return f"{SERIES[series]['label']} • पार्ट {ep}" if SERIES[series].get("parts") else f"{SERIES[series]['label']} #{ep}"


def clean(s: dict, pair: list[str], places: list[str]) -> dict:
    """Repair what the model got slightly wrong; raise ValueError on what can't be repaired."""
    lines = [ln for ln in s.get("lines") or [] if isinstance(ln, dict) and ln.get("who") in pair
             and str(ln.get("text", "")).strip()]
    if not 3 <= len(lines) <= 7:
        raise ValueError(f"need 4-6 lines by {pair}, got {len(lines)}")
    if {ln["who"] for ln in lines} != set(pair):
        raise ValueError("both characters must speak")
    for ln in lines:
        other = next(c for c in pair if c != ln["who"])
        ln["text"] = EMOJI.sub("", ln["text"]).strip()
        ln["emotion"] = ln.get("emotion") if ln.get("emotion") in EMOTIONS else "neutral"
        ln["action"] = ln.get("action") if ln.get("action") in ACTIONS else "none"
        ln["shot"] = ln.get("shot") if ln.get("shot") in SHOTS else "close"
        ln["sfx"] = ln.get("sfx") if ln.get("sfx") in SFX else "none"
        r = (ln.get("reactions") or {}).get(other)
        ln["reactions"] = {other: r} if r in EMOTIONS else {}
    if lines[0]["action"] == "walk_in":  # both characters are on screen from the first frame
        lines[0]["action"] = "point"
    words = sum(len(ln["text"].split()) for ln in lines)
    if not 12 <= words <= MAX_WORDS + 6:
        raise ValueError(f"{words} words: keep it under {MAX_WORDS} so the button lands before viewers leave")
    s["lines"] = lines
    s["place"] = s.get("place") if s.get("place") in places else places[0]
    s["time"] = s.get("time") if s.get("time") in ("day", "evening", "night") else "day"
    for k, n in (("hook_text", 60), ("cover_text", 40), ("title", 60)):
        s[k] = EMOJI.sub("", str(s.get(k) or s.get("title") or "")).strip()[:n]
    s["caption"] = str(s.get("caption") or "")
    s["hashtags"] = [h for h in s.get("hashtags") or [] if isinstance(h, str) and h.startswith("#")][:8]
    return s


def edit(lines: list[dict]) -> list[dict]:
    """Only a draft that breaks the limits (too long, or formal Hindi) is edited; a second pass if formal Hindi is
    still there. Keeps the draft when the edit breaks the shape. (An OpenRouter editor made good Hindi lines worse:
    it dropped है and broke जो...वो, so the edit stays with Gemini and only runs when needed.)"""
    too_long = lambda ls: sum(len(ln["text"].split()) for ln in ls) > MAX_WORDS or any(len(ln["text"].split()) > 12 for ln in ls)  # noqa: E731
    if not (too_long(lines) or formal_words(lines)):
        return lines
    for _ in range(2):
        bad = formal_words(lines)
        fix = f"\nThese words are formal Hindi nobody says at home; replace them: {', '.join(bad)}" if bad else ""
        listing = "\n".join(f"{i}. {ln['who']}: {ln['text']}" for i, ln in enumerate(lines))
        try:
            text = llm.ask(EDIT.format(max_words=MAX_WORDS, fix=fix, lines=listing), temperature=0.4)
            new = json.loads(text[text.index("{"):text.rindex("}") + 1])["lines"]
            new = [re.sub(r"^[^:]{1,20}:\s*", "", EMOJI.sub("", str(t))).strip() for t in new]
            before, after = (sum(len(t.split()) for t in x) for x in ([ln["text"] for ln in lines], new))
            if len(new) != len(lines) or not all(new) or after > MAX_WORDS + 6 or after < 0.65 * before:
                raise ValueError(f"edit changed the shape ({before} -> {after} words): {new}")
        except Exception as e:  # noqa: BLE001 — the draft is still usable
            log.warning("edit pass failed (%s); keeping the draft", str(e)[:160])
            return lines
        lines = [{**ln, "text": t} for ln, t in zip(lines, new)]
        if not (too_long(lines) or formal_words(lines)):
            break
    return lines


def write(recent: list[dict], attempts: int = 3) -> dict:
    """The next episode: series -> game -> staged sketch -> edit."""
    from automation.comedy.learn import playbook_prompt
    series = choose_series(recent)
    sr = SERIES[series]
    ep, serial = episode(series, recent)
    game = ideas.pick(series, recent, serial)
    pair = game["pair"]
    prompt = STAGE.format(show=SHOW, label=label(series, ep), today=f"{dt.date.today():%d %B %Y}", topical=topical(),
                          game=game["game"], a=bible(pair[0]), b=bible(pair[1]), serial=serial,
                          playbook=playbook_prompt(), button=sr["button"], max_words=MAX_WORDS, ids=pair,
                          emotions=EMOTIONS, actions=ACTIONS, sfx=SFX, places=sr["places"])
    err = ""
    for _ in range(attempts):
        text = llm.ask(prompt + (f"\nYour last answer was rejected: {err}. Fix that." if err else ""), temperature=0.8)
        try:
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
            s = clean(data, pair, sr["places"])
        except (ValueError, TypeError, AttributeError) as e:
            err = str(e)[:200]
            continue
        log.info("draft: %s", " / ".join(f"{ln['who']}: {ln['text']}" for ln in s["lines"]))
        s["lines"] = edit(s["lines"])
        if not (problem := unclear(s)):
            break
        err = f"a test viewer could not follow it ({problem}); make every line follow from the one before"
    else:
        raise ValueError(f"no usable script after {attempts} tries: {err}")
    s.update(series=series, episode=ep, label=label(series, ep), game=game["game"], idea_family=game["family"],
             characters=[{"id": c, **{k: CAST[c][k] for k in ("name", "voice", "look", "color")}} for c in pair])
    s["id"] = f"{series}_{ep}"
    log.info("%s: %s | %s", s["label"], s["title"], " / ".join(f"{ln['who']}: {ln['text']}" for ln in s["lines"]))
    return s
