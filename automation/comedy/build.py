#!/usr/bin/env python3
"""One episode of "बंटी का घर", end to end: AI script -> character voices -> shots + sound -> Remotion render.

    python -m automation.comedy.build            # writes export/<id>_reel.mp4 and export/<id>_cover.jpg
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation.comedy import script as writer  # noqa: E402
from automation.comedy.cast import SHOW  # noqa: E402
from automation.comedy import voice  # noqa: E402

log = logging.getLogger("viral_reels.comedy")
CARTOON = ROOT / "cartoon"
EXPORT = ROOT / "export"
HISTORY = ROOT / "data" / "comedy_history.json"
SFX = ROOT / "assets" / "sfx"
FPS = 30
GAP, PUNCH_PAUSE = 0.1, 0.3  # seconds: between lines, the beat before the button
TAIL = 1.6  # after the button: cooker whistle, the listener's reaction, the end card
HANDLE = os.getenv("CHANNEL_HANDLE", "@ulti__hasi")  # shown on the end card and in captions
WIDE_ACTIONS = {"jump", "fall", "dance", "spin", "run_away", "walk_in", "slap_table"}
MAX_SHOT = 2.5  # seconds: never hold one framing longer
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def _synth(name: str, graph: str) -> Path:
    """A sound effect synthesized once with FFmpeg (no sound library needed)."""
    out = SFX / f"{name}.wav"
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", graph, "-map", "[o]", "-ar", "24000", str(out)],
                       check=True)
    return out


def cooker() -> Path:
    """The show's signature sting: a pressure-cooker whistle (a fluttering ~2.7 kHz whistle over a steam hiss)."""
    env = "min(1,t/0.06)*if(lt(t,0.75),1,exp(-9*(t-0.75)))"
    return _synth("cooker_whistle",
                  f"aevalsrc='0.32*sin(2*PI*2700*t-40*cos(2*PI*7*t))*{env}':d=1.2[w];"
                  "anoisesrc=d=1.2:c=white:a=0.5,bandpass=f=3800:width_type=h:w=3000,"
                  "afade=t=in:d=0.05,afade=t=out:st=0.7:d=0.5[h];[w][h]amix=inputs=2:normalize=0[o]")


def timeline(s: dict, work: Path, strict: bool = False) -> tuple[list[dict], float]:
    """Voice every line (one engine for the whole reel) and place it in time; returns props lines and seconds.
    strict: refuse the flat Edge fallback (a reel built ahead of time can wait for Gemini's quota instead)."""
    cast = {c["id"]: c["voice"] for c in s["characters"]}
    wavs, engine = voice.voice_lines(s["lines"], cast, work)
    if strict and engine != "gemini":
        raise RuntimeError("Gemini voices unavailable: not storing a reel with the fallback voices")
    s["tts"] = engine
    out, t = [], 0.05
    for i, (ln, wav) in enumerate(zip(s["lines"], wavs)):
        if i == len(s["lines"]) - 1:
            t += PUNCH_PAUSE - GAP  # comic timing: a beat before the button
        d = voice.duration(wav)
        start, end = round(t * FPS), round((t + d) * FPS)
        out.append({**ln, "start": start, "end": max(end, start + 10), "mouth": voice.mouth(wav, FPS), "wav": str(wav),
                    "t": t, "d": d})
        t += d + GAP
    return out, t - GAP + TAIL


def shots(lines: list[dict], ids: list[str]) -> list[dict]:
    """Where the camera is, cut by cut: {at: frame, on: character id or "wide", shake}. A close-up of the speaker
    by default, the listener's face on "reaction" lines, both only for physical moments; a line longer than
    MAX_SHOT cuts to the listener's reaction; after the button, a shaking close-up of the listener, then wide."""
    other = lambda who: next((c for c in ids if c != who), who)  # noqa: E731
    out: list[dict] = []
    seen: set[str] = set()
    for i, ln in enumerate(lines):
        kind = "wide" if ln["action"] in WIDE_ACTIONS else ln.get("shot", "close")
        if ln["who"] not in seen and kind == "reaction":  # a character's first line shows who is talking
            kind = "close"
        seen.add(ln["who"])
        on = "wide" if kind == "wide" else other(ln["who"]) if kind == "reaction" else ln["who"]
        out.append({"at": 0 if i == 0 else ln["start"], "on": on, "shake": kind == "reaction"})
        if ln["end"] - ln["start"] > MAX_SHOT * FPS:
            cut = ln["start"] + round((ln["end"] - ln["start"]) * 0.55)
            out.append({"at": cut, "on": ln["who"] if on != ln["who"] else other(ln["who"]), "shake": False})
    last = lines[-1]
    out.append({"at": last["end"] + 2, "on": other(last["who"]), "shake": True})
    out.append({"at": last["end"] + round(0.8 * FPS), "on": "wide", "shake": False})
    # the same framing twice in a row is no cut (it would only restart the punch-in)
    return [x for i, x in enumerate(out) if i == 0 or x["shake"] or x["on"] != out[i - 1]["on"]]


ACTION_SFX = {"jump": "boing", "fall": "punch", "slap_table": "punch", "spin": "boing", "shake": "ui_pop"}


