"""AI writes one short Hindi cartoon sketch: characters (look + voice), setting, dialogue, punchline.
Free models only (automation.llm). Recent reels are passed in so places, names, voices and joke themes rotate."""
from __future__ import annotations

import json
import logging
import re

from automation import llm

log = logging.getLogger("viral_reels.comedy.script")

PLACES = ["living_room", "kitchen", "classroom", "office", "chai_stall", "park", "hospital", "kirana_shop", "wedding",
          "bus_stop", "police_station", "gym", "doctor_clinic", "train_coach", "rooftop", "heaven_gate", "haunted_house"]
SFX = ["none", "boing", "punch", "drum_roll", "gong", "evil_laugh", "cartoon_laugh", "applause"]
END_SOUNDS = ["crowd_laugh", "evil_crowd_laugh", "sad_trombone", "badum"]
EMOTIONS = ["neutral", "happy", "angry", "shocked", "sad", "smug", "confused", "laughing", "scared", "shy"]
ACTIONS = ["none", "jump", "shake", "facepalm", "point", "fall", "dance", "wave", "laugh", "shrug", "nod", "walk_in",
           "run_away", "spin", "slap_table", "cry"]
LOOK = {
    "body": ["thin", "round", "tall", "short", "kid", "muscular"],
    "head": ["round", "oval", "square", "long"],
    "hair": ["bald", "spiky", "side_part", "long", "bun", "curly", "ponytail", "cap", "turban", "receding", "puff", "braid",
             "crown"],
    "mustache": ["none", "thin", "thick", "handlebar"],
    "beard": ["none", "stubble", "full", "goatee"],
    "glasses": ["none", "round", "square", "sunglasses"],
    "outfit": ["kurta", "shirt", "tshirt", "saree", "suit", "uniform", "vest", "hoodie", "lab_coat", "school", "robe",
               "ghost_sheet"],
    "accessory": ["none", "tie", "chain", "scarf", "bindi", "earrings", "tilak", "watch", "gamcha"],
    "eyes": ["normal", "big", "sleepy", "small"],
}
SKINS = ["#f1c27d", "#e0ac69", "#c68642", "#8d5524", "#ffdbac", "#d4a373"]


