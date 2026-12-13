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
# Where each joke world happens (the model once set a neighbours joke in a grocery shop).
WORLD_PLACES = {
    "pati_patni": ["living_room", "kitchen", "rooftop"], "school": ["classroom"], "doctor": ["doctor_clinic", "hospital"],
    "office": ["office"], "family": ["living_room", "kitchen"], "siblings": ["living_room", "rooftop"],
    "saas_bahu": ["kitchen", "living_room"], "love": ["park", "chai_stall", "rooftop"],
    "friends": ["chai_stall", "park", "train_coach", "bus_stop", "gym"], "police_chor": ["police_station"],
    "shop": ["kirana_shop", "chai_stall"], "kids": ["living_room", "classroom", "park"], "neighbours": ["rooftop", "park"],
    "money": ["living_room", "chai_stall", "office"], "afterlife": ["heaven_gate", "haunted_house"],
}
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


def prompt(recent: list[dict], voices: dict[str, str], joke: dict) -> str:
    rec = "\n".join(f"- {r.get('title')} | place {r.get('place')} | names {', '.join(r.get('names', []))} | "
                    f"voices {', '.join(r.get('voices', []))} | theme {r.get('theme')}" for r in recent[-12:]) or "- (none yet)"
    vlist = "\n".join(f"  {k}: {v}" for k, v in voices.items())
    look = "\n".join(f"  {k}: {' | '.join(v)}" for k, v in LOOK.items())
    core = joke.get("dialogue", "")
    punch = joke.get("sharper_punchline") or joke.get("punchline", "")
    from automation.comedy.learn import advice
    hook_tip = advice("hook_advice", "open mid-situation with stakes, never a greeting")
    secs = advice("ideal_seconds", "20")
    cap_tip = advice("caption_advice", "one punchy line that makes people tag a friend")
    cover_tip = advice("cover_advice", "a shocking half-statement that makes people tap to see the rest")
    names = ", ".join(dict.fromkeys(n for r in recent[-10:] for n in r.get("names", []) if n)) or "(none)"
    voices_used = ", ".join(dict.fromkeys(v for r in recent[-3:] for v in r.get("voices", []))) or "(none)"
    hooks = " | ".join(r["hook_text"] for r in recent[-6:] if r.get("hook_text")) or "(none)"
    return f"""You stage savage Hindi cartoon jokes as 15-30 second Reels. The joke is already chosen by our judges:
THE JOKE: {core}
FINAL PUNCHLINE (keep it word for word or make it even shorter; it must be the LAST line): {punch}

Turn it into ONE sketch. Return ONLY JSON.
1. HOOK (decides whether anyone watches): the first spoken line starts IN the situation (no "नमस्ते", no
   introductions) with something at stake: death, money, a secret, a shocking request. Max 10 words.
   hook_text: on-screen teaser shown for the first 2 seconds, max 6 words, creates a curiosity gap that only the
   ending closes and that a viewer can't scroll past, e.g. "पति ने जो जवाब दिया...", "आंटी की बोलती बंद",
   "बॉस को ये नहीं पूछना चाहिए था", "इस दोस्त को टैग करो जो...". Different wording from recent hooks: {hooks}.
   Never spoil the punchline. hook_text and cover_text must be about THIS joke's situation and use only facts
   from its dialogue: never invent amounts, prices or details that aren't in the joke. Our analysis says
   (apply only where it fits this joke): {hook_tip}
   cover_text: 2-4 BIG words for the reel's cover image that make people tap ({cover_tip}). Never the punchline.
2. Keep the joke's misdirection: the setup lines must make the viewer expect love, grief or duty. Do not add
   lines that hint at the twist. Do not add anything after the punchline. Do not soften the darkness.
3. 3-4 lines, each max 10 words, 18-34 words total (viewers leave after ~9 seconds: the punchline must land
   by then), simple spoken Hindi in Devanagari, no emojis. Use "!", "?",
   "..." so the actors can perform it. Our audience data says the dialogue should run about {secs} seconds
   (~2.5 spoken words per second): cut every word that doesn't serve the punchline.
4. Pick the place, time, characters and voices that make it funniest, and different from these recent reels:
{rec}
   NEVER reuse these recent character names: {names}. Prefer voices not used in the last 3 reels ({voices_used}).
5. Keep any double meaning in the joke intact (deliver it straight-faced; the subtitles show the clean words).
   Hard limits: no suicide or self-harm, explicit sexual content (innuendo and double meaning are fine, explicit words or acts are not), anything sexual involving kids or students, slurs, religion, caste, politics, region or body-shaming,
   real people or real tragedies.

CHARACTERS: 2 (a third only if the joke can't work without one: 2 voices are performed as one natural
conversation), visually and vocally distinct (contrast body, hair, outfit colour). Give each:
  "id": short english slug, "name": Hindi name or role (e.g. "पप्पू", "शर्मा जी", "यमराज", "भूत"),
  "look": pick one value for each key (Yamraj/kings: hair "crown" + outfit "robe"; ghosts: outfit "ghost_sheet"):
{look}
     plus "skin" (one of {SKINS}), "hair_color", "outfit_color", "pants_color" (hex colours, pick lively ones),
  "voice": one of these voice profiles (no two characters share one; match age and gender exactly; make
           the two voices contrast: male vs female, old vs young, deep vs squeaky, so listeners never confuse them):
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

JSON:
{{"id": "english_snake_case_slug", "title": "Hindi title", "theme": "2-4 english words", "joke_style": str,
  "hook_text": str, "cover_text": str, "place": one of {WORLD_PLACES.get(joke.get("world") or "", PLACES)}, "time": "day"|"evening"|"night",
  "sign_text": "optional 1-3 Hindi words for a sign/board in the scene, or empty",
  "wall": "hex colour of the walls (pick a fresh one)", "accent": "hex colour of curtains/sofa/awning",
  "characters": [...], "lines": [...], "end_sound": str,
  "caption": "Hindi Instagram caption, 1-2 lines, ends with a question to the viewer ({cap_tip})",
  "hashtags": ["#hindicomedy", ...8 total]}}
"""


