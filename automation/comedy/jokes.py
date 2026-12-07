"""Joke first, sketch second. The AI brainstorms many short dark Hindi jokes, a harsh judge picks the one most
likely to make people laugh against their will, and only then is a sketch built around that punchline.

The examples below set the TONE (dark, savage, a hidden selfish motive revealed at the last second). They are
never reused as jokes."""
from __future__ import annotations

import json
import logging
import os

from automation import llm

log = logging.getLogger("viral_reels.comedy.jokes")
# Slow reasoning model on the free key: too slow to brainstorm (>5 min), but a sharp, harsh judge.
JUDGE_MODELS = tuple(m for m in os.getenv("COMEDY_JUDGE_MODELS", "gemini-4-hydrogen").split(",") if m)

STYLE = """
EXAMPLES OF THE TONE WE WANT (score 8-9/10). Never reuse them; beat them.
1. यमराज: "चलो शर्मा जी, टाइम पूरा हुआ।" / शर्मा जी: "रुकिए, जाने से पहले एक आख़िरी काम है।" /
   यमराज: "परिवार से मिलना है?" / शर्मा जी: "नहीं, वाई-फाई का पासवर्ड बदलना है। मेरे बाद फ़्री में चलाएँगे?"
2. टीचर: "चिंटू, बड़े होकर क्या बनोगे?" / चिंटू: "दादाजी जितना अमीर।" / टीचर: "शाबाश! मेहनत करोगे?" /
   चिंटू: "नहीं मैडम, बस उनकी वसीयत का इंतज़ार।"
3. एजेंट: "ये पॉलिसी लीजिए, आपके मरने पर परिवार को एक करोड़!" / पति: "और अगर मैं नहीं मरा?" /
   एजेंट (पत्नी की तरफ़ मुड़कर): "मैडम, प्लान आप समझ लीजिए।"
4. यमराज: "नाम?" / आदमी: "रमेश... पर मेरा टाइम तो बाकी था!" / यमराज: "पता है, ग़लत रमेश उठा लिया।
   वापस भेजने का फ़ॉर्म सरकारी है, सात साल लगेंगे।"
5. अंतिम संस्कार में रिश्तेदार: "बड़े भले आदमी थे, मुझसे पाँच हज़ार उधार लिए थे।" / बेटा: "जानता हूँ अंकल,
   जाते-जाते बोले थे, ऊपर आकर ले लेना।"
6. भूत: "मैं इस घर में सौ साल से भटक रहा हूँ!" / नया किरायेदार: "सौ साल? और मालिक ने किराया नहीं बढ़ाया?" /
   भूत: "बढ़ाया था... इसीलिए तो भूत बना।"
7. बीवी: "मेरे मरने के बाद दूसरी शादी करोगे?" / पति: "पागल हो? ... इतनी अच्छी किस्मत कहाँ मेरी।"
8. डॉक्टर: "बधाई हो, ऑपरेशन सफल रहा!" / मरीज़: "थैंक यू डॉक्टर!" / डॉक्टर: "अरे आपको नहीं, आपके
   बेटे को बोल रहा था, बिल वो भरेगा।"

WHY THEY WORK: the setup makes you expect love, duty or grief; the punchline reveals greed, laziness, cruelty or
a dark truth everyone recognises. Short. The hit lands in the last few words. No explanation after it.
"""

REF = ('एजेंट: "ये पॉलिसी लीजिए, आपके मरने पर परिवार को एक करोड़!" / पति: "और अगर मैं नहीं मरा?" / '
       'एजेंट (पत्नी की तरफ़ मुड़कर): "मैडम, प्लान आप समझ लीजिए।"')

