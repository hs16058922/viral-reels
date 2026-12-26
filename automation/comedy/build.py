#!/usr/bin/env python3
"""One reel end to end: pick a format and write it (formats.py) -> narration -> photos + sound -> Remotion render.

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

import requests

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from automation.comedy import formats, voice  # noqa: E402

log = logging.getLogger("viral_reels.comedy")
CARTOON = ROOT / "cartoon"
EXPORT = ROOT / "export"
HISTORY = ROOT / "data" / "comedy_history.json"
SFX = ROOT / "assets" / "sfx"
FPS = 30
THINK = 3.0  # seconds on the quiz timer
TAIL = 1.2
HANDLE = os.getenv("CHANNEL_HANDLE", "@hairat_hindi")  # shown on every reel and in captions
MAC_CHROME = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")


def load_history() -> list[dict]:
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def spoken(s: dict) -> list[dict]:
    """The reel as narrated beats. A quiz becomes intro, then question / answer pairs."""
    if s["format"] != "quiz":
        return [dict(b) for b in s["beats"]]
    out = [{"text": s["intro"], "kind": "say"}]
    for lvl, q in enumerate(s["questions"], 1):
        quiz = {**q, "level": lvl}
        out += [{"text": q["q"], "kind": "question", "quiz": quiz},
                {"text": f"जवाब है: {q['options'][q['answer']]}. {q['why']}".strip(), "kind": "answer", "quiz": quiz}]
    return out


def timeline(beats: list[dict], wavs: list[Path], fmt: str) -> float:
    """Place every beat in time (seconds) in place; returns the reel's length."""
    gap = 0.35 if fmt == "horror" else 0.15
    t = 0.1
    for b, w in zip(beats, wavs):
        b["wav"], b["t"], b["d"] = str(w), t, voice.duration(w)
        t += b["d"] + (THINK if b.get("kind") == "question" else gap)
    return t - gap + TAIL


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def tick() -> Path:
    out = SFX / "tick.wav"
    if not out.exists():
        _ffmpeg("-f", "lavfi", "-i", "sine=f=1400:d=0.05", "-af", "afade=t=out:d=0.04,volume=0.6", "-ar", "24000", str(out))
    return out


def mix(beats: list[dict], total: float, fmt: str, out: Path) -> Path:
    """Narration + a bed and stings: drone under stories and horror, a hit on the scare and on big numbers,
    a clock tick on the quiz timer and a pop on each answer."""
    sounds: list[tuple[Path, float, float]] = [(Path(b["wav"]), b["t"], 1.0) for b in beats]
    sounds.append((SFX / "scene_swoosh.wav", 0.0, 0.4))
    bed = {"horror": 0.55, "story": 0.18}.get(fmt)
    if bed:
        sounds.append((SFX / "ambient_drone.wav", 0.0, bed))
    for b in beats:
        if b.get("scare"):
            sounds.append((SFX / "whoosh_impact.wav", b["t"], 0.9))
        if b.get("stat"):
            sounds.append((SFX / "whoosh_impact.wav", b["t"], 0.35))
        if b.get("kind") == "question":
            sounds += [(tick(), b["t"] + b["d"] + k, 0.8) for k in range(int(THINK))]
        if b.get("kind") == "answer":
            sounds.append((SFX / "ui_pop.wav", b["t"], 0.7))
    sounds = [x for x in sounds if x[0].exists()]
    inputs = sum((["-i", str(f)] for f, _, _ in sounds), [])
    filters = [f"[{i}]volume={v},adelay={int(at * 1000)}:all=1[a{i}]" for i, (_, at, v) in enumerate(sounds)]
    graph = ";".join(filters) + ";" + "".join(f"[a{i}]" for i in range(len(sounds))) + \
        f"amix=inputs={len(sounds)}:normalize=0:duration=longest,apad,atrim=0:{total:.2f}," \
        f"afade=t=out:st={total - 0.6:.2f}:d=0.6,alimiter=limit=0.95[o]"
    _ffmpeg(*inputs, "-filter_complex", graph, "-map", "[o]", "-ac", "2", "-ar", "44100", str(out))
    return out