def _pick(v, options, default):
    return v if v in options else default


def clean(s: dict, voices: dict[str, str], world: str | None = None) -> dict:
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
    if not 14 <= words <= 42:
        raise ValueError(f"{words} words: keep it 18-34 so the punchline lands before viewers leave")
    if lines[0]["action"] == "walk_in":  # everyone must be on screen in the very first frame
        lines[0]["action"] = "point"
    s["lines"] = lines
    fits = WORLD_PLACES.get(world or "", PLACES)
    s["place"] = _pick(s.get("place"), fits, fits[0])
    s["end_sound"] = _pick(s.get("end_sound"), END_SOUNDS, "badum")
    for k in ("wall", "accent"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get(k, ""))):
            s.pop(k, None)
    s["time"] = _pick(s.get("time"), ["day", "evening", "night"], "day")
    s["id"] = re.sub(r"[^a-z0-9_]", "", str(s.get("id", "")).lower())[:50] or "joke"
    s["cover_text"] = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", str(s.get("cover_text") or s.get("title", ""))).strip()[:40]
    s["hook_text"] = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", str(s.get("hook_text", ""))).strip()[:60]
    return s


def write(recent: list[dict], voices: dict[str, str], attempts: int = 3) -> dict:
    """Pick the funniest dark joke first (brainstorm + judge), then stage it as a sketch."""
    from automation.comedy import jokes
    joke = jokes.pick(recent)
    log.info("joke (%s, score %s): %s", joke.get("engine"), joke.get("score"), joke.get("dialogue", "")[:200])
    err = ""
    for _ in range(attempts):
        text = llm.ask(prompt(recent, voices, joke) + (f"\nYour last answer was rejected: {err}. Fix that." if err else ""))
        try:
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
            s = clean(data.get("sketch", data) if isinstance(data, dict) else data, voices, joke.get("world"))
            s["joke"], s["world"] = joke, joke.get("world")
            return s
        except (ValueError, json.JSONDecodeError, StopIteration, TypeError, AttributeError) as e:
            err = str(e)[:200]
    raise ValueError(f"no usable script after {attempts} tries: {err}")