def mix(lines: list[dict], total: float, out: Path) -> Path:
    """All lines + sound effects into one track: per-line stings, the cooker whistle on the button, a short laugh."""
    inputs, filters = [], []
    for ln in lines:
        inputs += ["-i", ln["wav"]]
        filters.append(f"[{len(filters)}]adelay={int(ln['t'] * 1000)}:all=1[a{len(filters)}]")
    sfx: list[tuple[str | Path, float, float]] = [("scene_swoosh", 0.0, 0.5)]
    for ln in lines[:-1]:
        name = ln.get("sfx") if ln.get("sfx") not in (None, "none") else ACTION_SFX.get(ln["action"])
        if name:
            sfx.append((name, ln["t"] + (0.1 if name in ("boing", "punch", "ui_pop") else ln["d"] * 0.6), 0.55))
    button = lines[-1]["t"] + lines[-1]["d"]
    sfx += [(cooker(), button + 0.1, 0.7), ("crowd_laugh", button + 0.55, 0.35)]
    for name, at, vol in sfx:
        f = name if isinstance(name, Path) else SFX / f"{name}.wav"
        if f.exists():
            inputs += ["-i", str(f)]
            filters.append(f"[{len(filters)}]volume={vol},adelay={int(at * 1000)}:all=1[a{len(filters)}]")
    n = len(filters)
    graph = ";".join(filters) + ";" + "".join(f"[a{i}]" for i in range(n)) + \
        f"amix=inputs={n}:normalize=0:duration=longest,apad,atrim=0:{total:.2f},afade=t=out:st={total - 0.5:.2f}:d=0.5," \
        f"alimiter=limit=0.95[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[o]", "-ac", "2",
                    "-ar", "44100", str(out)], check=True)
    return out


def props(s: dict, lines: list[dict], total: float, audio_rel: str) -> dict:
    ids = [c["id"] for c in s["characters"]]
    chars = [{"id": c["id"], "name": c["name"], "look": c["look"], "color": c["color"], "side": side, "x": x}
             for c, side, x in zip(s["characters"], ["left", "right"], [290, 790])]
    return {"fps": FPS, "durationInFrames": round(total * FPS), "audio": audio_rel, "hook_text": s["hook_text"],
            "show": SHOW, "series_label": s["label"],
            "setting": {"place": s["place"], "time": s["time"]},
            "characters": chars,
            "lines": [{k: ln[k] for k in ("who", "text", "emotion", "action", "start", "end", "mouth", "reactions")}
                      for ln in lines],
            "shots": shots(lines, ids),
            "punch": lines[-1]["start"], "button_at": lines[-1]["end"] + 3, "follow": HANDLE}


def remotion(args: list[str]) -> None:
    cmd = ["npx", "remotion", *args, "--log=error"]
    if MAC_CHROME.exists() and not os.getenv("CI"):  # the bundled headless shell crashes on some Macs
        cmd += [f"--browser-executable={MAC_CHROME}", "--chrome-mode=chrome-for-testing"]
    r = subprocess.run(cmd, cwd=CARTOON, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("remotion failed:\n" + (r.stderr or r.stdout)[-2000:])


def build(s: dict | None = None, strict: bool = False) -> dict:
    history = load_history()
    s = s or writer.write(history)
    s["id"] = f"{s['id']}_{time.strftime('%m%d%H%M')}"
    log.info("script %s: %s (%s, %s)", s["id"], s.get("title"), s["place"], ", ".join(c["id"] for c in s["characters"]))
    work = ROOT / "tmp" / "comedy" / s["id"]
    work.mkdir(parents=True, exist_ok=True)
    (work / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    lines, total = timeline(s, work, strict)
    pub = CARTOON / "public" / "run" / s["id"]
    pub.mkdir(parents=True, exist_ok=True)
    mix(lines, total, pub / "mix.wav")
    p = props(s, lines, total, f"run/{s['id']}/mix.wav")
    (work / "props.json").write_text(json.dumps(p, ensure_ascii=False))
    EXPORT.mkdir(exist_ok=True)
    video, cover = EXPORT / f"{s['id']}_reel.mp4", EXPORT / f"{s['id']}_cover.jpg"
    remotion(["render", "src/index.ts", "Reel", str(video), f"--props={work / 'props.json'}", "--crf=18"])
    # Cover: the listener's big reaction to the button, with big tap-bait text instead of subtitles.
    (work / "cover.json").write_text(json.dumps({**p, "cover_text": s.get("cover_text") or s.get("title", "")},
                                                ensure_ascii=False))
    remotion(["still", "src/index.ts", "Reel", str(cover), f"--props={work / 'cover.json'}",
              f"--frame={min(lines[-1]['end'] + 12, p['durationInFrames'] - 1)}", "--image-format=jpeg", "--jpeg-quality=92"])
    shutil.rmtree(pub, ignore_errors=True)
    made = {"id": s["id"], "series": s["series"], "episode": s["episode"], "label": s["label"], "game": s["game"],
            "idea_family": s.get("idea_family"), "pair": [c["id"] for c in s["characters"]], "summary": s.get("summary"),
            "title": s.get("title"), "place": s["place"], "hook_text": s["hook_text"], "cover_text": s.get("cover_text"),
            "punchline": s["lines"][-1]["text"], "words": sum(len(ln["text"].split()) for ln in s["lines"]),
            "tts": s.get("tts"), "punch_at": round(lines[-1]["t"] + lines[-1]["d"], 1), "seconds": round(total, 1),
            "date": time.strftime("%Y-%m-%d")}
    remember(made)
    log.info("reel ready: %s (%.1f s)", video, total)
    return {"id": s["id"], "video": str(video), "cover": str(cover), "title": s.get("title", ""), "label": s["label"],
            "hook": s["hook_text"], "caption": s.get("caption", ""), "hashtags": s.get("hashtags", []),
            "seconds": round(total, 1), "made": made}


def remember(made: dict) -> None:
    """Record what a reel was made of (the learning loop joins it with Instagram stats by id)."""
    history = load_history()
    if not any(h["id"] == made["id"] for h in history):
        HISTORY.parent.mkdir(exist_ok=True)
        HISTORY.write_text(json.dumps((history + [made])[-200:], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    print(json.dumps(build(), ensure_ascii=False, indent=1))
