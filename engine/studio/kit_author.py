"""Automatic machine builder: no hand-coded objects per topic.

For a topic whose device has no 3D model yet, the free AI writes CadQuery code for it (real gear teeth via
cq_gears: spur, helical, bevel, rack, planetary), plus how each part moves. The code runs in a sandbox
(engine/studio/cad.py), each part becomes an STL, the kit is test-rendered whole and sliced open, and a vision model
checks the stills. Its problems go back to the AI until the model reads clearly; then the kit is saved to
specs/generated/kits/ and every later reel can use it (shots `<name>` and `<name>_cutaway` appear automatically).
"""

from __future__ import annotations

import json
import logging
import re
import shutil
from pathlib import Path

from engine.studio import cad, kit, shots
from engine.studio.spec import VideoSpec

log = logging.getLogger("viral_reels.kit_author")
ROOT = Path(__file__).resolve().parents[2]
PASS_SCORE = 7
_TRIED: list = []  # devices this process already tried to build
CONTINUOUS = {"spin", "oscillate", "cycle", "tick", "pulse"}
MATERIALS = ["clay", "clay_dark", "accent", "accent2", "blue", "brass", "steel", "chrome", "dark_steel", "ruby",
             "glass", "white", "ink", "flame"]
EXAMPLE = (Path(__file__).parent / "cad_examples" / "right_angle_gearbox.py").read_text()
EXAMPLE_MOTION = [{"target": "pinion", "do": "spin", "params": {"rate": 120, "axis": "z"}},
                  {"target": "wheel", "do": "spin", "params": {"rate": -60, "axis": "z"}},
                  {"target": "bevel_b", "do": "spin", "params": {"rate": 60, "axis": "y"}}]

GUIDE = """You are a CAD engineer making an ANIMATED 3D model of a device for an educational reel: a viewer must
instantly recognise it and see how its insides move. Write CadQuery code.
Return ONLY JSON:
{"name": "<snake_case device name>", "desc": "<what it is: list the main parts>", "moving": "<how they really move>",
 "cutaway": true if a casing hides the interesting parts (the reel slices it open along the XZ plane, front = -Y),
 "code": "<python>", "motion": [{"target": "<part id>", "do": "spin|oscillate|cycle|tick|pulse", "params": {...}}],
 "callouts": ["<part ids worth naming in the narration>"]}
CODE RULES:
- Only `import cadquery as cq`, `from cq_gears import ...`, `import math`. Units: mm, Z up, the viewer looks from -Y.
- Define PARTS = [{"id": snake_case, "shape": Workplane or Shape, "material": str, "pivot": (x,y,z) on the part's
  spin/hinge axis (required for anything that moves), "parent": "<earlier part id>" (moves with it), "nocut": True
  for moving internals (stay whole when the casing is sliced)}]. Parts sit in their final assembled positions.
- Gears: cq_gears SpurGear(module, teeth_number, width, bore_d), HelicalGear(..., helix_angle), BevelGear(module,
  teeth_number, cone_angle, face_width, bore_d), RackGear(module, length, width, height), RingGear(module,
  teeth_number, width, rim_width). `.build()` gives a Shape with its axis along Z through the origin; rotate/translate
  it into place. Meshing spur gears sit module*(t1+t2)/2 apart; rotate one by 180/teeth deg so teeth interleave.
- Casings: box/cylinder then .shell(-wall) or .cut(); keep walls thin and the casing light ("clay" or "glass").
- 6-30 parts. Real proportions. Parts touch where they really touch; nothing floats.
CLARITY (filmed for a phone screen): the moving internals are the star: big, bright and distinct materials
(brass, steel, chrome, accent, blue), spaced so each is visible. Leave out tiny details (screws, fillets).
MATERIALS: """ + ", ".join(MATERIALS) + """.
MOTION (loops smoothly through the whole scene): spin {rate deg/s -360..360, axis x|y|z} (spin rates of meshing
gears follow the tooth ratio, opposite signs), oscillate {amplitude deg (or mm-free units with prop "location"),
hz 0.2-2.5, axis}, cycle {prop "location"|"rotation", axis, hz, keys [[phase 0-1, offset], ...]}, tick {step, rate,
axis}, pulse {amount, hz}. Axes are the scene's x/y/z (same as the CAD axes).
"""


