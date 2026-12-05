#!/usr/bin/env python3
"""One Hindi cartoon comedy reel, end to end: AI script -> character voices -> timeline + sound -> Remotion render.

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
from automation.comedy import voice  # noqa: E402

log = logging.getLogger("viral_reels.comedy")
CARTOON = ROOT / "cartoon"
EXPORT = ROOT / "export"
HISTORY = ROOT / "data" / "comedy_history.json"
SFX = ROOT / "assets" / "sfx"
FPS = 30
GAP, PUNCH_PAUSE, HOLD = 0.25, 0.6, 2.3  # seconds: between lines, the beat before the punchline, laughs at the end
COLORS = ["#e63946", "#1d70b8", "#2a9d8f", "#8e44ad", "#f77f00", "#d62f7a"]
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def badum() -> Path:
    """'Ba-dum-tss' drum sting, synthesized once (no sound library needed)."""
    out = SFX / "badum.wav"
    if not out.exists():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex",
                        "aevalsrc='0.9*sin(2*PI*190*t)*exp(-22*t)':d=0.25[a];"
                        "aevalsrc='0.9*sin(2*PI*130*t)*exp(-16*t)':d=0.3,adelay=170[b];"
                        "anoisesrc=d=0.7:c=white:a=0.45,highpass=f=5500,afade=t=out:st=0:d=0.7,adelay=400[c];"
                        "[a][b][c]amix=inputs=3:normalize=0[o]", "-map", "[o]", "-ar", "24000", str(out)], check=True)
    return out


def timeline(s: dict, work: Path) -> tuple[list[dict], float]:
    """Voice every line and place it in time; returns props lines and total seconds."""
    voices = {c["id"]: c["voice"] for c in s["characters"]}
    out, t = [], 0.2
    for i, ln in enumerate(s["lines"]):
        if i == len(s["lines"]) - 1:
            t += PUNCH_PAUSE - GAP  # comic timing: a beat before the punchline
        wav = voice.synth(ln["text"], voices[ln["who"]], work / f"line{i:02d}.wav")
        d = voice.duration(wav)
        start, end = round(t * FPS), round((t + d) * FPS)
        out.append({**ln, "start": start, "end": max(end, start + 10), "mouth": voice.mouth(wav, FPS), "wav": str(wav),
                    "t": t})
        t += d + GAP
    return out, t - GAP + HOLD


def mix(lines: list[dict], total: float, out: Path) -> Path:
    """All lines + sound effects into one track."""
    inputs, filters = [], []
    for ln in lines:
        inputs += ["-i", ln["wav"]]
        filters.append(f"[{len(filters)}]adelay={int(ln['t'] * 1000)}:all=1[a{len(filters)}]")
    sfx = [(SFX / "scene_swoosh.wav", 0.0, 0.5)]
    for ln in lines:
        if ln["action"] in ("jump", "fall", "slap_table", "spin", "shake"):
            sfx.append((SFX / "ui_pop.wav", ln["t"] + 0.1, 0.6))
    sfx.append((badum(), lines[-1]["t"] + len(lines[-1]["mouth"]) / FPS + 0.15, 0.9))
    for f, at, vol in sfx:
        if f.exists():
            inputs += ["-i", str(f)]
            filters.append(f"[{len(filters)}]volume={vol},adelay={int(at * 1000)}:all=1[a{len(filters)}]")
    n = len(filters)
    graph = ";".join(filters) + ";" + "".join(f"[a{i}]" for i in range(n)) + \
        f"amix=inputs={n}:normalize=0:duration=longest,apad,atrim=0:{total:.2f},alimiter=limit=0.95[o]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[o]", "-ac", "2",
                    "-ar", "44100", str(out)], check=True)
    return out


def props(s: dict, lines: list[dict], total: float, audio_rel: str) -> dict:
    n = len(s["characters"])
    xs, sides = ([290, 790], ["left", "right"]) if n == 2 else ([215, 540, 865], ["left", "center", "right"])
    chars = [{"id": c["id"], "name": c.get("name", c["id"]), "look": c["look"], "side": sides[i], "x": xs[i],
              "color": COLORS[(i + len(s["id"])) % len(COLORS)]} for i, c in enumerate(s["characters"])]
    return {"fps": FPS, "durationInFrames": round(total * FPS), "audio": audio_rel, "hook_text": s["hook_text"],
            "setting": {"place": s["place"], "time": s["time"], "sign_text": s.get("sign_text") or None,
                        **{k: s[k] for k in ("wall", "accent") if s.get(k)}},
            "characters": chars,
            "lines": [{k: ln[k] for k in ("who", "text", "emotion", "action", "start", "end", "mouth", "reactions")}
                      for ln in lines],
            "punch": lines[-1]["start"]}


def remotion(args: list[str]) -> None:
    cmd = ["npx", "remotion", *args, "--log=error"]
    if MAC_CHROME.exists() and not os.getenv("CI"):  # the bundled headless shell crashes on some Macs
        cmd += [f"--browser-executable={MAC_CHROME}", "--chrome-mode=chrome-for-testing"]
    r = subprocess.run(cmd, cwd=CARTOON, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("remotion failed:\n" + (r.stderr or r.stdout)[-2000:])


def build(s: dict | None = None) -> dict:
    history = load_history()
    s = s or writer.write(history, voice.DESCRIPTIONS)
    s["id"] = f"{s['id']}_{time.strftime('%m%d%H%M')}"
    log.info("script %s: %s (%s, %s)", s["id"], s.get("title"), s["place"], ", ".join(c["voice"] for c in s["characters"]))
    work = ROOT / "tmp" / "comedy" / s["id"]
    work.mkdir(parents=True, exist_ok=True)
    (work / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    lines, total = timeline(s, work)
    pub = CARTOON / "public" / "run" / s["id"]
    pub.mkdir(parents=True, exist_ok=True)
    mix(lines, total, pub / "mix.wav")
    p = props(s, lines, total, f"run/{s['id']}/mix.wav")
    (work / "props.json").write_text(json.dumps(p, ensure_ascii=False))
    EXPORT.mkdir(exist_ok=True)
    video, cover = EXPORT / f"{s['id']}_reel.mp4", EXPORT / f"{s['id']}_cover.jpg"
    remotion(["render", "src/index.ts", "Reel", str(video), f"--props={work / 'props.json'}", "--crf=18"])
    remotion(["still", "src/index.ts", "Reel", str(cover), f"--props={work / 'props.json'}",
              f"--frame={min(45, p['durationInFrames'] - 1)}", "--image-format=jpeg"])
    shutil.rmtree(pub, ignore_errors=True)
    history.append({"id": s["id"], "title": s.get("title"), "place": s["place"], "theme": s.get("theme"),
                    "joke_style": s.get("joke_style"), "names": [c.get("name") for c in s["characters"]],
                    "voices": [c["voice"] for c in s["characters"]], "punchline": s["lines"][-1]["text"],
                    "date": time.strftime("%Y-%m-%d")})
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(history[-200:], ensure_ascii=False, indent=1))
    log.info("reel ready: %s (%.1f s)", video, total)
    return {"id": s["id"], "video": str(video), "cover": str(cover), "title": s.get("title", ""),
            "hook": s["hook_text"], "caption": s.get("caption", ""), "hashtags": s.get("hashtags", []),
            "seconds": round(total, 1)}


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    print(json.dumps(build(), ensure_ascii=False, indent=1))
