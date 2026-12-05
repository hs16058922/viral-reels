"""Hindi voices for every character: free Edge neural voices + pitch/speed + FFmpeg effects, so each character
sounds different (kid, dadaji, ghost, robot, foreign boss...). Also the per-frame mouth opening for lip-sync."""
from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path

import numpy as np

log = logging.getLogger("viral_reels.comedy.voice")
SR = 24000
MADHUR, SWARA = "hi-IN-MadhurNeural", "hi-IN-SwaraNeural"

# name -> (edge voice, pitch, rate, ffmpeg filter or "", what it sounds like: shown to the script writer)
PROFILES: dict[str, tuple[str, str, str, str, str]] = {
    "desi_papa": (MADHUR, "-12Hz", "-4%", "", "middle-aged Indian father, firm"),
    "young_man": (MADHUR, "+8Hz", "+8%", "", "young guy, 20s, energetic"),
    "naughty_boy": (MADHUR, "+55Hz", "+12%", "", "cheeky teenage boy"),
    "chotu_kid": (SWARA, "+40Hz", "+10%", f"asetrate={SR}*1.12,aresample={SR},atempo=0.93", "small child, squeaky"),
    "dadaji": (MADHUR, "-25Hz", "-18%", "vibrato=f=5:d=0.35", "old grandfather, shaky slow voice"),
    "mummy": (SWARA, "-5Hz", "+6%", "", "Indian mother, quick and sharp"),
    "young_girl": (SWARA, "+25Hz", "+10%", "", "young girl, bubbly"),
    "dadi": (SWARA, "-22Hz", "-15%", "vibrato=f=5:d=0.3", "old grandmother, shaky"),
    "strict_teacher": (SWARA, "-15Hz", "-2%", "", "strict school teacher (female)"),
    "fast_dukaandar": (MADHUR, "-5Hz", "+18%", "", "fast-talking shopkeeper"),
    "pehelwan": (MADHUR, "-30Hz", "-6%", f"asetrate={SR}*0.86,aresample={SR},atempo=1.12", "huge wrestler, deep booming"),
    "bhoot": (MADHUR, "-20Hz", "-20%", "aecho=0.8:0.7:140:0.4", "ghost with echo"),
    "robot": ("en-US-AndrewMultilingualNeural", "+0Hz", "-5%", "aecho=0.8:0.88:6:0.6,flanger=delay=3:depth=3", "robot / AI assistant"),
    "angrez_boss": ("en-US-BrianMultilingualNeural", "-8Hz", "+0%", "", "boss with a foreign accent speaking Hindi"),
    "foreign_tourist": ("en-AU-WilliamMultilingualNeural", "+0Hz", "+0%", "", "foreign tourist trying Hindi"),
    "videsi_madam": ("en-US-EmmaMultilingualNeural", "+0Hz", "+0%", "", "foreign lady speaking Hindi, cheerful"),
    "news_anchor": ("en-US-AvaMultilingualNeural", "+0Hz", "+10%", "", "dramatic TV news anchor (female)"),
    "tota": (SWARA, "+60Hz", "+15%", f"asetrate={SR}*1.25,aresample={SR},atempo=0.85", "talking parrot / tiny cartoon creature"),
    "phone_call": (SWARA, "+0Hz", "+4%", "highpass=f=450,lowpass=f=3200", "lady on a crackly phone call"),
    "cool_dude": ("en-US-AndrewMultilingualNeural", "+6Hz", "+6%", "", "cool college dude, Hinglish accent"),
}
DESCRIPTIONS = {k: v[4] for k, v in PROFILES.items()}


async def _edge(text: str, voice: str, pitch: str, rate: str, out: Path) -> None:
    import edge_tts
    await edge_tts.Communicate(text, voice, rate=rate, pitch=pitch).save(str(out))


def synth(text: str, profile: str, out_wav: Path) -> Path:
    """Speak `text` with a profile -> mono 24 kHz WAV. Edge voices drop requests now and then: retry, then fall
    back to the plain Hindi voice of the same gender."""
    voice, pitch, rate, fx, _ = PROFILES[profile]
    raw = out_wav.with_suffix(".mp3")
    tries = [(voice, pitch, rate)] * 4 + [(SWARA if voice == SWARA else MADHUR, pitch, rate)] * 2
    for i, (v, p, r) in enumerate(tries):
        try:
            asyncio.run(_edge(text, v, p, r, raw))
            if raw.exists() and raw.stat().st_size > 1000:
                break
        except Exception as e:  # noqa: BLE001 — flaky free service
            log.warning("voice %s attempt %d failed: %s", v, i + 1, str(e)[:120])
        import time
        time.sleep(2 + 2 * i)
    else:
        raise RuntimeError(f"no voice for: {text[:40]}")
    af = ",".join(x for x in (fx, "silenceremove=start_periods=1:start_threshold=-45dB",
                              "areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse",
                              "loudnorm=I=-16:TP=-1.5") if x)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-af", af, "-ac", "1", "-ar", str(SR), str(out_wav)],
                   check=True)
    return out_wav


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