def download(url: str, tries: int = 4) -> bytes:
    """Wikimedia rate-limits bursts (429): wait as told (or longer each time) and try again."""
    if url in formats.FETCHED:  # an AI picture drawn while illustrating
        return formats.FETCHED.pop(url)
    for i in range(tries):
        r = requests.get(url, headers=formats.UA, timeout=60)
        if r.status_code not in (429, 503) or i == tries - 1:
            r.raise_for_status()
            return r.content
        wait = int(r.headers.get("Retry-After", "0") or 0) if str(r.headers.get("Retry-After", "")).isdigit() else 0
        time.sleep(max(wait, 10 * (i + 1)))
    raise RuntimeError("unreachable")


COVER = "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"


def photos(beats: list[dict], total: float, pub: Path, rel: str) -> None:
    """Download each beat's picture and prepare it for 9:16. A video clip is looped or cut to its beat's length
    (+ the crossfade), cropped and silenced; a tall photo fills the frame; a wide one sits sharp in the middle
    over a blurred, darkened copy of itself. A photo used by several beats is fetched once."""
    done: dict[str, dict] = {}
    failed = []
    for i, b in enumerate(beats):
        p = b.pop("photo", None)
        if not p:
            continue
        try:
            _picture(b, p, i, beats, total, pub, rel, done)
        except requests.RequestException as e:  # one throttled download must not throw away the narration
            log.warning("beat %d: picture failed (%s); reusing a neighbour's", i, str(e)[:100])
            failed.append(i)
    ok = [j for j, b in enumerate(beats) if b.get("img") or b.get("video")]
    for i in failed:
        if not ok:
            raise ValueError("no picture could be downloaded")
        j = min(ok, key=lambda j: (bool(beats[j].get("video")), abs(j - i)))  # a photo fits any length; a clip doesn't
        beats[i].update({k: beats[j][k] for k in ("video", "img", "bg", "fill") if k in beats[j]})


