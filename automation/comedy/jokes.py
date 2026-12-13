"""Joke first, sketch second. The AI brainstorms many short dark Hindi jokes, a harsh judge picks the one most
likely to make people laugh against their will, and only then is a sketch built around that punchline.

The examples below set the TONE (dark, savage, a hidden selfish motive revealed at the last second). They are
never reused as jokes."""
from __future__ import annotations

import json
import logging
import os
import random
import re

from automation import llm

log = logging.getLogger("viral_reels.comedy.jokes")
# Slow reasoning model on the free key: too slow to brainstorm (>5 min), but a sharp, harsh judge.
JUDGE_MODELS = tuple(m for m in os.getenv("COMEDY_JUDGE_MODELS", "gemini-4-hydrogen").split(",") if m)

STYLE = """
EXAMPLES OF THE TONE WE WANT (score 8-9/10): savage, petty, brutally honest, a little evil. Never reuse them.
1. आंटी: "बेटा, शादी कब कर रहे हो?" / लड़का: "आप बताइए आंटी, आप कब तक हो?"
2. यमराज: "चलो शर्मा जी, टाइम पूरा हुआ।" / शर्मा जी: "रुकिए, एक आख़िरी काम।" / यमराज: "परिवार से मिलना है?" /
   शर्मा जी: "नहीं, वाई-फाई का पासवर्ड बदलना है। मेरे बाद फ़्री में चलाएँगे?"
3. पत्नी: "शादी से पहले तुम चाँद-तारे तोड़ लाने वाले थे!" / पति: "और तुम कहती थी तुम्हें बस मेरा प्यार चाहिए।" /
   पत्नी: "तो?" / पति: "दोनों ने झूठ बोला। हिसाब बराबर।"
4. दोस्त: "भाई, गोवा का प्लान फ़ाइनल!" / दूसरा: "सच में? पैसे, छुट्टी, टिकट?" / दोस्त: "नहीं... बस प्लान फ़ाइनल है, हर साल की तरह।"
5. एजेंट: "ये पॉलिसी लीजिए, आपके मरने पर परिवार को एक करोड़!" / पति: "और अगर मैं नहीं मरा?" /
   एजेंट (पत्नी की तरफ़ मुड़कर): "मैडम, प्लान आप समझ लीजिए।"
6. भूत: "मैं इस घर में सौ साल से भटक रहा हूँ!" / किरायेदार: "सौ साल? और मालिक ने किराया नहीं बढ़ाया?" /
   भूत: "बढ़ाया था... इसीलिए तो भूत बना।"

WHY THEY WORK: the setup makes you expect politeness, love or duty; the last few words reveal greed, laziness,
pettiness or a truth nobody says out loud. Short. No explanation after the hit.
"""

REF = ('पत्नी: "शादी से पहले तुम चाँद-तारे तोड़ लाने वाले थे!" / पति: "और तुम कहती थी तुम्हें बस मेरा प्यार चाहिए।" / '
       'पत्नी: "तो?" / पति: "दोनों ने झूठ बोला। हिसाब बराबर।"')

# Every reel is set in a different world; the daily stats decide which worlds come up more often.
WORLDS = {
    "pati_patni": "पति-पत्नी: shopping, maayka, anniversaries, the remote, who's right",
    "school": "school, tuition, exams, report cards, teachers, parent-teacher meetings",
    "doctor": "doctor's clinic: fees, diets, tests, self-diagnosis from Google (not ICU/death)",
    "office": "office: boss, appraisals, leave, WFH calls, salary day, interviews",
    "family": "mummy-papa: pocket money, stinginess, the AC, comparing you to Sharma ji's son",
    "siblings": "bhai-behen: fights, the remote, rakhi gifts, blaming each other",
    "saas_bahu": "saas-bahu, devrani-jethani, jija-sali, nanad-bhabhi household politics",
    "love": "dating, crushes, breakups, arranged-marriage meetings, rishta aunties",
    "friends": "dosti: borrowing money, trips that never happen, roommates, group chats",
    "police_chor": "chor-police, traffic challan, court, lawyers",
    "shop": "dukandar-grahak, sabziwala, doodhwala, bargaining, the maid, delivery boys",
    "kids": "a kid with zero filter embarrassing the adults",
    "neighbours": "padosi: the society WhatsApp group, gossip aunty, parking fights",
    "money": "EMI, UPI splits, credit cards, kanjoosi, splitting the bill",
    "afterlife": "Yamraj, Chitragupta, heaven's queue, ghosts with everyday problems",
}
# Joke shapes. Each reel gets a few not used in the last reels, so the feed doesn't turn into one formula
# (it did: 10 reels in a row of "someone sends a ₹ bill for something").
ENGINES = {
    "savage_reply": "an innocent question gets a brutally honest comeback",
    "kid_no_filter": "a kid says out loud what the adults hide",
    "literal": "someone takes a phrase literally, with a selfish result",
    "victim_worse": "the one complaining turns out to be the bigger villain",
    "role_reversal": "the expected roles flip (kid lectures papa, bahu manages saas, employee fires boss)",
    "escalation": "each line raises the stakes until the absurd last line",
    "hidden_motive": "the caring act turns out to have a selfish reason",
    "callback": "the last line turns the first line upside down",
    "deadpan_truth": "someone calmly says the thing everyone thinks and nobody says",
    "misunderstanding": "two people talk about different things; the reveal is petty",
    "double_meaning": "every line sounds naughty (adult double meaning) but the words stay clean; the last line "
                      "reveals the innocent or savage real meaning, or a clean line lands a naughty thought",
}
DOUBLE_BONUS = float(os.getenv("COMEDY_DOUBLE_BONUS", "2"))
ADULT_OK = {"pati_patni", "love", "saas_bahu", "office", "friends", "neighbours", "doctor", "shop", "police_chor"}
DEATH = ("मर", "मौत", "देहांत", "तेरहवीं", "अंतिम", "श्मशान", "वसीयत", "वेंटिलेटर", "ICU", "आईसीयू", "एक्सपायरी", "यमराज",
         "भूत", "स्वर्ग", "दादाजी", "दादी", "funeral", "death")