def prompt(recent: list[dict], voices: dict[str, str]) -> str:
    rec = "\n".join(f"- {r.get('title')} | place {r.get('place')} | names {', '.join(r.get('names', []))} | "
                    f"voices {', '.join(r.get('voices', []))} | theme {r.get('theme')}" for r in recent[-12:]) or "- (none yet)"
    vlist = "\n".join(f"  {k}: {v}" for k, v in voices.items())
    look = "\n".join(f"  {k}: {' | '.join(v)}" for k, v in LOOK.items())
    return f"""You are the head writer of a viral Hindi cartoon comedy channel (Instagram Reels + YouTube Shorts),
known for savage, slightly dark desi humour that makes people laugh out loud and send it to friends.
Write a fresh 15-30 second sketch. Return ONLY JSON.

WHAT MAKES PEOPLE LAUGH AND SHARE
1. HOOK (first 2 seconds): the first spoken line drops the viewer into a situation that already feels wrong or
   loaded ("डॉक्टर साहब, ऑपरेशन के बाद मैं गिटार बजा पाऊँगा?"). hook_text: on-screen teaser, max 7 words,
   promises a twist without giving it away ("आख़िरी लाइन पर दिमाग़ हिल जाएगा").
2. MISDIRECTION: the setup makes the viewer expect one thing; the punchline flips it. The funniest punchlines
   reveal something the viewer did not see coming, recast everything before it, and are SHORT (the last 3-8 words
   carry the hit). Never explain the joke. Never end on a moral.
3. DARK EDGE (we like it a little dark): death and Yamraj, ghosts, hospital bills, doctors who don't care, savage
   relatives, marriage as a prison, bosses as tyrants, exam results, kids with zero filter, inheritance and wills,
   insurance, "log kya kahenge", unemployment, dating disasters, gold-digging relatives. Deadpan cruelty, brutal
   honesty, irony, gallows humour.
   Hard limits (the account must stay up): no suicide or self-harm, no sexual content, no slurs, no religion, caste,
   politics, region or body-shaming, no real people, no violence played as admirable, nothing about real tragedies.
4. ESCALATION: each line makes it worse or weirder (rule of three works: two normal beats, third one breaks).
5. Simple spoken Hindi in Devanagari, the way people actually talk (Hinglish words in Devanagari are fine: "बॉस",
   "मोबाइल"). Each line max 14 words. Total 30-70 words. No emojis. Use "!", "?", "..." so the actors can perform it.
6. Every reel must feel NEW: different situation, place, character types, names, voices and joke engine
   (misdirection, savage reply, dark twist, deadpan, kid logic, irony, absurd escalation, callback) from these:
{rec}

CHARACTERS: 2 or 3, visually and vocally distinct (contrast body, hair, outfit colour). Give each:
  "id": short english slug, "name": Hindi name or role (e.g. "पप्पू", "शर्मा जी", "यमराज", "भूत"),
  "look": pick one value for each key (Yamraj/kings: hair "crown" + outfit "robe"; ghosts: outfit "ghost_sheet"):
{look}
     plus "skin" (one of {SKINS}), "hair_color", "outfit_color", "pants_color" (hex colours, pick lively ones),
  "voice": one of these voice profiles (no two characters share one; match age and gender):
{vlist}

LINES: [{{"who": id, "text": Hindi line, "emotion": one of {EMOTIONS},
          "delivery": "how to act it in English, e.g. 'whispers, then screams the last word', 'deadpan, long pause
                       before the last word', 'laughs mid-sentence'",
          "action": one of {ACTIONS}, "sfx": one of {SFX},
          "reactions": {{other_character_id: emotion}}  (how the listeners react during this line)}}]
Vary actions (not the same twice in a row); "walk_in" only on a character's first line, "run_away" only on their
last line. sfx: at most 2 lines with a sound, only where it lands a beat. The punchline's reactions are big.
"end_sound": the sting after the punchline, one of {END_SOUNDS} (evil_crowd_laugh suits dark endings,
sad_trombone suits a loser ending). A crowd laugh always plays after it.

Write THREE different sketches (different situations and joke engines).
JSON: {{"candidates": [sketch, sketch, sketch]}}
where each sketch is:
{{"id": "english_snake_case_slug", "title": "Hindi title", "theme": "2-4 english words", "joke_style": str,
  "hook_text": str, "place": one of {PLACES}, "time": "day"|"evening"|"night",
  "sign_text": "optional 1-3 Hindi words for a sign/board in the scene, or empty",
  "wall": "hex colour of the walls (pick a fresh one)", "accent": "hex colour of curtains/sofa/awning",
  "characters": [...], "lines": [...], "end_sound": str,
  "caption": "Hindi Instagram caption, 1-2 lines, ends with a question to the viewer",
  "hashtags": ["#hindicomedy", ...8 total]}}
"""


def _pick(v, options, default):
    return v if v in options else default