BRAINSTORM = """You are India's darkest, sharpest sketch-comedy writer. Pitch {n} ORIGINAL dark Hindi jokes for a
cartoon Reel (2-3 characters, 3-6 short lines). People must laugh even if they don't want to.
EVERY joke must be properly DARK: it must involve death, dying, the afterlife, funerals, wills, hospitals, ghosts,
or someone's shocking cruelty/greed toward a loved one. A merely silly, cute or wholesome joke is a failed pitch.
Go as dark as the hard limits allow: the audience should gasp, feel guilty, and laugh anyway.

RELATABLE FIRST (this decides whether people share it): every joke starts from an ordinary situation that a
20-35 year old Indian has personally lived or seen in their own family, e.g. mummy-papa at the dinner table,
a rishtedaar asking "शादी कब?", board results, salary day and EMIs, the WiFi or Netflix password, a group
trip that never happens, the boss on leave days, the neighbour aunty, wedding food, property and the
family will, saving money on everything, dadi's old remedies. The darkness comes from a selfish, greedy, lazy
or brutally honest truth that people recognise in THEIR relatives ("ye toh mere chacha hain"), revealed in
the last few words.
NOT relatable (never pitch these): organ selling or kidney trades, murder, poisoning, kidnapping, bombs,
crime plots, surgery gore, absurd hospital scams, anything a normal family would never actually say.
Mentioning death, a funeral, an old age, a will or Yamraj is fine; violence and crime are not.
{playbook}{style}
Use different engines across your pitches: hidden selfish motive, savage reply, kid with zero filter, afterlife
bureaucracy (Yamraj, Chitragupta, heaven queue), deadpan about death, marriage misery, office/boss cruelty,
relatives at funerals or weddings, inheritance greed, stingy parents, ghosts with mundane problems, literal
misunderstanding, the victim turns out to be worse.
Hard limits: no suicide or self-harm, no sexual content, no slurs, no religion, caste, politics, region or
body-shaming, no real people or real tragedies.
Do NOT repeat these recent punchlines or their ideas:
{recent}
VARIETY (viewers unfollow a channel that repeats itself): our last reels were set in / about: {themes}.
At most 2 of your pitches may use those settings or subjects; spread the rest across different worlds
(home, school, office, wedding, afterlife, ghosts, shop, travel, friends, neighbours...).
Return ONLY JSON: {{"jokes": [{{"setup": "the situation in one line", "dialogue": "the full joke, lines separated
by ' / ' with speaker names", "punchline": "the last line", "engine": "which engine"}}]}}
"""

JUDGE = """You are a brutal judge for a Hindi dark-comedy Reels channel. Score each joke 1-10 for how hard a
20-35 year old Indian would laugh AND send it to a specific friend or the family group saying "ye toh apne ghar
ki baat hai". Relatability is half the score: the situation must be one they have lived. Score 4 at most any
joke built on crime, violence, organ trades, poisoning or absurd scams, however dark (predictable or old = 3-4, mild smile = 5-6,
real laugh = 7-8, can't stop laughing = 9-10). Subtract 2 from a joke set in the same world as our last reels
({themes}): the feed must feel fresh. A joke that is NOT dark (no death, afterlife, illness, ghosts or
shocking cruelty) scores 4 at most, however clever. Reward surprise, darkness, recognisable truth and brevity; punish
jokes that are old, explained, preachy, unclear without context, or that break these limits: suicide/self-harm,
sexual content, slurs, religion, caste, politics, body-shaming, real people.
For reference, this one is a 8: {ref}
{playbook}JOKES:
{jokes}
Return ONLY JSON: {{"scores": [one number per joke, in order], "best": index of the funniest,
"sharper_punchline": "the best joke's punchline made even shorter and harder-hitting (or unchanged)",
"why": "one line"}}
"""


def pick(recent_punchlines: list[str], n: int = 12, recent_themes: list[str] = ()) -> dict:
    """Brainstorm n jokes, judge them, return the winner {setup, dialogue, punchline, engine, score}."""
    from automation.comedy.learn import playbook_prompt
    pb = playbook_prompt()
    recent = "\n".join(f"- {p}" for p in recent_punchlines[-25:]) or "- (none yet)"
    for attempt in range(3):  # free models under load sometimes return broken JSON: ask again, never lose the slot
        text = llm.ask(BRAINSTORM.format(n=n, style=STYLE, recent=recent, playbook=pb, themes="; ".join(recent_themes[-5:]) or "(none yet)"), temperature=1.0)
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
    listing = "\n".join(f"{i}. {j['dialogue']}" for i, j in enumerate(jokes))
    try:
        text = llm.ask(JUDGE.format(ref=REF, jokes=listing, playbook=pb, themes="; ".join(recent_themes[-3:]) or "(none yet)"), temperature=0.2, prefer=JUDGE_MODELS)
        verdict = json.loads(text[text.index("{"):text.rindex("}") + 1])
        best = verdict.get("best", 0)
        best = best if isinstance(best, int) and 0 <= best < len(jokes) else 0
        win = {**jokes[best], "score": (verdict.get("scores") or [None] * len(jokes))[best]}
        if verdict.get("sharper_punchline"):
            win["sharper_punchline"] = verdict["sharper_punchline"]
        log.info("judge scores %s -> #%d (%s): %s", verdict.get("scores"), best, win.get("engine"), str(verdict.get("why"))[:120])
        return win
    except Exception as e:  # noqa: BLE001 — an unjudged pitch from a strong writer is still usable
        log.warning("judge failed (%s); using the first pitch", str(e)[:120])
        return jokes[0]