def choose_worlds(recent: list[dict], k: int = 3) -> list[str]:
    """k worlds for this reel: none of the last 6 reels' worlds, weighted by how each world performs for us."""
    from automation.comedy.learn import world_weights
    used = {r.get("world") for r in recent[-6:]}
    pool = [w for w in WORLDS if w not in used] or list(WORLDS)
    weights = world_weights()
    out = []
    while pool and len(out) < k:
        w = random.choices(pool, [weights.get(x, 1.3) for x in pool])[0]  # unknown worlds get an exploration bonus
        out.append(w)
        pool.remove(w)
    return out


MONEY = ("₹", "रुपये", "रुपए", "UPI", "बिल", "हिसाब", "किराया", "फ़ीस", "फीस", "पैसे", "EMI")


def adult_rule(worlds: list[str], recent: list[dict] = ()) -> str:
    """Adult flavour: double-meaning (dvi-arthi) jokes in the grown-up worlds; never near kids, and not after
    the last 2 reels already were double meaning (so it stays a flavour, not the whole feed)."""
    ok = [w for w in worlds if w in ADULT_OK]
    if not ok or any(r.get("engine") == "double_meaning" for r in recent[-2:]):
        return "No double meaning in this batch."
    return (f"ADULT FLAVOUR: about 4 pitches should be desi double-meaning jokes, set in {', '.join(ok)}: the "
            "audience's mind goes to the gutter, the words stay clean enough for TV (no explicit words, body parts or "
            "acts), and the punchline flips it: an innocent meaning that makes them laugh at their own dirty mind, or "
            "a savage reveal. Adults only: never kids or students in these, never non-consent.")


def choose_engines(recent: list[dict], k: int = 4) -> list[str]:
    used = {r.get("engine") for r in recent[-3:]}
    pool = [e for e in ENGINES if e not in used]
    return random.sample(pool, min(k, len(pool)))


def money_rule(recent: list[dict]) -> str:
    """'Someone charges money for X' became the default joke; it may return only after a break."""
    hits = sum(any(w in f"{r.get('punchline', '')} {r.get('hook_text', '')}" for w in MONEY) for r in recent[-3:])
    if hits >= 2:
        return ("THIS BATCH: NO money punchlines: no bills, ₹ amounts, UPI, rent, fees, hisaab or splitting costs. "
                "Our last reels all ended on money; the audience is tired of it.")
    return "At most 2 pitches may end on money (bills, ₹, UPI, hisaab)."


def death_rule(recent: list[dict]) -> str:
    """Death/funeral jokes are capped: one in four reels at most."""
    text = " ".join(f"{r.get('punchline', '')} {r.get('hook_text', '')} {r.get('theme', '')}" for r in recent[-3:])
    if any(w in text for w in DEATH):
        return ("THIS BATCH: NO death, dying, funerals, terahvi, wills, ICU, Yamraj, ghosts or old relatives dying. "
                "Our last reels used death; find the darkness in pettiness, greed, laziness and brutal honesty.")
    return "At most 3 pitches may touch death or the afterlife; the rest find darkness in everyday cruelty."


