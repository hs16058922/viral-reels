"""Hindi voices for every character, acted like a real performer.

Primary: Gemini's free TTS, directed per line ("shouting in disbelief", "sarcastic and slow, then a short
laugh"), so lines have exclamations, highs and lows. Fallback: free Edge neural voices whose pitch and speed
follow each line's emotion. A reel is voiced entirely by one engine, so no character changes voice mid-sketch.
Each profile can add an FFmpeg effect (kid, old-age tremble, ghost echo, robot, phone). Also the per-frame mouth
opening for lip-sync."""
from __future__ import annotations

import asyncio
import base64
import logging
import os
import subprocess
import time
from pathlib import Path

import numpy as np
import requests

log = logging.getLogger("viral_reels.comedy.voice")
SR = 24000
MADHUR, SWARA = "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"
TTS_MODELS = [m.strip() for m in os.getenv("GEMINI_TTS_MODELS", "gemini-3.8-flash-tts,gemini-3.1-flash-tts-preview,"
    "gemini-2.5-flash-preview-tts,gemini-3.8-flash-lite-tts,gemini-2.5-pro-preview-tts").split(",") if m.strip()]
# ponytail: 3.8 TTS wants speaker-tagged parts for dialogue (400 otherwise); that format is untested, so dialogues go
# to the models that take the classic "name: line" script. Each model has its own 10 requests/day on the free tier.
DIALOGUE_MODELS = [m for m in TTS_MODELS if m != "gemini-3.8-flash-tts"]

# name -> (gemini voice, persona for the actor, edge voice, edge pitch, edge rate, ffmpeg effect, short description)
PROFILES: dict[str, tuple[str, str, str, str, str, str, str]] = {
    "desi_papa": ("Orus", "a middle-aged Indian father, stern and dramatic", MADHUR, "-12Hz", "-4%", "", "middle-aged Indian father"),
    "young_man": ("Puck", "an energetic Indian guy in his twenties", MADHUR, "+8Hz", "+8%", "", "young guy, 20s, energetic"),
    "naughty_boy": ("Fenrir", "a cheeky Indian teenage boy, mischievous", MADHUR, "+55Hz", "+12%", "", "cheeky teenage boy"),
    "chotu_kid": ("Leda", "a small Indian child, squeaky and innocent", SWARA, "+40Hz", "+10%",
                  f"asetrate={SR}*1.12,aresample={SR},atempo=0.93", "small child, squeaky"),
    "dadaji": ("Algenib", "an old Indian grandfather, slow, raspy, grumbling", MADHUR, "-25Hz", "-18%",
               "vibrato=f=5:d=0.25", "old grandfather, shaky"),
    "mummy": ("Kore", "an Indian mother, sharp-tongued and dramatic", SWARA, "-5Hz", "+6%", "", "Indian mother, quick and sharp"),
    "young_girl": ("Laomedeia", "a bubbly Indian college girl", SWARA, "+25Hz", "+10%", "", "young girl, bubbly"),
    "dadi": ("Gacrux", "an old Indian grandmother, savage and wise", SWARA, "-22Hz", "-15%", "vibrato=f=5:d=0.2", "old grandmother"),
    "strict_teacher": ("Erinome", "a strict Indian school teacher", SWARA, "-15Hz", "-2%", "", "strict school teacher (female)"),
    "fast_dukaandar": ("Sadachbia", "a fast-talking street-smart Indian shopkeeper", MADHUR, "-5Hz", "+18%", "", "fast-talking shopkeeper"),
    "pehelwan": ("Alnilam", "a huge Indian wrestler with a booming chest voice", MADHUR, "-30Hz", "-6%",
                 f"asetrate={SR}*0.88,aresample={SR},atempo=1.1", "huge wrestler, deep booming"),
    "bhoot": ("Enceladus", "a creepy ghost, breathy and slow, enjoying the fear", MADHUR, "-20Hz", "-20%",
              "aecho=0.8:0.7:140:0.4", "ghost with echo"),
    "yamraj": ("Charon", "Yamraj, the god of death: bored, deep, deadpan bureaucrat", MADHUR, "-28Hz", "-10%",
               "aecho=0.8:0.6:60:0.25", "Yamraj, god of death, deadpan"),
    "robot": ("Charon", "a flat monotone robot assistant", "en-US-AndrewMultilingualNeural", "+0Hz", "-5%",
              "aecho=0.8:0.88:6:0.6,flanger=delay=3:depth=3", "robot / AI assistant"),
    "angrez_boss": ("Iapetus", "a British boss speaking broken Hindi with a posh accent", "en-US-BrianMultilingualNeural",
                    "-8Hz", "+0%", "", "boss with a foreign accent speaking Hindi"),
    "foreign_tourist": ("Achird", "an American tourist speaking Hindi with a strong accent", "en-AU-WilliamMultilingualNeural",
                        "+0Hz", "+0%", "", "foreign tourist trying Hindi"),
    "news_anchor": ("Pulcherrima", "an over-dramatic Indian TV news anchor, breaking-news energy", "en-US-AvaMultilingualNeural",
                    "+0Hz", "+10%", "", "dramatic TV news anchor (female)"),
    "tota": ("Leda", "a talking parrot, fast and squawky", SWARA, "+60Hz", "+15%",
             f"asetrate={SR}*1.25,aresample={SR},atempo=0.85", "talking parrot / tiny creature"),
    "phone_call": ("Callirrhoe", "a lady on a crackly phone line", SWARA, "+0Hz", "+4%",
                   "highpass=f=450,lowpass=f=3200", "lady on a phone call"),
    "khabri_aunty": ("Autonoe", "a gossiping Indian neighbour aunty, sing-song and conspiratorial", SWARA, "+12Hz", "+8%",
                     "", "gossip neighbour aunty"),
    "cool_dude": ("Zubenelgenubi", "a chill college dude, casual Hinglish", "en-US-AndrewMultilingualNeural", "+6Hz", "+6%",
                  "", "cool college dude"),
}
DESCRIPTIONS = {k: v[6] for k, v in PROFILES.items()}