def clean(s: dict, voices: dict[str, str]) -> dict:
    """Repair what the model got slightly wrong; raise ValueError on what can't be repaired."""
    chars = s.get("characters") or []
    if not 2 <= len(chars) <= 3:
        raise ValueError("need 2-3 characters")
    used = set()
    for c in chars:
        c["id"] = re.sub(r"[^a-z0-9_]", "", str(c.get("id", "")).lower()) or f"c{len(used)}"
        look = c.setdefault("look", {})
        for k, opts in LOOK.items():
            look[k] = _pick(look.get(k), opts, opts[0])
        for k, d in (("skin", "#e0ac69"), ("hair_color", "#1b1b1b"), ("outfit_color", "#3a7bd5"), ("pants_color", "#2d3436")):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(look.get(k, ""))):
                look[k] = d
        v = c.get("voice") if c.get("voice") in voices else next(x for x in voices if x not in used)
        if v in used:
            v = next(x for x in voices if x not in used)
        c["voice"] = v
        used.add(v)
    ids = {c["id"] for c in chars}
    lines = [ln for ln in s.get("lines") or [] if ln.get("who") in ids and str(ln.get("text", "")).strip()]
    if not 3 <= len(lines) <= 9:
        raise ValueError(f"need 3-9 lines with known speakers, got {len(lines)}")
    for ln in lines:
        ln["text"] = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", ln["text"]).strip()
        ln["emotion"] = _pick(ln.get("emotion"), EMOTIONS, "neutral")
        ln["action"] = _pick(ln.get("action"), ACTIONS, "none")
        ln["sfx"] = _pick(ln.get("sfx"), SFX, "none")
        ln["delivery"] = str(ln.get("delivery") or "")[:160]
        ln["reactions"] = {k: v for k, v in (ln.get("reactions") or {}).items() if k in ids and v in EMOTIONS}
    words = sum(len(ln["text"].split()) for ln in lines)
    if not 20 <= words <= 95:
        raise ValueError(f"{words} words: keep it 35-75")
    s["lines"] = lines
    s["place"] = _pick(s.get("place"), PLACES, "living_room")
    s["end_sound"] = _pick(s.get("end_sound"), END_SOUNDS, "badum")
    for k in ("wall", "accent"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get(k, ""))):
            s.pop(k, None)
    s["time"] = _pick(s.get("time"), ["day", "evening", "night"], "day")
    s["id"] = re.sub(r"[^a-z0-9_]", "", str(s.get("id", "")).lower())[:50] or "joke"
    s["hook_text"] = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", str(s.get("hook_text", ""))).strip()[:60]
    return s


EDITOR = """You are a ruthless Indian comedy editor (think the sharpest writers of desi stand-up and sketch shows).
Below are 3 draft Hindi cartoon sketches as JSON. For each, score 1-10 how hard a 20-30 year old Indian would laugh
and want to share it (be harsh: predictable = 4, groan = 5, real laugh = 8+).
Take the best one and PUNCH IT UP: sharper misdirection, a shorter and more savage or darker punchline (the hit in
the last 3-8 words), cut any line that doesn't build, keep it 30-70 words, keep the same JSON fields, character ids,
looks and voices. Keep the hard limits (no suicide/self-harm, sexual content, slurs, religion, caste, politics,
body-shaming, real people). Make each "delivery" a vivid acting note.
Return ONLY JSON: {{"scores": [n, n, n], "best": index, "why": "one line", "sketch": <the punched-up sketch>}}

DRAFTS:
{drafts}
"""


def edit(cands: list[dict], voices: dict[str, str]) -> dict:
    """Second opinion: score the drafts, keep the funniest, sharpen it. Falls back to the first draft."""
    try:
        text = llm.ask(EDITOR.format(drafts=json.dumps(cands, ensure_ascii=False)), temperature=0.7)
        data = json.loads(text[text.index("{"):text.rindex("}") + 1])
        log.info("editor scores %s, best %s: %s", data.get("scores"), data.get("best"), str(data.get("why"))[:120])
        return clean(data["sketch"], voices)
    except Exception as e:  # noqa: BLE001 — the drafts are still good enough to use
        log.warning("editor pass failed (%s); using the first draft", str(e)[:150])
        return cands[0]


def write(recent: list[dict], voices: dict[str, str], attempts: int = 3) -> dict:
    """Three drafts from the writer, then the editor picks and punches up the funniest."""
    err = ""
    for _ in range(attempts):
        text = llm.ask(prompt(recent, voices) + (f"\nYour last answer was rejected: {err}. Fix that." if err else ""))
        try:
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
            raw = data.get("candidates") or [data]
            cands = []
            for c in raw:
                try:
                    cands.append(clean(c, voices))
                except (ValueError, StopIteration, TypeError, AttributeError) as e:
                    err = str(e)[:200]
            if cands:
                return edit(cands, voices) if len(cands) > 1 else cands[0]
            raise ValueError(err)
        except (ValueError, json.JSONDecodeError, StopIteration) as e:
            err = str(e)[:200]
    raise ValueError(f"no usable script after {attempts} tries: {err}")
