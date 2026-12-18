"""Which comic "game" an episode plays: brainstorm many, then select (the step LLM humour pipelines get wrong).

1. Two model families (Gemini, then an OpenRouter :free model) each list true, specific observations about what
   Indian homes are living through now, then pitch one-sentence games for the series.
2. Near-repeats of each other and of recent episodes are dropped.
3. Every pair compared head to head (a round-robin) by BOTH families, each pair's order shuffled; the game that
   wins the most duels is played. Absolute 1-10 scores collapse to the same number, and a model judging its own
   family's jokes picks itself. One call per family: the free tier allows only a few requests a minute.
"""
from __future__ import annotations

import datetime as dt
import difflib
import itertools
import json
import logging
import random

from automation import llm
from automation.comedy.cast import SHOW, SERIES, bible, topical

log = logging.getLogger("viral_reels.comedy.ideas")
FAMILIES = ("gemini", "openrouter")
MAX_GAMES = 8  # 28 duels per judge

PITCH = """You write "{show}", a Hindi cartoon sitcom on Instagram Reels about one desi family.
SERIES: {label}. {game}
CAST (pick the episode's pair from these pairs: {pairs}):
{cast}
WHAT INDIAN HOMES ARE LIVING THROUGH NOW ({today}): {topical}
{serial}{playbook}
STEP 1: list 15 specific, TRUE observations about situations this series could cover right now: the exact object,
phrase, price, ritual or excuse every Indian household recognises. Specific beats clever.
STEP 2: pitch {n} different episode GAMES. A game is ONE sentence: the character's unusual behaviour in one concrete
situation, e.g. "Mummy times everyone's bath by the pressure-cooker whistle to cut the geyser bill". A viewer must
get it in 3 seconds and instantly think of someone to send it to ("ye bilkul meri mummy hai").
Give each a "p": how likely another writer is to pitch the same idea (0-1). At least half must have p < 0.3:
unusual angles that are still instantly true.
Never: a pun or wordplay as the joke, innuendo, religion, caste, region, politics, body-shaming, real people.
Never repeat these recent games: {recent}
Return ONLY JSON: {{"observations": ["..."], "games": [{{"game": "one sentence in English", "pair": ["id", "id"],
"p": 0.2}}]}}
"""

DUEL = """You pick episode ideas for "{show}", a Hindi family sitcom on Instagram Reels. For each pair, which idea
will more viewers send to their family WhatsApp group or a friend? Judge on first impression: the behaviour is clear
in 3 seconds, true to life (people see their own mummy/papa/dadi in it), has room to escalate twice, and is
affectionate rather than mean. Losers: clichés everyone has seen, puns, ideas that need explaining.
{pairs}
Return ONLY JSON: {{"winners": ["A" or "B", one per pair, in order]}}
"""


def similar(a: str, b: str) -> bool:
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() > 0.6


def dedupe(games: list[dict], recent: list[str]) -> list[dict]:
    out: list[dict] = []
    for g in games:
        if not any(similar(g["game"], x) for x in recent + [o["game"] for o in out]):
            out.append(g)
    return out


def _json(text: str) -> dict:
    return json.loads(text[text.index("{"):text.rindex("}") + 1])


def pitch(series: str, recent: list[dict], serial: str = "", n: int = 4) -> list[dict]:
    """Games from every family that answers; each tagged with the family that wrote it."""
    from automation.comedy.learn import playbook_prompt
    sr = SERIES[series]
    ids = sorted({c for p in sr["pairs"] for c in p})
    done = [r["game"] for r in recent if r.get("game")][-40:]
    prompt = PITCH.format(show=SHOW, label=sr["label"], game=sr["game"], pairs=sr["pairs"],
                          cast="\n".join(bible(c) for c in ids), today=f"{dt.date.today():%d %B %Y}",
                          topical=topical(), serial=serial, playbook=playbook_prompt(), n=n,
                          recent="; ".join(done[-15:]) or "(none yet)")
    games = []
    for fam in FAMILIES:
        try:
            got = _json(llm.ask(prompt, temperature=1.0, family=fam)).get("games", [])
        except Exception as e:  # noqa: BLE001 — the other family still pitches
            log.warning("%s pitches failed: %s", fam, str(e)[:160])
            continue
        for g in got:
            pair = g.get("pair") if isinstance(g, dict) else None
            if isinstance(g, dict) and g.get("game") and pair in sr["pairs"]:
                games.append({"game": str(g["game"]).strip(), "pair": pair, "family": fam})
    games = dedupe(games, done)
    if not games:
        raise ValueError(f"no usable games for {series}")
    return games


def _votes(pairs: list[tuple[dict, dict]], family: str) -> list[int] | None:
    """Index (0/1) of the winner of each pair according to one family, the order of each pair shuffled."""
    flips = [random.random() < 0.5 for _ in pairs]
    listing = "\n".join(f"{i}. A: {(b if f else a)['game']} | B: {(a if f else b)['game']}"
                        for i, ((a, b), f) in enumerate(zip(pairs, flips)))
    try:
        w = _json(llm.ask(DUEL.format(show=SHOW, pairs=listing), temperature=0.2, family=family))["winners"]
        if len(w) != len(pairs) or any(x not in ("A", "B") for x in w):
            raise ValueError(f"bad winners {w}")
    except Exception as e:  # noqa: BLE001
        log.warning("%s judge failed: %s", family, str(e)[:160])
        return None
    return [int((x == "B") != f) for x, f in zip(w, flips)]


def round_robin(games: list[dict]) -> dict:
    """The game that wins the most head-to-head duels across both judges (ties, or no judge at all: random)."""
    field = games[:MAX_GAMES]
    pairs = list(itertools.combinations(field, 2))
    if not pairs:
        return field[0]
    wins = {id(g): random.random() * 0.1 for g in field}  # the fraction only breaks ties
    for votes in (v for v in (_votes(pairs, fam) for fam in FAMILIES) if v):
        for (a, b), v in zip(pairs, votes):
            wins[id(b if v else a)] += 1
    return max(field, key=lambda g: wins[id(g)])


def pick(series: str, recent: list[dict], serial: str = "") -> dict:
    games = pitch(series, recent, serial)
    win = round_robin(games)
    log.info("%d games for %s; winner (%s): %s", len(games), series, win["family"], win["game"])
    return win