# How each emotion is acted (Gemini) and how Edge approximates it with pitch/speed.
ACTING = {
    "neutral": ("casually, natural conversational rhythm", 0, 0),
    "happy": ("excited and bright, rising with joy", 10, 6),
    "angry": ("shouting angrily, punching the key words", 10, 12),
    "shocked": ("gasping in shock, voice jumping high in disbelief", 25, 8),
    "sad": ("sad and whiny, voice cracking", -15, -15),
    "smug": ("smug and sarcastic, drawing out the words", -5, -10),
    "confused": ("confused and hesitant, questioning", -5, -8),
    "laughing": ("laughing while talking, can barely get the words out", 15, 5),
    "scared": ("terrified, trembling, panicked", 15, 15),
    "shy": ("shy and soft, embarrassed", -8, -8),
}

# Gemini gets tone words only: "sobbing", "gasping", "trembling" make it add seconds of non-speech sounds.
TONE = {"neutral": "in a natural conversational tone", "happy": "in an excited, cheerful tone",
        "angry": "angrily, in a raised voice", "shocked": "in a shocked, high-pitched tone",
        "sad": "in a sad tone", "smug": "sarcastically, in a smug tone", "confused": "in a confused tone",
        "laughing": "in an amused, laughing tone", "scared": "in a scared, nervous tone", "shy": "shyly, softly"}

# Comic timing: every voice a bit faster (pitch unchanged) and no dead air inside a line.
SPEED = float(os.getenv("COMEDY_VOICE_SPEED", "1.1"))
MAX_PAUSE = 0.2  # seconds of silence kept inside a line ("..." still gets a beat, not a gap)
# Dark punchlines land deadpan: said as if it's the most normal thing in the world.
PUNCH_TONE = "deadpan and casual, as if it is completely normal, landing the last words clearly"

_TTS_DEAD: set[str] = set()


def _gemini_tts(text: str, voice: str, direction: str, out: Path, speakers: dict[str, str] | None = None,
                models: list[str] | None = None) -> bool:
    """One Gemini TTS call. `speakers` {name: voice} switches to multi-speaker mode: the text is a dialogue
    ("name: line" per line) performed in one go."""
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    speech = ({"multiSpeakerVoiceConfig": {"speakerVoiceConfigs": [
        {"speaker": n, "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}} for n, v in speakers.items()]}}
        if speakers else {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}})
    if not key:
        return False
    for model in models or TTS_MODELS:
        if model in _TTS_DEAD:
            continue
        for attempt in range(3):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key}, timeout=120,
                    json={"contents": [{"parts": [{"text": f"{direction}:\n{text}"}]}],
                          "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": speech}})
            except requests.RequestException as e:
                log.warning("tts %s: %s", model, str(e)[:100])
                continue
            if r.status_code == 429 and attempt < 2:  # free TTS allows only a few requests a minute
                time.sleep(25)
                continue
            if r.status_code != 200:
                log.warning("tts %s -> %s %s", model, r.status_code, r.text[:160])
                if not (speakers and r.status_code == 400):  # some models only lack the dialogue mode
                    _TTS_DEAD.add(model)
                break
            part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
            data = base64.b64decode(part["data"])
            if data[:4] == b"RIFF":
                out.write_bytes(data)
            else:  # raw 16-bit PCM
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
                                str(out)], input=data, check=True)
            return True
    return False