BRAINSTORM = """You are India's sharpest, most savage sketch-comedy writer. Pitch {n} ORIGINAL Hindi jokes for a
cartoon Reel (2-3 characters, 3-6 short lines). People must laugh out loud and send it to a friend.
DARK here means SAVAGE: a selfish, petty, greedy, lazy or brutally honest truth said out loud, the thing everyone
thinks and nobody says. Never wholesome, never a pun for its own sake.
{death}

WORLDS FOR THIS REEL (pitch about {per} jokes in each, each a different situation inside it):
{worlds}
RELATABLE FIRST: every joke starts from an ordinary moment a 20-35 year old Indian has personally lived. The twist
is something they recognise in their own wife, boss, chacha or best friend ("ye toh mera dost hai").
Never: crime plots, organ trades, murder, poisoning, kidnapping, surgery gore, absurd scams.

CLASSIC JOKES PEOPLE ARE FORWARDING THIS WEEK (in these worlds). Use them as raw material: keep a premise people
already find funny, then give it a NEW angle, new characters and a sharper, more savage punchline. Never copy a
punchline or retell a joke unchanged (everyone has seen it); a remix must beat the original.
{seeds}
{playbook}{style}
{money}
{adult}
JOKE SHAPES FOR THIS BATCH (use each one at least twice; tag every pitch with its key):
{engines}
SHORT WINS: viewers leave after ~9 seconds, so the punchline must land by then. 3-4 lines, 30 words total at most,
punchline 10 words at most, no line that explains the joke.
Hard limits: no suicide or self-harm, no explicit sexual content (innuendo and double meaning are fine, explicit words or acts are not), anything sexual involving kids or students, no slurs, no religion, caste, politics, region or
body-shaming, no real people or real tragedies.
Do NOT repeat these recent punchlines or their ideas:
{recent}
Return ONLY JSON: {{"jokes": [{{"world": "one of the world keys above", "seed": "id of the classic you remixed or
empty", "setup": "the situation in one line", "dialogue": "the full joke, lines separated by ' / ' with speaker
names", "punchline": "the last line", "engine": "one of the joke shape keys above"}}]}}
"""

PUNCHUP = """You are the punch-up writer on a Hindi comedy show. Make each of these jokes HIT harder, keeping its
premise and its twist. For each one: cut it to 3-4 lines and 30 words at most, make the setup line create
expectation in under 8 words, make the punchline 10 words or fewer with the surprising word as late as natural spoken Hindi word order allows (never twist the grammar for it), delete anything
that explains the joke, and make the characters sound like real people talking (spoken Hindi, Devanagari).
If a joke can't be improved, return it unchanged. Hard limits as before: no suicide/self-harm, explicit sexual content (innuendo and double meaning are fine, explicit words or acts are not), anything sexual involving kids or students,
slurs, religion, caste, politics, body-shaming, real people.
JOKES:
{jokes}
Return ONLY JSON: {{"jokes": [{{"dialogue": "lines separated by ' / ' with speaker names", "punchline": "the last
line"}}, ... one per input joke, same order]}}
"""

JUDGE = """You are a brutal judge for a Hindi comedy Reels channel. Score each joke 1-10 for how hard a 20-35 year
old Indian would laugh AND send it to a specific friend or the family group saying "ye toh apne ghar ki baat hai".
Scale: old, predictable or a known chutkula retold = 2-4; mild smile = 5; real laugh = 6-7; laugh out loud and
share = 8; can't stop laughing = 9-10. Longer than 30 words or a punchline over 10 words: minus 2. USE THE WHOLE SCALE: at most 2 jokes may score 8 or more, and give the
jokes different scores wherever you can tell them apart.
Relatability is half the score. Wholesome or toothless = 5 at most. Crime, violence, organ trades, poisoning or
absurd scams = 4 at most. Reward surprise, a savage truth, brevity and a punchline that lands in the last words;
punish jokes that are explained, preachy, unclear without context, or that break these limits: suicide/self-harm,
explicit sexual content (innuendo and double meaning are fine, explicit words or acts are not), anything sexual involving kids or students, slurs, religion, caste, politics, body-shaming, real people.
A clever double meaning (innocent words, naughty thought, innocent or savage reveal) is a strength, not a risk.
For reference, this one is an 8: {ref}
{playbook}JOKES:
{jokes}
Return ONLY JSON: {{"scores": [one number per joke, in order], "best": index of the funniest,
"sharper_punchline": "the best joke's punchline made even shorter and harder-hitting (or unchanged)",
"why": "one line"}}
"""