def _example() -> str:
    return json.dumps({"name": "right_angle_gearbox", "desc": "right-angle gearbox: spur pinion and wheel, bevel pair, "
                       "three shafts in a light open casing", "moving": "pinion drives the wheel; bevel gears turn the "
                       "drive 90 degrees", "cutaway": True, "code": EXAMPLE, "motion": EXAMPLE_MOTION,
                       "callouts": ["pinion", "wheel", "bevel_a", "bevel_b"]})


def _motion(raw: list, ids: set) -> tuple[list, list]:
    motion, errs = [], []
    for a in raw or []:
        do, prm, tgt = a.get("do"), dict(a.get("params") or {}), a.get("target", "")
        if do not in CONTINUOUS:
            errs.append(f"motion {do!r}: use spin, oscillate, cycle, tick or pulse")
        elif tgt not in ids:
            errs.append(f"motion target {tgt!r} is not a part id")
        else:
            if do == "spin":  # faster than this strobes at 30 fps and reads as a blur
                prm["rate"] = max(-360.0, min(360.0, float(prm.get("rate", 90))))
            if "hz" in prm:
                prm["hz"] = max(0.2, min(2.5, float(prm["hz"])))
            motion.append({"target": tgt, "do": do, "at": 0.0, "params": prm})
    if not motion:
        errs.append("no motion: at least one main part must move")
    return motion, errs


def build_entry(k: dict, work: Path) -> dict:
    """AI JSON -> kit entry with STL parts in work/<name>/ (ValueError with a message the AI can act on)."""
    name = re.sub(r"[^a-z0-9_]", "_", str(k.get("name", "")).lower()).strip("_")[:40]
    if not name or not k.get("code"):
        raise ValueError("missing name or code")
    rows = cad.build(str(k["code"]), work / name)
    errs = [f"{r['id']}: unknown material {r['material']!r}" for r in rows if r["material"] not in MATERIALS]
    if not 4 <= len(rows) <= 40:
        errs.append(f"{len(rows)} parts; use 6-30")
    ids = {r["id"] for r in rows}
    motion, merrs = _motion(k.get("motion"), ids)
    if errs + merrs:
        raise ValueError("; ".join((errs + merrs)[:20]))
    parts = [kit.P(r["id"], "mesh", r["material"], r["position"], (0, 0, 0), r["parent"], r["nocut"], file=r["file"])
             for r in rows]
    return {"name": name, "desc": str(k.get("desc", name))[:300], "moving": str(k.get("moving", ""))[:300],
            "cutaway": bool(k.get("cutaway")), "parts": parts, "motion": motion,
            "callouts": [c for c in k.get("callouts") or [] if c in ids], "code": k["code"]}


def register(entry: dict) -> list[str]:
    """Put a kit into the live library (KIT, MOTION, shots); returns its shot names."""
    kit.KIT[entry["name"]] = {**{k: entry[k] for k in ("desc", "moving", "parts", "motion", "cutaway", "callouts")},
                              "generated": True}
    return shots.register_kit_shots(entry["name"])


def unregister(name: str) -> None:
    kit.KIT.pop(name, None)
    for s in (name, f"{name}_cutaway"):
        shots.SHOTS.pop(s, None)


def _review(device: str, stills: list[Path], call, entry: dict) -> dict:
    from engine.studio.director import _clean, _img_parts
    text = call([{"text": (
        f"These are test renders of an automatically built 3D model of: {device}. Image 1 shows it whole; image 2 "
        "(if present) sliced open to show the insides. Judge it as a viewer of an educational reel. Score 1-10: is it "
        "instantly recognisable, are the internal parts visible, clearly separated and in the right places, nothing "
        "floating, clipping or weirdly proportioned? Return JSON {\"score\": int, \"problems\": str, \"fix\": "
        "\"concrete changes: which part ids to move/resize/add/remove, with numbers\"}. Part ids: "
        + ", ".join(f"{p['id']} ({p['material']})" for p in entry["parts"]))}] + _img_parts(stills))
    return json.loads(_clean(text))