async def _edge_save(text: str, voice: str, pitch: str, rate: str, volume: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume).save(str(out))


def _edge_once(text: str, voice: str, pitch: int, rate: int, volume: int, out: Path) -> None:
    tries = [voice] * 4 + [SWARA if voice == SWARA else MADHUR] * 2
    for i, v in enumerate(tries):
        try:
            asyncio.run(_edge_save(text, v, f"{pitch:+d}Hz", f"{rate:+d}%", f"{volume:+d}%", out))
            if out.exists() and out.stat().st_size > 1000:
                return
        except Exception as e:  # noqa: BLE001 — the free service drops requests now and then
            log.warning("edge %s attempt %d: %s", v, i + 1, str(e)[:100])
        time.sleep(2 + 2 * i)
    raise RuntimeError(f"no voice for: {text[:40]}")


def phrases(text: str) -> list[tuple[str, str]]:
    """Split a line at ! ? ... into (phrase, ending) so each phrase gets its own intonation."""
    import re
    out = []
    for m in re.finditer(r"([^!?…।.]+)((?:\.\.\.|…|[!?।.])+)?", text):
        words, end = m.group(1).strip(" ,"), (m.group(2) or "")
        if words:
            out.append((words + end, "..." if ("..." in end or "…" in end) else ("!" if "!" in end else
                                                                                   "?" if "?" in end else ".")))
    return out or [(text, ".")]


def _edge_tts(text: str, profile: str, emotion: str, out: Path) -> None:
    """Edge voices are flat; give every phrase its own pitch/speed/loudness (questions rise, exclamations punch,
    "..." becomes a real pause) on top of the line's emotion, then join the phrases."""
    _, _, voice, pitch, rate, _, _ = PROFILES[profile]
    _, dp, dr = ACTING.get(emotion, ACTING["neutral"])
    base_p, base_r = int(pitch[:-2]) + dp, int(rate[:-1]) + dr
    parts = phrases(text)
    files, filt = [], []
    for k, (ph, end) in enumerate(parts):
        bump = {"!": (18, 8, 20), "?": (12, 0, 5), "...": (-6, -12, -5), ".": (0, 0, 0)}[end]
        f = out.with_name(f"{out.stem}.p{k}.mp3")
        _edge_once(ph, voice, base_p + bump[0], base_r + bump[1], bump[2], f)
        files.append(f)
        filt.append(f"[{k}]aresample={SR},apad=pad_dur={0.45 if end == '...' else 0.08}[p{k}]")
    if len(files) == 1:
        files[0].replace(out)
        return
    graph = ";".join(filt) + ";" + "".join(f"[p{k}]" for k in range(len(files))) + f"concat=n={len(files)}:v=0:a=1[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *sum((["-i", str(f)] for f in files), []), "-filter_complex", graph,
                    "-map", "[o]", str(out)], check=True)


def _ff(src: Path, af: str, dst: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ac", "1", "-ar", str(SR), str(dst)],
                   check=True)
    return dst


def _finish(raw: Path, fx: str, out_wav: Path, words: int = 0) -> Path:
    """Effect, trim the ends, squeeze long pauses, then speed up: SPEED, or more if the actor dragged the line
    (target ~0.45 s per word + 1 s, at most 1.5x so it never sounds sped up)."""
    trim = "silenceremove=start_periods=1:start_threshold=-45dB"
    squeeze = f"silenceremove=stop_periods=-1:stop_duration={MAX_PAUSE}:stop_threshold=-42dB:stop_silence={MAX_PAUSE}"
    tight = _ff(raw, ",".join(x for x in (fx, trim, squeeze, f"areverse,{trim},areverse") if x),
                out_wav.with_suffix(".tight.wav"))
    tempo = SPEED
    if words:
        tempo = min(1.5, max(SPEED, duration(tight) / (0.45 * words + 1.0)))
    return _ff(tight, f"atempo={tempo:.3f},loudnorm=I=-16:TP=-1.5", out_wav)