def punch_up(jokes: list[dict]) -> list[dict]:
    """Second pass: a punch-up writer tightens every pitch (shorter setup, punchline word last). Keeps the
    originals if the pass fails or returns a different number of jokes."""
    listing = "\n".join(f"{i}. {j['dialogue']}" for i, j in enumerate(jokes))
    try:
        text = llm.ask(PUNCHUP.format(jokes=listing), temperature=0.6)
        better = json.loads(text[text.index("{"):text.rindex("}") + 1])["jokes"]
        if len(better) != len(jokes):
            raise ValueError(f"{len(better)} jokes back for {len(jokes)}")
        return [{**j, "dialogue": b.get("dialogue") or j["dialogue"], "punchline": b.get("punchline") or j["punchline"],
                 "original": j["dialogue"]} for j, b in zip(jokes, better)]
    except Exception as e:  # noqa: BLE001
        log.warning("punch-up failed (%s); judging the first drafts", str(e)[:120])
        return jokes


def pick(recent_reels: list[dict], n: int = 12) -> dict:
    """Brainstorm n jokes in 3 fresh worlds (remixing trending classics from the joke bank), judge them, return
    the winner {world, setup, dialogue, punchline, engine, score}."""
    from automation.comedy import bank
    from automation.comedy.learn import playbook_prompt
    pb = playbook_prompt()
    worlds = choose_worlds(recent_reels)
    seed_jokes = bank.seeds(worlds)
    seeds = "\n".join(f"- [{j['id']}] ({j['world']}) " + " / ".join(j["lines"]) for j in seed_jokes) or "- (none today)"
    recent = "\n".join(f"- {r['punchline']}" for r in recent_reels[-25:] if r.get("punchline")) or "- (none yet)"
    engines = choose_engines(recent_reels)
    prompt = BRAINSTORM.format(n=n, per=max(2, n // len(worlds)), style=STYLE, recent=recent, playbook=pb, seeds=seeds,
                               death=death_rule(recent_reels), worlds="\n".join(f"- {w}: {WORLDS[w]}" for w in worlds),
                               money=money_rule(recent_reels), adult=adult_rule(worlds, recent_reels), engines="\n".join(f"- {e}: {ENGINES[e]}" for e in engines))
    log.info("worlds this reel: %s; %d classics to remix", ", ".join(worlds), len(seed_jokes))
    for attempt in range(3):  # free models under load sometimes return broken JSON: ask again, never lose the slot
        text = llm.ask(prompt, temperature=1.0)
        try:
            jokes = json.loads(text[text.index("{"):text.rindex("}") + 1])["jokes"]
            break
        except (ValueError, KeyError) as e:
            log.warning("brainstorm JSON unusable (%s), asking again", str(e)[:120])
            if attempt == 2:
                raise
    jokes = [j for j in jokes if isinstance(j, dict) and j.get("punchline") and j.get("dialogue")]
    if not jokes:
        raise ValueError("brainstorm returned no jokes")
    jokes = punch_up(jokes)
    listing = "\n".join(f"{i}. {j['dialogue']}" for i, j in enumerate(jokes))
    try:
        text = llm.ask(JUDGE.format(ref=REF, jokes=listing, playbook=pb), temperature=0.2, prefer=JUDGE_MODELS)
        verdict = json.loads(text[text.index("{"):text.rindex("}") + 1])
        best = verdict.get("best", 0)
        best = best if isinstance(best, int) and 0 <= best < len(jokes) else 0
        scores = verdict.get("scores") or []
        judged = best
        if len(scores) == len(jokes) and all(isinstance(x, (int, float)) for x in scores):
            # the channel wants adult flavour: a double-meaning joke gets +DOUBLE_BONUS over the judge's score
            adj = [x + (DOUBLE_BONUS if j.get("engine") == "double_meaning" else 0) for x, j in zip(scores, jokes)]
            best = max(range(len(jokes)), key=lambda i: (adj[i], jokes[i].get("engine") == "double_meaning", i == judged))
        win = {**jokes[best], "score": scores[best] if len(scores) == len(jokes) else None}
        if verdict.get("sharper_punchline") and best == judged:
            win["sharper_punchline"] = re.sub(r'^[^:"]{1,25}:\s*|^"|"$', "", verdict["sharper_punchline"].strip()).strip('"')
        log.info("judge scores %s -> #%d (%s): %s", verdict.get("scores"), best, win.get("engine"), str(verdict.get("why"))[:120])
    except Exception as e:  # noqa: BLE001 — an unjudged pitch from a strong writer is still usable
        log.warning("judge failed (%s); using the first pitch", str(e)[:120])
        win = jokes[0]
    if win.get("world") not in WORLDS:
        win["world"] = worlds[0]
    if win.get("engine") not in ENGINES:
        win["engine"] = engines[0] if engines else None
    bank.mark_used([win.get("seed")])  # a remixed classic is never handed out again
    return win