def _picture(b: dict, p: dict, i: int, beats: list[dict], total: float, pub: Path, rel: str, done: dict) -> None:
    k = len(done)
    if p.get("video"):
        seconds = (beats[i + 1]["t"] if i + 1 < len(beats) else total) - b["t"] + 0.4
        raw = pub / f"src{k}.mp4"
        raw.write_bytes(download(p["url"]))
        _ffmpeg("-stream_loop", "-1", "-i", str(raw), "-t", f"{seconds:.2f}", "-vf", f"{COVER},fps={FPS}", "-an",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p", str(pub / f"vid{k}.mp4"))
        raw.unlink()
        done[f"{p['file']}#{i}"] = {"video": f"{rel}/vid{k}.mp4", "img": "", "bg": "", "fill": True}
        b.update(done[f"{p['file']}#{i}"])
        return
    if p["file"] not in done:
        raw = pub / f"src{k}"
        raw.write_bytes(download(p["url"]))
        fill = p["h"] / p["w"] >= 1.2
        _ffmpeg("-i", str(raw), "-vf", COVER if fill else "scale=1080:-2", "-q:v", "3", str(pub / f"img{k}.jpg"))
        if not fill:
            _ffmpeg("-i", str(raw), "-vf", f"{COVER},gblur=sigma=40,eq=brightness=-0.18", "-q:v", "4", str(pub / f"bg{k}.jpg"))
        raw.unlink()
        done[p["file"]] = {"img": f"{rel}/img{k}.jpg", "bg": "" if fill else f"{rel}/bg{k}.jpg", "fill": fill}
    b.update(done[p["file"]])


def props(s: dict, beats: list[dict], total: float, audio_rel: str) -> dict:
    out, seen = [], {}
    for i, b in enumerate(beats):
        start = round(b["t"] * FPS)
        end = round(beats[i + 1]["t"] * FPS) if i + 1 < len(beats) else round(total * FPS)
        x = {"start": start, "end": end, "talk_end": round((b["t"] + b["d"]) * FPS), "text": b["text"],
             "kind": b.get("kind", "say"), "video": b.get("video", ""), "img": b.get("img", ""), "bg": b.get("bg", ""), "fill": b.get("fill", False),
             "stat": b.get("stat", ""), "scare": b.get("scare", False)}
        pic = x["video"] or x["img"]
        x["shot"] = seen[pic] = seen.get(pic, -1) + 1 if pic else 0  # a repeated picture is framed as a new shot
        if b.get("quiz"):
            x["quiz"] = {k: b["quiz"][k] for k in ("q", "options", "answer", "level")}
        out.append(x)
    return {"fps": FPS, "durationInFrames": round(total * FPS), "audio": audio_rel, "format": s["format"],
            "label": s["label"], "hook_text": s["hook_text"], "beats": out, "handle": HANDLE}


def remotion(args: list[str]) -> None:
    cmd = ["npx", "remotion", *args, "--log=error"]
    if MAC_CHROME.exists() and not os.getenv("CI"):  # the bundled headless shell crashes on some Macs
        cmd += [f"--browser-executable={MAC_CHROME}", "--chrome-mode=chrome-for-testing"]
    r = subprocess.run(cmd, cwd=CARTOON, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("remotion failed:\n" + (r.stderr or r.stdout)[-2000:])


def build(s: dict | None = None, strict: bool = False) -> dict:
    """strict: refuse the flat Edge fallback voice (a reel built ahead of time can wait for Gemini's quota)."""
    s = s or formats.write(load_history())
    s["id"] = f"{s['id']}_{time.strftime('%m%d%H%M')}"
    log.info("script %s: %s", s["id"], s.get("title"))
    work = ROOT / "tmp" / "reels" / s["id"]
    work.mkdir(parents=True, exist_ok=True)
    (work / "script.json").write_text(json.dumps(s, ensure_ascii=False, indent=1))
    beats = spoken(s)
    wavs, engine = voice.narrate([b["text"] for b in beats], s["format"], work)
    if strict and engine != "gemini":
        raise RuntimeError("Gemini narration unavailable: no reel with the flat fallback voice")
    total = timeline(beats, wavs, s["format"])
    pub = CARTOON / "public" / "run" / s["id"]
    pub.mkdir(parents=True, exist_ok=True)
    photos(beats, total, pub, f"run/{s['id']}")
    mix(beats, total, s["format"], pub / "mix.wav")
    p = props(s, beats, total, f"run/{s['id']}/mix.wav")
    (work / "props.json").write_text(json.dumps(p, ensure_ascii=False))
    EXPORT.mkdir(exist_ok=True)
    video, cover = EXPORT / f"{s['id']}_reel.mp4", EXPORT / f"{s['id']}_cover.jpg"
    remotion(["render", "src/index.ts", "Reel", str(video), f"--props={work / 'props.json'}", "--crf=18"])
    (work / "cover.json").write_text(json.dumps({**p, "cover_text": s.get("cover_text") or s["title"]}, ensure_ascii=False))
    remotion(["still", "src/index.ts", "Reel", str(cover), f"--props={work / 'cover.json'}", "--frame=20",
              "--image-format=jpeg", "--jpeg-quality=92"])
    shutil.rmtree(pub, ignore_errors=True)
    made = {"id": s["id"], "series": s["series"], "episode": s["episode"], "label": s["label"], "title": s["title"],
            "topic": s.get("topic"), "source": s.get("source"), "hook_text": s["hook_text"], "cover_text": s.get("cover_text"),
            "words": sum(len(b["text"].split()) for b in beats), "tts": engine,
            "punch_at": round(beats[-1]["t"], 1), "seconds": round(total, 1), "date": time.strftime("%Y-%m-%d")}
    remember(made)
    log.info("reel ready: %s (%.1f s)", video, total)
    return {"id": s["id"], "video": str(video), "cover": str(cover), "title": s["title"], "label": s["label"],
            "hook": s["hook_text"], "caption": s.get("caption", ""), "hashtags": s.get("hashtags", []),
            "credits": s.get("credits", []), "source": s.get("source", ""), "seconds": round(total, 1), "made": made}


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