def verify(clips: list[Path], texts: list[str]) -> list[bool]:
    """Gemini listens to the voiced clips (one cheap text-model call): does each say exactly its line, in Hindi,
    without instructions read aloud or long non-speech sounds? If nobody can check, trust the length check."""
    from automation import llm
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    parts = [{"text": "You check voice-over clips for a Hindi cartoon. For each clip below: true only if it speaks "
                      "the expected Hindi line (small pronunciation or punctuation differences are fine) and nothing "
                      "else: no English instructions, no other language, no extra sentences, no long sobbing, "
                      "breathing or laughing before or after. Return ONLY a JSON list of booleans, one per clip."}]
    for i, (c, t) in enumerate(zip(clips, texts)):
        parts += [{"text": f"Clip {i} expected line: {t}"},
                  {"inline_data": {"mime_type": "audio/wav", "data": base64.b64encode(c.read_bytes()).decode()}}]
    for model in llm.GEMINI_MODELS if key else []:
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                              headers={"x-goog-api-key": key}, timeout=180,
                              json={"contents": [{"role": "user", "parts": parts}],
                                    "generationConfig": {"response_mime_type": "application/json", "temperature": 0}})
            r.raise_for_status()
            text = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
            import json
            ok = json.loads(text[text.index("["):text.rindex("]") + 1])
            if len(ok) == len(clips):
                return [bool(x) for x in ok]
        except Exception as e:  # noqa: BLE001
            log.warning("verify with %s failed: %s", model, str(e)[:120])
    return [True] * len(clips)


def _gemini_line(ln: dict, profile: str, raw: Path, punch: bool = False) -> bool:
    gv, persona, *_ = PROFILES[profile]
    # Tone words only: long acting notes get read aloud or turned into sobbing/breathing noise.
    tone = PUNCH_TONE if punch and ln["emotion"] in ("neutral", "smug", "happy", "laughing", "confused") \
        else TONE.get(ln["emotion"], TONE["neutral"])
    direction = f"Speak as {persona}, at a brisk comic pace, {tone}"
    # A slow read or a gasp is fixed later (ends trimmed, pauses squeezed, tempo raised) and the listening check
    # rejects real junk, so length only decides between takes: keep the tighter one. Only a clip far too long
    # for its words (instructions read aloud) is refused outright.
    words = len(ln["text"].split())
    best = None
    for take in range(2):
        alt = raw.with_suffix(f".take{take}.wav")
        if not _gemini_tts(ln["text"], gv, direction, alt):
            break
        d = duration(alt)
        if best is None or d < best[0]:
            best = (d, alt)
        if d <= 0.6 * words + 2.5:
            break
        log.warning("%.1f s of audio for %d words, trying another take: %s", d, words, ln["text"][:30])
    if best is None or best[0] > 1.5 * words + 6:
        return False
    best[1].replace(raw)
    return True


def _best_cuts(gaps: list[tuple[int, int]], words: list[int], total: int) -> list[int] | None:
    """Pick len(words)-1 pauses (in time order) so each piece's share of the audio matches its line's share of
    the words, preferring longer pauses: a dramatic "..." inside a line loses to a turn change in the right
    place. Dynamic programming over the candidate pauses."""
    n, g = len(words), sorted(gaps, key=lambda x: x[1])
    if len(g) < n - 1:
        return None
    share = np.cumsum(words) / sum(words)
    cost = lambda k, j: (g[j][1] / total - share[k]) ** 2 * 40 - min(g[j][0], 60) / 60  # noqa: E731
    best = {(0, j): (cost(0, j), [j]) for j in range(len(g))}
    for k in range(1, n - 1):
        best = {(k, j): min(((c + cost(k, j), path + [j]) for (kk, i), (c, path) in best.items() if kk == k - 1 and i < j),
                            default=(float("inf"), []))
                for j in range(len(g))}
    c, path = min(best.values(), key=lambda v: v[0], default=(float("inf"), []))
    return [g[j][1] for j in path] if path and c < float("inf") else None


