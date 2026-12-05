"""AI writes one short Hindi cartoon sketch: characters (look + voice), setting, dialogue, punchline.
Free models only (automation.llm). Recent reels are passed in so places, names, voices and joke themes rotate."""
from __future__ import annotations

import json
import re

from automation import llm

PLACES = ["living_room", "kitchen", "classroom", "office", "chai_stall", "park", "hospital", "kirana_shop", "wedding",
          "bus_stop", "police_station", "gym", "doctor_clinic", "train_coach", "rooftop"]
EMOTIONS = ["neutral", "happy", "angry", "shocked", "sad", "smug", "confused", "laughing", "scared", "shy"]
ACTIONS = ["none", "jump", "shake", "facepalm", "point", "fall", "dance", "wave", "laugh", "shrug", "nod", "walk_in",
           "run_away", "spin", "slap_table", "cry"]
LOOK = {
    "body": ["thin", "round", "tall", "short", "kid", "muscular"],
    "head": ["round", "oval", "square", "long"],
    "hair": ["bald", "spiky", "side_part", "long", "bun", "curly", "ponytail", "cap", "turban", "receding", "puff", "braid"],
    "mustache": ["none", "thin", "thick", "handlebar"],
    "beard": ["none", "stubble", "full", "goatee"],
    "glasses": ["none", "round", "square", "sunglasses"],
    "outfit": ["kurta", "shirt", "tshirt", "saree", "suit", "uniform", "vest", "hoodie", "lab_coat", "school"],
    "accessory": ["none", "tie", "chain", "scarf", "bindi", "earrings", "tilak", "watch", "gamcha"],
    "eyes": ["normal", "big", "sleepy", "small"],
}
SKINS = ["#f1c27d", "#e0ac69", "#c68642", "#8d5524", "#ffdbac", "#d4a373"]


def prompt(recent: list[dict], voices: dict[str, str]) -> str:
    rec = "\n".join(f"- {r.get('title')} | place {r.get('place')} | names {', '.join(r.get('names', []))} | "
                    f"voices {', '.join(r.get('voices', []))} | theme {r.get('theme')}" for r in recent[-12:]) or "- (none yet)"
    vlist = "\n".join(f"  {k}: {v}" for k, v in voices.items())
    look = "\n".join(f"  {k}: {' | '.join(v)}" for k, v in LOOK.items())
    return f"""You write viral Hindi cartoon comedy Reels for an Indian audience (Instagram + YouTube Shorts).
Write ONE fresh, genuinely funny 15-30 second sketch. Return ONLY JSON.

WHAT MAKES IT WORK
1. HOOK (first 2 seconds): the first spoken line is a strong, relatable setup that makes people need to see what
   happens ("मम्मी, आज स्कूल में टीचर ने मेरी तारीफ़ की!"). Also write hook_text: a short on-screen teaser (max 7
   words) that promises a payoff WITHOUT giving it away, e.g. "पापा का जवाब सुनकर हँसी रुकेगी नहीं".
2. BUILD: 2-6 short lines that raise the stakes; the viewer must wait for the end.
3. PUNCHLINE: the LAST line is the twist: unexpected, quick, ends the reel. A pause before it is added for you.
4. Clean family-friendly desi humour: families, school, office, neighbours, shopkeepers, doctors, relatives,
   weddings, exams, cricket, traffic, WhatsApp uncles, jugaad. No religion, caste, politics, body-shaming, vulgarity
   or real people.
5. Simple everyday Hindi in Devanagari (common English words are fine written in Devanagari: "मोबाइल", "बॉस").
   Each line max 14 words. Total 35-75 words. No emojis anywhere.
6. Every reel must feel NEW: different place, different character types, names, voices, and a different joke
   style (wordplay, misunderstanding, savage reply, kid logic, irony, exaggeration) from these recent reels:
{rec}

CHARACTERS: 2 or 3, each visually and vocally distinct (contrast body, hair, outfit colour). Give each:
  "id": short english slug, "name": Hindi name or role (e.g. "पप्पू", "शर्मा जी", "मैडम"),
  "look": pick one value for each key:
{look}
     plus "skin" (one of {SKINS}), "hair_color", "outfit_color", "pants_color" (hex colours, pick lively ones),
  "voice": one of these voice profiles (no two characters share one; match age and gender):
{vlist}

LINES: [{{"who": id, "text": Hindi line, "emotion": one of {EMOTIONS},
          "action": one of {ACTIONS},
          "reactions": {{other_character_id: emotion}}  (how the listeners react during this line)}}]
Use varied, funny actions (not the same one twice in a row); "walk_in" only on a character's first line,
"run_away" only on their last line. The punchline's reactions should be big (shocked / laughing / angry).

First write THREE different sketches (different situations and joke styles), then judge them like a tough
Indian comedy audience and choose the one with the funniest, most surprising punchline.
JSON: {{"candidates": [sketch, sketch, sketch], "best": index of the funniest (0-2), "why": short reason}}
where each sketch is:
{{"id": "english_snake_case_slug", "title": "Hindi title", "theme": "2-4 english words", "joke_style": str,
  "hook_text": str, "place": one of {PLACES}, "time": "day"|"evening"|"night",
  "sign_text": "optional 1-3 Hindi words for a sign/board in the scene, or empty",
  "wall": "hex colour of the walls (pick a fresh one)", "accent": "hex colour of curtains/sofa/awning",
  "characters": [...], "lines": [...],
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
        ln["reactions"] = {k: v for k, v in (ln.get("reactions") or {}).items() if k in ids and v in EMOTIONS}
    words = sum(len(ln["text"].split()) for ln in lines)
    if not 20 <= words <= 95:
        raise ValueError(f"{words} words: keep it 35-75")
    s["lines"] = lines
    s["place"] = _pick(s.get("place"), PLACES, "living_room")
    for k in ("wall", "accent"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(s.get(k, ""))):
            s.pop(k, None)
    s["time"] = _pick(s.get("time"), ["day", "evening", "night"], "day")
    s["id"] = re.sub(r"[^a-z0-9_]", "", str(s.get("id", "")).lower())[:50] or "joke"
    s["hook_text"] = re.sub(r"[\U0001F000-\U0001FAFF☀-➿]", "", str(s.get("hook_text", ""))).strip()[:60]
    return s


def write(recent: list[dict], voices: dict[str, str], attempts: int = 3) -> dict:
    err = ""
    for _ in range(attempts):
        text = llm.ask(prompt(recent, voices) + (f"\nYour last answer was rejected: {err}. Fix that." if err else ""))
        try:
            data = json.loads(text[text.index("{"):text.rindex("}") + 1])
            if "candidates" in data:  # best of three, picked by the writer itself
                cands = data["candidates"]
                best = data.get("best", 0) if isinstance(data.get("best"), int) and 0 <= data["best"] < len(cands) else 0
                order = [best] + [i for i in range(len(cands)) if i != best]
                for i in order:  # fall back to another candidate if the best one can't be repaired
                    try:
                        return clean(cands[i], voices)
                    except (ValueError, StopIteration, TypeError, AttributeError) as e:
                        err = str(e)[:200]
                raise ValueError(err)
            return clean(data, voices)
        except (ValueError, json.JSONDecodeError, StopIteration) as e:
            err = str(e)[:200]
    raise ValueError(f"no usable script after {attempts} tries: {err}")
