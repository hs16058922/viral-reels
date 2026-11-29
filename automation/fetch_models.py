"""Download the curated CC0 Poly Haven models (1k glTF) into assets/models and write manifest.json.

    python -m automation.fetch_models

Models are committed, so CI renders never need the network. Poly Haven assets are CC0 (no attribution
required; credited in the manifest anyway). Add an id to MODELS and re-run to extend the library.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "models"
UA = {"User-Agent": "reel-studio-asset-fetch"}
# id: what the director is told it is (keep it literal; the AI picks by this text)
MODELS = {
    "vintage_microwave": "countertop microwave oven (closed door)",
    "wooden_bowl_01": "wooden bowl",
    "pot_enamel_01": "enamel cooking pot",
    "vintage_electric_kettle": "electric kettle",
    "electric_stove": "kitchen electric stove / oven",
    "alarm_clock_01": "twin-bell alarm clock",
    "wall_clock": "round wall clock",
    "vintage_pocket_watch": "pocket watch",
    "ceiling_fan": "ceiling fan",
    "Drill_01": "cordless power drill",
    "lightbulb_01": "incandescent light bulb",
    "lightbulb_led": "LED light bulb",
    "old_tyre": "car tyre",
    "rusted_wheel_rim_01": "steel car wheel rim",
    "tire_pump": "hand tyre pump",
    "Camera_01": "compact camera",
    "propane_tank": "propane gas tank",
    "Television_01": "old CRT television",
    "covered_car": "car under a cover (silhouette of a car)",
}


MANIFEST = OUT / "manifest.json"
SKETCHFAB = "https://api.sketchfab.com/v3"
MAX_BYTES = 25_000_000
LICENSES = {"CC0 Public Domain": "CC0-1.0", "CC Attribution": "CC-BY-4.0"}  # Sketchfab label -> manifest licence


def _add(aid: str, entry: dict) -> None:
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    manifest[aid] = entry
    MANIFEST.write_text(json.dumps(manifest, indent=1))


def polyhaven(aid: str, desc: str) -> dict:
    """Download one CC0 Poly Haven model (1k glTF) and add it to the manifest."""
    files = requests.get(f"https://api.polyhaven.com/files/{aid}", headers=UA, timeout=60).json()
    g = files["gltf"]["1k"]["gltf"]
    info = requests.get(f"https://api.polyhaven.com/info/{aid}", headers=UA, timeout=60).json()
    for rel, entry in [(Path(g["url"]).name, g), *g["include"].items()]:
        dst = OUT / aid / rel
        if not dst.exists():
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(requests.get(entry["url"], headers=UA, timeout=120).content)
    e = {"file": f"{aid}/{Path(g['url']).name}", "license": "CC0-1.0", "description": desc,
         "dimensions_m": [round(x / 1000, 3) for x in info.get("dimensions", [])], "source": f"https://polyhaven.com/a/{aid}",
         "author": ", ".join(info.get("authors", {}))}
    _add(aid, e)
    return e


def sketchfab_candidates(query: str, n: int = 6) -> list[dict]:
    """CC0 or CC-BY (credited on screen) downloadable Sketchfab models for a query, with a thumbnail each.
    Share-alike, no-derivatives and non-commercial licences are skipped: they would restrict the reels."""
    res = []
    for lic in ("cc0", "by"):
        res += requests.get(f"{SKETCHFAB}/search", timeout=30, params={
            "type": "models", "q": query, "downloadable": "true", "license": lic, "count": 24}).json().get("results", [])
    res.sort(key=lambda m: -(m.get("likeCount") or 0))
    out = []
    for m in res:
        size = ((m.get("archives") or {}).get("glb") or {}).get("size") or 0
        imgs = sorted((m.get("thumbnails") or {}).get("images", []), key=lambda i: abs(i.get("width", 0) - 512))
        lic = LICENSES.get((m.get("license") or {}).get("label", ""))
        if lic and 0 < size <= MAX_BYTES and imgs:
            out.append({"uid": m["uid"], "name": m["name"], "thumb": imgs[0]["url"], "license": lic,
                        "author": (m.get("user") or {}).get("displayName") or (m.get("user") or {}).get("username", "")})
    return out[:n]


def sketchfab(c: dict, desc: str) -> tuple[str, dict]:
    tok = os.getenv("SKETCHFAB_API_TOKEN", "").strip()
    d = requests.get(f"{SKETCHFAB}/models/{c['uid']}/download", headers={"Authorization": f"Token {tok}"}, timeout=60)
    d.raise_for_status()
    aid = "sf_" + re.sub(r"[^a-z0-9]+", "_", c["name"].lower()).strip("_")[:30]
    dst = OUT / aid / "model.glb"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(requests.get(d.json()["glb"]["url"], timeout=300).content)
    e = {"file": f"{aid}/model.glb", "license": c["license"], "description": desc, "dimensions_m": [],
         "title": c["name"], "source": f"https://sketchfab.com/3d-models/{c['uid']}", "author": c["author"]}
    _add(aid, e)
    return aid, e


def ensure_real(device: str, call, vision_call) -> str | None:
    """A photoreal model of `device` in the library (asset id), fetched automatically; None if none fits.
    Poly Haven (CC0) first, the AI picking from the full catalogue; then a vision-checked Sketchfab search
    (CC0 / CC-BY, the latter credited in small text on screen)."""
    from engine.studio.director import _clean
    manifest = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    cat = requests.get("https://api.polyhaven.com/assets", params={"t": "models"}, headers=UA, timeout=60).json()
    lines = "\n".join(f"{k}: {v['name']} ({', '.join(v.get('tags', [])[:6])})" for k, v in cat.items())
    pick = json.loads(_clean(call([{"text": (
        f"Pick the 3D model that IS this device (or the everyday object it sits inside): {device}.\n"
        f"Already downloaded: {json.dumps({k: v['description'] for k, v in manifest.items()})}\nCATALOGUE:\n{lines}\n"
        "Return JSON {\"id\": \"<downloaded or catalogue id, or null if none is that device>\", "
        "\"description\": \"<what it is, literal, e.g. cordless power drill>\", "
        "\"search\": \"<2-3 word query to find it elsewhere>\"}")}])))
    if pick.get("id") in manifest:
        return pick["id"]
    if pick.get("id") in cat:
        polyhaven(pick["id"], pick.get("description") or device)
        return pick["id"]
    if not os.getenv("SKETCHFAB_API_TOKEN"):
        return None
    cands = sketchfab_candidates(pick.get("search") or device)
    if not cands:
        return None
    import base64
    parts = [{"text": f"Which image shows a realistic, complete {device}? Reply JSON {{\"index\": <1-{len(cands)} "
              "or null if none is clearly that device>}"}]
    for c in cands:
        parts.append({"inline_data": {"mime_type": "image/jpeg",
                                      "data": base64.b64encode(requests.get(c["thumb"], timeout=60).content).decode()}})
    i = json.loads(_clean(vision_call(parts))).get("index")
    if not isinstance(i, int) or not 1 <= i <= len(cands):
        return None
    aid, _ = sketchfab(cands[i - 1], pick.get("description") or device)
    return aid


def main() -> None:
    for aid, desc in MODELS.items():
        print("ok", aid, polyhaven(aid, desc)["dimensions_m"])


if __name__ == "__main__":
    main()