def split_turns(wav: Path, words: list[int], out: list[Path]) -> bool:
    """Cut a performed dialogue into its lines at the len(words)-1 longest pauses. False if the pieces don't
    match the lines (a piece far too short/long for its words)."""
    x = _samples(wav)
    hop = SR // 100  # 10 ms
    rms = np.array([np.sqrt(np.mean(x[i:i + hop] ** 2) + 1e-12) for i in range(0, len(x) - hop, hop)])
    quiet = rms < max(np.percentile(rms, 95) * 0.06, 1e-4)
    gaps, start = [], None  # (length, middle) of every pause >= 120 ms
    for i, q in enumerate(np.append(quiet, False)):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if i - start >= 12 and start > 0 and i < len(quiet):
                gaps.append((i - start, (start + i) // 2))
            start = None
    cuts = _best_cuts(gaps, words, len(quiet))
    if cuts is None:
        return False
    bounds = [0, *[c * hop for c in cuts], len(x)]
    pieces = [x[a:b] for a, b in zip(bounds, bounds[1:])]
    for piece, w in zip(pieces, words):
        if not 0.15 * w <= len(piece) / SR <= 1.2 * w + 2.0:
            return False
    for piece, f in zip(pieces, out):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", str(f)],
                       input=(np.clip(piece, -1, 1) * 32767).astype(np.int16).tobytes(), check=True)
    return True


def _gemini_dialogue(lines: list[dict], cast: dict[str, str], raws: list[Path]) -> bool:
    """Two characters: the whole sketch performed in ONE multi-speaker call, so it sounds like a real
    conversation (timing, reactions, a beat before the punchline) and costs one request instead of one per line."""
    ids = list(dict.fromkeys(ln["who"] for ln in lines))
    if len(ids) != 2 or PROFILES[cast[ids[0]]][0] == PROFILES[cast[ids[1]]][0]:
        return False
    a, b = (PROFILES[cast[i]] for i in ids)
    direction = (f"Perform this Hindi comedy sketch as a natural, fast-paced conversation between real people. "
                 f"{ids[0]} is {a[1]}. {ids[1]} is {b[1]}. A clear half-second pause whenever the speaker changes; a short beat before the last "
                 f"line, which is said {PUNCH_TONE}")
    script = "\n".join(f"{ln['who']}: {ln['text']}" for ln in lines)
    full = raws[0].with_name("dialogue.gemini.wav")
    for take in range(2):
        if not _gemini_tts(script, "", direction, full, speakers={ids[0]: a[0], ids[1]: b[0]}, models=DIALOGUE_MODELS):
            return False
        if split_turns(full, [len(ln["text"].split()) for ln in lines], raws):
            log.info("dialogue voiced in one take (%.1f s)", duration(full))
            return True
        log.warning("dialogue take %d didn't split into %d lines, retrying", take + 1, len(lines))
    return False


def voice_lines(lines: list[dict], cast: dict[str, str], work: Path) -> tuple[list[Path], str]:
    """Voice every line of a sketch; returns the WAVs and which engine voiced it ("gemini" or "edge").
    One engine per reel, so no character changes voice mid-sketch."""
    if os.getenv("COMEDY_TTS", "gemini") == "gemini":
        raws = [work / f"line{i:02d}.gemini.wav" for i in range(len(lines))]
        last = len(lines) - 1
        texts = [ln["text"] for ln in lines]
        ok = verify(raws, texts) if _gemini_dialogue(lines, cast, raws) else []
        good = bool(ok)
        if not good:  # 3 characters, or no usable dialogue take: one call per line
            good = all(_gemini_line(ln, cast[ln["who"]], r, i == last) for i, (ln, r) in enumerate(zip(lines, raws)))
            ok = verify(raws, texts) if good else []
        # Only the lines that failed the listening check are voiced again (free TTS allows few requests a day).
        if good:
            for i in [i for i, x in enumerate(ok) if not x]:
                log.warning("line %d failed the listening check, re-voicing", i)
                good = _gemini_line(lines[i], cast[lines[i]["who"]], raws[i], i == last) and verify([raws[i]], [lines[i]["text"]])[0]
                if not good:
                    break
        if good:
            return [_finish(r, PROFILES[cast[ln["who"]]][5], work / f"line{i:02d}.wav", len(ln["text"].split()))
                    for i, (r, ln) in enumerate(zip(raws, lines))], "gemini"
        log.warning("Gemini voices unusable for this reel: using the Edge voices for every line")
    out = []
    for i, ln in enumerate(lines):
        raw = work / f"line{i:02d}.edge.mp3"
        _edge_tts(ln["text"], cast[ln["who"]], ln["emotion"], raw)
        out.append(_finish(raw, PROFILES[cast[ln["who"]]][5], work / f"line{i:02d}.wav"))
    return out, "edge"


def duration(wav: Path) -> float:
    return len(_samples(wav)) / SR


def _samples(wav: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def mouth(wav: Path, fps: int = 30) -> list[float]:
    """Mouth opening 0..1 per video frame from loudness (a cartoon lip flap)."""
    x = _samples(wav)
    hop = SR // fps
    n = max(1, len(x) // hop)
    rms = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2) + 1e-9) for i in range(n)])
    ref = np.percentile(rms, 90) or 1.0
    m = np.clip(rms / ref, 0, 1)
    m = np.where(m < 0.15, 0, m)
    m = np.convolve(m, [0.25, 0.5, 0.25], mode="same")
    return [round(float(v), 2) for v in m]
