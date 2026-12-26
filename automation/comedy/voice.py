"""The narrator: one Hindi voice per reel format.

Primary: Gemini's free TTS performs the whole narration in ONE call (one request a reel, and it sounds like one
continuous telling), which is cut into beats at its pauses. A listening check catches junk. Fallback: free Edge
neural voices, one beat at a time."""
from __future__ import annotations

import asyncio
import base64
import logging
import os
import re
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
_TTS_DEAD: set[str] = set()
MAX_PAUSE = 0.35  # seconds of silence kept inside a beat
PAUSE_WORDS = 2  # a sentence break takes about as long as two spoken words

# format -> (gemini voice, direction, edge voice, edge pitch Hz, edge rate %, final tempo)
# Directions stay a few words: long ones get read aloud or garble the take.
NARRATORS = {
    "story": ("Charon", "Narrate in Hindi like a gripping storyteller", MADHUR, -4, 6, 1.12),
    "money": ("Sadaltager", "Narrate in Hindi like an energetic business YouTuber", MADHUR, 0, 8, 1.12),
    "horror": ("Enceladus", "Narrate in Hindi slowly, in a low, suspenseful voice", MADHUR, -14, -6, 1.04),
    "quiz": ("Puck", "Read in Hindi like an upbeat quiz host", SWARA, 4, 8, 1.12),
}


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
        time.sleep(5 + 10 * i)
    raise RuntimeError(f"no voice for: {text[:40]}")


def _ff(src: Path, af: str, dst: Path) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ac", "1", "-ar", str(SR), str(dst)],
                   check=True)
    return dst