def author(device: str, mechanism: str, work: Path, call, review_call, rounds: int = 3) -> dict | None:
    """Design -> build -> render -> vision check, repeated with the feedback. Returns the saved entry or None."""
    from engine.studio.director import _clean, _plan
    from engine.studio.pipeline import render_stills

    base = f"{GUIDE}\nWORKED EXAMPLE:\n{_example()}\n\nDEVICE: {device}\nWHAT THE REEL MUST SHOW: {mechanism}\n"
    prompt, best = base, None
    for r in range(rounds):
        text, entry = call([{"text": prompt}]), None
        try:
            entry = build_entry(json.loads(_clean(text)), work / f"round{r}")
            if entry["name"] in kit.KIT and not kit.KIT[entry["name"]].get("generated"):
                entry["name"] += "_cad"
            names = register(entry)
            board = {"title": device, "scenes": [{"id": f"s{i}", "shot": n, "narration": "This part is moving."}
                                                 for i, n in enumerate(names)]}
            stills = render_stills(_plan(VideoSpec.model_validate(shots.build(board))), work / f"stills{r}")
        except Exception as e:  # noqa: BLE001 — any failure is feedback for the next round
            if entry:
                unregister(entry["name"])
            log.warning("kit author round %d rejected: %s", r + 1, str(e)[:400])
            prompt = f"{base}\nYOUR PREVIOUS ANSWER:\n{text[:15000]}\n\nIT FAILED:\n{str(e)[:1500]}\nReturn corrected JSON."
            continue
        try:
            verdict = _review(device, stills, review_call, entry)
        except Exception as e:  # noqa: BLE001 — no reviewer: a kit that built and rendered is kept, but scored low
            log.warning("kit review unavailable (%s)", str(e)[:200])
            verdict = {"score": PASS_SCORE - 1, "problems": "not reviewed"}
        score = int(verdict.get("score") or 0)
        log.info("kit %s round %d: score %s/10 — %s", entry["name"], r + 1, score, verdict.get("problems"))
        if not best or score > best[0]:
            best = (score, entry, stills)
        if score >= PASS_SCORE:
            break
        prompt = (f"{base}\nYOUR PREVIOUS MODEL:\n{text[:15000]}\n\nA REVIEWER LOOKED AT THE RENDERS: score {score}/10.\n"
                  f"Problems: {verdict.get('problems')}\nFix: {verdict.get('fix')}\nReturn the improved JSON.")
    if not best or best[0] < PASS_SCORE - 1:
        if best:
            unregister(best[1]["name"])
        return None
    entry = save(best[1])
    register(entry)
    return entry


def save(entry: dict) -> dict:
    """Copy the STLs next to the kit JSON (committed by CI) and point the parts at them, relative to the repo."""
    dest = kit.GENERATED_KITS / entry["name"]
    dest.mkdir(parents=True, exist_ok=True)
    for p in entry["parts"]:
        src = Path(p["params"]["file"])
        shutil.copy(src, dest / src.name)
        p["params"]["file"] = str((dest / src.name).relative_to(ROOT))
    (kit.GENERATED_KITS / f"{entry['name']}.json").write_text(json.dumps(entry, indent=1))
    return entry


def ensure_kit(topic: dict, work: Path, call, review_call) -> str | None:
    """The topic's main device as a kit name: an existing kit if one shows it, else a newly built one."""
    from engine.studio.director import _clean
    have = "\n".join(f"- {n}: {k['desc'][:160]}" for n, k in kit.KIT.items())
    brief = {k: topic.get(k) for k in ("title", "hook", "bullets") if topic.get(k)}
    ask = (f"A 3D reel will explain this topic:\n{json.dumps(brief)}\n\nEXISTING 3D MODELS:\n{have}\n\n"
           "Which single device or mechanism must be shown, opened up, for the reel to make sense? If one of the "
           "existing models already IS that device (not just a similar part), name it. Return JSON {\"existing\": "
           "\"<model name or null>\", \"device\": \"<the device, specific>\", \"mechanism\": \"<its main parts, where "
           "they sit, and exactly how each moves>\"}")
    plan = json.loads(_clean(call([{"text": ask}])))
    if plan.get("existing") in kit.KIT:
        return plan["existing"]
    if _TRIED:  # one new machine per run: the free quota must still cover the script itself
        return None
    _TRIED.append(plan.get("device"))
    log.info("no kit shows %r: building one with CAD", plan.get("device"))
    entry = author(str(plan.get("device") or topic.get("title")), str(plan.get("mechanism") or ""), work, call, review_call)
    return entry["name"] if entry else None