def verify(clips: list[Path], texts: list[str]) -> list[bool]:
    """Gemini listens to the voiced clips (one cheap text-model call): does each say exactly its line, in Hindi,
    without instructions read aloud or long non-speech sounds? If nobody can check, trust the length check."""
    from automation import llm
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    parts = [{"text": "You check voice-over clips for a Hindi narrated reel. For each clip below: true only if it speaks "
                      "the expected Hindi text (small pronunciation or punctuation differences are fine) and nothing "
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
    if (heard := whisper_check(clips, texts)) is not None:
        return heard
    log.warning("nobody could listen to the take: not trusting it")
    return [False] * len(clips)  # a garbled take must never be posted unheard


# ---- backup listener: Whisper on this machine, when no Gemini model can listen (quota, outage) ----------------
_MARKS = re.compile(r"[\u093c\u0900-\u0903\u093a-\u094f\u0951-\u0957\u0962\u0963]")  # nukta, vowel signs, virama
PASS = 0.45  # calibrated on saved takes: garbled beats scored 0.17-0.32, clean ones 0.53-0.91
_whisper = None


def skeleton(text: str) -> str:
    """Devanagari letters without vowel signs: robust to Whisper's spelling ("हेल्ठ" for "हेल्थ")."""
    return _MARKS.sub("", "".join(re.findall(r"[\u0900-\u097f]+", text)))


def heard_right(heard: str, line: str) -> bool:
    import difflib
    words = [w for w in re.findall(r"[\u0900-\u097f]+", line)]
    if not words or sum(bool(re.fullmatch("[\u0900-\u097f]\u093c?", w)) for w in words) > len(words) / 2:
        return True  # a run of single letters ("ज, फ़, म, अ...") Whisper can't spell out: trust it
    a, b = skeleton(heard), skeleton(line)
    return bool(a) and difflib.SequenceMatcher(None, a, b).ratio() >= PASS


def whisper_check(clips: list[Path], texts: list[str]) -> list[bool] | None:
    """Transcribe each clip with Whisper (small, CPU) and compare it with its line; None if Whisper isn't here."""
    global _whisper
    try:
        from faster_whisper import WhisperModel
        _whisper = _whisper or WhisperModel(os.getenv("WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        ok = []
        for c, t in zip(clips, texts):
            segs, _ = _whisper.transcribe(str(c), language="hi", beam_size=1, vad_filter=False)
            ok.append(heard_right(" ".join(x.text for x in segs), t))
        log.info("Whisper listened: %s", ok)
        return ok
    except Exception as e:  # noqa: BLE001
        log.warning("Whisper check unavailable: %s", str(e)[:120])
        return None


def _best_cuts(gaps: list[tuple[int, int]], words: list[int], total: int) -> list[int] | None:
    """Pick len(words)-1 pauses (in time order) so each piece's share of the audio matches its line's share of
    the words, preferring longer pauses: a dramatic "..." inside a line loses to a turn change in the right
    place. Dynamic programming over the candidate pauses."""
    n, g = len(words), sorted(gaps, key=lambda x: x[1])
    if len(g) < n - 1:
        return None
    share = np.cumsum(np.array(words) + PAUSE_WORDS) / (sum(words) + PAUSE_WORDS * n)
    cost = lambda k, j: (g[j][1] / total - share[k]) ** 2 * 300 - min(g[j][0], 150) / 150  # noqa: E731
    best = {(0, j): (cost(0, j), [j]) for j in range(len(g))}
    for k in range(1, n - 1):
        best = {(k, j): min(((c + cost(k, j), path + [j]) for (kk, i), (c, path) in best.items() if kk == k - 1 and i < j),
                            default=(float("inf"), []))
                for j in range(len(g))}
    c, path = min(best.values(), key=lambda v: v[0], default=(float("inf"), []))
    return [g[j][1] for j in path] if path and c < float("inf") else None


def split(wav: Path, words: list[int]) -> list[np.ndarray] | None:
    """Cut a performance into its sentences at the len(words)-1 best pauses. None if the pieces don't match the
    sentences (a piece far too short/long for its words)."""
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
        return None
    bounds = [0, *[c * hop for c in cuts], len(x)]
    pieces = [x[a:b] for a, b in zip(bounds, bounds[1:])]
    for piece, w in zip(pieces, words):
        if not 0.15 * w <= len(piece) / SR <= 1.2 * w + 2.0:
            return None
    return pieces


def duration(wav: Path) -> float:
    return len(_samples(wav)) / SR


def _samples(wav: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768


def _finish(raw: Path, tempo: float, out: Path) -> Path:
    """Trim the ends, squeeze long pauses, set the pace, normalise loudness."""
    trim = "silenceremove=start_periods=1:start_threshold=-45dB"
    squeeze = f"silenceremove=stop_periods=-1:stop_duration={MAX_PAUSE}:stop_threshold=-42dB:stop_silence={MAX_PAUSE}"
    return _ff(raw, f"{trim},{squeeze},areverse,{trim},areverse,atempo={tempo:.3f},loudnorm=I=-16:TP=-1.5", out)


def sentences(text: str) -> list[str]:
    """A beat's sentences: the performer pauses at each end (।?!.) about as long as between beats."""
    return [x for x in re.split(r"(?<=[।?!.])\s+", text.strip()) if x] or [text]


def spoken_words(text: str) -> int:
    """Words as heard: a number is said as several words ("16,470" = सोलह हज़ार चार सौ सत्तर)."""
    return round(sum(max(1.0, 0.8 * len(re.sub(r"\D", "", w))) if re.search(r"\d", w) else 1 for w in text.split()))


def _write(x: np.ndarray, out: Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", str(out)],
                   input=(np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes(), check=True)


def _beats(whole: Path, sents: list[list[str]], out: list[Path]) -> bool:
    """Cut one performance at its sentence ends and join each beat's sentences back together."""
    pieces = split(whole, [spoken_words(x) for ss in sents for x in ss])
    if pieces is None:
        return False
    k = 0
    for ss, r in zip(sents, out):
        _write(np.concatenate(pieces[k:k + len(ss)]), r)
        k += len(ss)
    return True


def narrate(texts: list[str], fmt: str, work: Path) -> tuple[list[Path], str]:
    """One WAV per beat and the engine that voiced them ("gemini" or "edge"); one engine for the whole reel."""
    gv, direction, ev, pitch, rate, tempo = NARRATORS[fmt]
    raws = [work / f"beat{i:02d}.raw.wav" for i in range(len(texts))]
    full = work / "narration.gemini.wav"
    sents = [sentences(t) for t in texts]
    engine = ""
    for take in range(2):
        if os.getenv("COMEDY_TTS", "gemini") != "gemini" or not _gemini_tts("\n\n".join(texts), gv, direction, full):
            break
        if not _beats(full, sents, raws):
            log.warning("narration take %d doesn't cut into its %d sentences", take + 1, sum(map(len, sents)))
            continue
        heard = verify(raws, texts)
        bad = [i for i, ok in enumerate(heard) if not ok]
        if bad:
            log.warning("narration take %d: beats %s failed the listening check", take + 1, bad)
        if 0 < len(bad) <= 3:  # re-voice only the broken beats, one request each
            redo = [i for i in bad if _gemini_tts(texts[i], gv, direction, raws[i])]
            if len(redo) == len(bad) and all(verify([raws[i] for i in bad], [texts[i] for i in bad])):
                bad = []
        if not bad:
            engine = "gemini"
            break
    if not engine:
        log.warning("Gemini narration unavailable: using the Edge voice")
        engine = "edge"
        whole = work / "narration.edge.mp3"  # one request: the free service throttles many small ones
        _edge_once("\n\n".join(texts), ev, pitch, rate, 0, whole)
        if not _beats(whole, sents, raws):
            for t, r in zip(texts, raws):
                mp3 = r.with_suffix(".mp3")
                _edge_once(t, ev, pitch, rate, 0, mp3)
                _ff(mp3, "anull", r)
    return [_finish(r, tempo, work / f"beat{i:02d}.wav") for i, r in enumerate(raws)], engine
