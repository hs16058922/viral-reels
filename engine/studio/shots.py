"""Shot library: finished, visually checked scenes the AI director sequences by name.

Free LLMs write good scripts but bad 3D layouts. So the layout (objects, motion, camera) lives here, authored and
rendered once by hand; the AI only writes a storyboard: narration per scene + which shot plays under it + optional
callouts (highlight a listed part when a phrase is spoken) and one short label. `build()` turns that storyboard
into an ordinary SceneSpec, so the renderer, timing and captions are unchanged.

Every kit gets automatic shots (`<kit>` and, for kits with a casing, `<kit>_cutaway`) from MOTION below; topic
shots (microwave, ...) compose several kits. Check new shots visually: `python -m engine.studio.shots <dir> [names]`.
"""

from __future__ import annotations

import copy
import math
import re
from typing import Any

from engine.studio import kit

SHOTS: dict[str, dict[str, Any]] = {}
BACKGROUNDS = ["light", "dark", "blue"]


def shot(name, desc, objects, actions=(), camera=(), parts=(), background=None, note=None):
    """Register a shot. `parts` = object ids the AI may call out (highlight) by name."""
    SHOTS[name] = {"desc": desc, "objects": list(objects), "actions": list(actions), "shots": list(camera),
                   "parts": list(parts), "background": background, "note": note}


def A(target, do, at=0.0, **params) -> dict:
    a = {"target": target, "do": do, "at": at}
    for k in ("duration", "stagger", "ease", "offset"):
        if k in params:
            a[k] = params.pop(k)
    a["params"] = params
    return a


def cam(type_, target, frame, az=-30, el=20, **kw) -> dict:
    return {"type": type_, "target": target, "frame": frame, "azimuth": az, "elevation": el, **kw}


# ── Per-kit motion: how each kit really moves (targets are part ids; "" = the whole kit) ──
WARM = "#FF7A1A"
MOTION: dict[str, list[dict]] = {
    "magnetron": [A("cathode", "highlight", 0.2, color=WARM, strength=3, hold=True)],
    "microwave_cavity": [A("turntable", "spin", rate=35, axis="z")],
    "water_molecule": [A("", "oscillate", amplitude=55, hz=0.9, axis="y")],
    "bowl_of_soup": [A("soup", "highlight", 0.3, color=WARM, strength=1.2, hold=True)],
    "disc_brake": [A(["pad_outer"], "cycle", prop="location", axis="y", hz=0.8,
                                           keys=[[0, 0], [0.4, 0.06], [0.7, 0.06], [1, 0]]),
                   A(["pad_inner", "piston"], "cycle", prop="location", axis="y", hz=0.8,
                     keys=[[0, 0], [0.4, -0.06], [0.7, -0.06], [1, 0]])],
    "car_wheel": [A("", "spin", rate=90, axis="y")],
    "abs_modulator": [A("plunger", "cycle", prop="location", axis="z", hz=3, keys=[[0, 0], [0.5, 0.12], [1, 0]]),
                      A([f"valve_{i}" for i in range(4)], "highlight", 0.4, stagger=0.3, color=WARM, strength=1.5)],
    "wheel_speed_sensor": [A("tone_ring", "spin", rate=60, axis="z"),
                           A("sensor_tip", "highlight", 0.3, color="#3DA5FF", strength=2, hold=True)],
    "electric_motor": [A("rotor", "spin", rate=120, axis="z"),
                       A([f"winding_{i}" for i in range(6)], "highlight", 0.2, stagger=0.25, color=WARM, strength=1.5)],
    "electromagnet": [A("coil", "highlight", 0.4, color=WARM, strength=1.5, hold=True), A("", "spin", rate=12, axis="z")],
    "bar_magnet": [A("", "spin", rate=5, axis="z")],
    "quartz_resonator": [A("prong_l", "oscillate", amplitude=-0.04, hz=3, axis="x", prop="location"),
                         A("prong_r", "oscillate", amplitude=0.04, hz=3, axis="x", prop="location")],
    "clock_movement": [A("gear_drive", "spin", rate=-120, axis="z")],
    "maglev": [A("car", "oscillate", amplitude=0.03, hz=0.7, axis="z", prop="location")],
    "piston_engine": [A("crank", "spin", rate=180, axis="y"),
                      A(["piston", "ring_0", "ring_1"], "cycle", prop="location", axis="z", hz=0.5,
                        keys=[[0, 0.45], [0.25, 0], [0.5, -0.45], [0.75, 0], [1, 0.45]]),
                      A("conrod", "cycle", prop="location", axis="z", hz=0.5,
                        keys=[[0, 0.22], [0.25, 0], [0.5, -0.22], [0.75, 0], [1, 0.22]]),
                      A("spark_tip", "highlight", 0.2, color="#FFD24A", strength=4, duration=0.3)],
    "centrifugal_pump": [A("impeller", "spin", rate=150, axis="y")],
    "ball_bearing": [A("inner_race", "spin", rate=100, axis="z"), A("balls_cage", "spin", rate=40, axis="z")],
    "battery_cell": [A("cap", "highlight", 0.3, color="#3DA5FF", strength=1.5, hold=True)],
    "em_wave": [],
    "heating_coil": [A("coil", "highlight", 0.3, color=WARM, strength=2, hold=True), A("", "spin", rate=12, axis="z")],
    "spring_damper": [A("rod", "cycle", prop="location", axis="z", hz=0.8, keys=[[0, 0], [0.5, -0.3], [1, 0]]),
                      A("spring", "cycle", prop="scale", axis="z", hz=0.8, keys=[[0, 1], [0.5, 0.86], [1, 1]])],
    "gear_pair": [A("gear_big", "spin", rate=45, axis="z")],
    "housing_cutaway": [],
    "jet_engine": [A("low_spool", "spin", rate=240, axis="x"), A("high_spool", "spin", rate=520, axis="x"),
                   A("combustor", "highlight", 0.3, color=WARM, strength=3, hold=True)],
    "pin_tumbler_lock": [A("key", "cycle", prop="location", axis="x", hz=0.35, keys=[[0, -1.3], [0.45, 0], [0.7, 0], [1, -1.3]])] +
                        [A([f"key_pin_{i}", f"driver_pin_{i}"], "cycle", prop="location", axis="z", hz=0.35,
                           keys=[[0, -0.16], [0.45, 0], [0.7, 0], [1, -0.16]]) for i in range(5)],
    "ballpoint_pen": [A("plunger", "cycle", prop="location", axis="z", hz=0.6, keys=[[0, 0], [0.15, -0.18], [0.3, 0], [1, 0]]),
                      A("", "spin", rate=8, axis="z")],
    "pen_tip": [A("ball", "spin", rate=-120, axis="y")],
    "hard_drive": [A("platter", "spin", rate=900, axis="z"), A("arm", "oscillate", amplitude=11, hz=1.3, axis="z")],
    "watch_escapement": [A("balance", "oscillate", amplitude=160, hz=1.25, axis="z"),
                         A("pallet_fork", "oscillate", amplitude=9, hz=1.25, axis="z"),
                         A("escape_wheel", "tick", step=-12, rate=2.5, axis="z")],
    "wind_turbine": [A("rotor", "spin", rate=45, axis="x"), A("fast_shaft", "spin", rate=600, axis="x")],
}
# kits whose casing hides the interesting parts: also get a `<kit>_cutaway` shot
# Every shot must keep its subject moving for the WHOLE scene (QC rejects frozen segments, and camera moves ease to a
# stop at scene end): one of these actions with no fixed duration, or flow particles.
CONTINUOUS = {"spin", "oscillate", "cycle", "tick", "pulse"}
CUTAWAY = {"magnetron", "electric_motor", "abs_modulator", "piston_engine", "centrifugal_pump", "battery_cell",
           "spring_damper", "electromagnet", "quartz_resonator", "jet_engine", "pin_tumbler_lock", "ballpoint_pen",
           "wind_turbine"}


def motion(kit_name: str, iid: str) -> list[dict]:
    """A kit's MOTION, retargeted at instance `iid` (part `x` -> `iid_x`, "" -> `iid`)."""
    out = []
    for a in copy.deepcopy(MOTION.get(kit_name, [])):
        t = a["target"]
        a["target"] = [f"{iid}_{x}" if x else iid for x in t] if isinstance(t, list) else (f"{iid}_{t}" if t else iid)
        out.append(a)
    return out


def _part_ids(kit_name: str, iid: str, closed: bool = False) -> list[str]:
    """Parts the AI may call out. `closed` (an uncut kit with a casing): only the outside, since a close-up on a
    hidden internal part puts the camera inside solid metal."""
    return [f"{iid}_{p['id']}" for p in kit.KIT[kit_name]["parts"] if p["kind"] not in ("empty", "label")
            and not (closed and p.get("nocut"))]


def register_kit_shots(name: str) -> list[str]:
    """Automatic shots for a kit: `<kit>` (whole, moving) and, if it has a casing, `<kit>_cutaway`."""
    k = kit.KIT[name]
    if "motion" in k:  # AI-built kits carry their own motion
        MOTION[name] = k["motion"]
        if k.get("cutaway"):
            CUTAWAY.add(name)
    first = k["desc"].split(":")[0]
    pick = (lambda ids: [i for i in ids if i.split(name + "_", 1)[-1] in k["callouts"]] or ids) if k.get("callouts") else (lambda ids: ids)
    shot(name, f"{first}: the whole thing, orbiting, moving as it does in reality",
         [{"id": name, "kit": name}], motion(name, name), [cam("orbit", name, [name], -32, 20, orbit=24)],
         parts=pick(_part_ids(name, name, closed=name in CUTAWAY)))
    if name not in CUTAWAY:
        return [name]
    shot(f"{name}_cutaway", f"{first}: sliced open (front half removed) to show the internal parts working",
         [{"id": name, "kit": name, "cut": [0, -1, 0]}], motion(name, name), [cam("orbit", name, [name], -22, 18, orbit=24)],
         parts=pick(_part_ids(name, name)))
    return [name, f"{name}_cutaway"]


for _k in list(kit.KIT):
    if _k not in ("housing_cutaway", "em_wave"):  # building blocks only: nothing to look at on their own
        register_kit_shots(_k)


del SHOTS["pin_tumbler_lock"]  # a closed lock is just a brass block: only the cutaway is worth showing

# ── Hand-framed shots of the machines with real insides (override / add to the automatic ones) ──
shot("jet_engine", "turbofan jet engine from the front: the giant fan spinning, air rushing in, hot jet out the back",
     [{"id": "jet_engine", "kit": "jet_engine"}], motion("jet_engine", "jet_engine"),
     [cam("orbit", "jet_engine", ["jet_engine"], -62, 12, orbit=30)],
     parts=_part_ids("jet_engine", "jet_engine", closed=True) + ["jet_engine_fan"])
shot("jet_engine_core", "deep inside a sliced-open jet engine: compressor stages squeezing air into the glowing "
     "combustor, then the turbines it spins", [{"id": "jet", "kit": "jet_engine", "cut": [0, -1, 0]}],
     motion("jet_engine", "jet"), [cam("push_in", "jet_combustor", ["jet_hp_compressor_0", "jet_lp_turbine_1"], -14, 10)],
     parts=["jet_combustor", "jet_hp_compressor_0", "jet_hp_turbine", "jet_lp_turbine_0", "jet_fuel_nozzle_0", "jet_hot_jet"])
shot("hard_drive", "hard disk drive with the lid off, seen from above: the mirror platter spinning at 7,200 RPM while "
     "the read arm flicks across it", [{"id": "hdd", "kit": "hard_drive"}], motion("hard_drive", "hdd"),
     [cam("push_in", "hdd_platter", ["hdd_platter", "hdd_actuator"], -18, 48)], parts=_part_ids("hard_drive", "hdd"))
shot("lock_pins", "close-up of the pin stacks inside a lock: the key's cuts lift each pin pair until the gap lines up "
     "with the shear line", [{"id": "lock", "kit": "pin_tumbler_lock", "cut": [0, -1, 0]}],
     motion("pin_tumbler_lock", "lock") + [A("lock_shear_line", "highlight", 0.4, color="#FFD24A", strength=1.5, hold=True)],
     [cam("push_in", "lock_key_pin_2", ["lock_key_pin_0", "lock_key_pin_4", "lock_spring_2"], -8, 6)],
     parts=["lock_shear_line", "lock_key_pin_2", "lock_driver_pin_2", "lock_spring_2", "lock_key_blade", "lock_plug"])
shot("pen_tip", "giant close-up of a ballpoint tip sliced open: the steel ball rolls, picking up ink and laying a line",
     [{"id": "tip", "kit": "pen_tip"}], motion("pen_tip", "tip"),
     [cam("push_in", "tip_ball", ["tip_socket", "tip_ball"], -20, 8)], parts=_part_ids("pen_tip", "tip"))
shot("wind_turbine_cutaway", "inside a wind turbine's nacelle: the slow blades turn a shaft into a gearbox that spins "
     "the generator fast", [{"id": "wt", "kit": "wind_turbine", "cut": [0, -1, 0]}], motion("wind_turbine", "wt"),
     [cam("orbit", "wt_nacelle", ["wt_nacelle", "wt_main_shaft"], -24, 14, orbit=24)],
     parts=["wt_gearbox", "wt_generator", "wt_main_shaft", "wt_generator_coil"])

# ── Topic shots: compositions of several kits ──

ILLUS = "Illustrative - slowed"
HIDE_PANEL = ["oven_door", "oven_control_panel", "oven_shell_right"] + [f"oven_button_{i}" for i in range(3)]

shot("microwave_hero", "a real countertop microwave oven, camera slowly pushing in (hook / outro)",
     [{"id": "oven", "kind": "asset", "params": {"asset_id": "vintage_microwave", "size": 3.0}}],
     [A("oven", "spin", rate=3, axis="z")],
     [cam("push_in", "oven", ["oven"], -38, 18, lens=50)])

# ── Real objects: every CC0 photoscanned model in assets/models gets a hero shot (hook / outro / "this is it") ──
def register_real_shot(aid: str, description: str) -> str:
    """`<asset>_real`: the photoreal model turning while the camera pushes in (hook, outro, 'this is the device')."""
    shot(f"{aid}_real", f"the REAL object: a photorealistic {description}, turning slowly while the camera "
         f"pushes in (hook, outro or 'this is the device')", [{"id": "obj", "kind": "asset",
                                                               "params": {"asset_id": aid, "size": 3.0}}],
         [A("obj", "spin", rate=6, axis="z")], [cam("push_in", "obj", ["obj"], -35, 16, lens=50)])
    return f"{aid}_real"


def _real_object_shots():
    import json
    from pathlib import Path
    manifest = Path(__file__).resolve().parents[2] / "assets" / "models" / "manifest.json"
    for aid, m in json.loads(manifest.read_text()).items():
        if aid not in ("vintage_microwave", "ceiling_fan", "covered_car"):  # own shot / lies flat / unreadable blob
            register_real_shot(aid, m["description"])


_real_object_shots()

_wave_in = [[1.45, 0.2, 0.45], [0.9, 0.1, 0.5], [0.4, 0.3, 0.1], [-0.3, -0.2, 0.55], [-0.9, 0.3, 0.0],
            [-0.4, -0.3, -0.35], [0.3, 0.2, 0.3], [0.9, -0.2, -0.1]]
shot("microwave_inside", "inside a microwave oven (front cut away): microwaves bouncing between the metal walls "
     "while a bowl of soup turns on the glass turntable",
     [{"id": "oven", "kit": "microwave_cavity"},
      {"id": "soup", "kit": "bowl_of_soup", "parent": "oven_turntable", "position": [0, 0, 0.32], "scale": 0.62},
      {"id": "waves", "kind": "flow", "material": "air",
       "params": {"points": _wave_in, "count": 26, "radius": 0.035, "speed": 1.4}}],
     motion("microwave_cavity", "oven") + motion("bowl_of_soup", "soup") + [A("oven_door", "hide")],
     [cam("push_in", "oven_turntable", ["oven_left_wall", "oven_right_wall"], -8, 10, lens=50)],
     parts=["oven_turntable", "oven_waveguide", "oven_back_wall", "soup_soup", "soup_bowl", "waves"],
     background="dark", note=ILLUS)

shot("microwave_wave_path", "energy path inside a microwave: the magnetron on the side wall fires microwaves "
     "down the waveguide into the metal cooking box",
     [{"id": "oven", "kit": "microwave_cavity"},
      {"id": "mag", "kit": "magnetron", "position": [1.62, 0.25, 0.1], "scale": 0.36, "cut": [0, -1, 0]},
      {"id": "soup", "kit": "bowl_of_soup", "parent": "oven_turntable", "position": [0, 0, 0.32], "scale": 0.62},
      {"id": "waves", "kind": "flow", "material": "air",
       "params": {"points": [[1.62, 0.25, 0.5], [1.5, 0.2, 0.62], [1.2, 0.2, 0.5]] + _wave_in[1:], "count": 30,
                  "radius": 0.035, "speed": 1.4}}],
     motion("microwave_cavity", "oven") + motion("magnetron", "mag") + [A(HIDE_PANEL, "hide"),
      A("oven_waveguide", "highlight", 1.0, color="#3DA5FF", strength=1.5)],
     [cam("orbit", "oven_waveguide", ["oven_turntable", "mag"], 30, 16, orbit=10)],
     parts=["mag", "mag_cathode", "oven_waveguide", "soup_soup", "waves"], background="blue", note=ILLUS)

shot("magnetron_electrons", "top view into a cut-open magnetron: electrons spiral out from the glowing cathode "
     "past the copper vanes (this is what makes the microwaves)",
     [{"id": "mag", "kit": "magnetron", "cut": [0, 0, 1], "cut_offset": 0.05}],
     motion("magnetron", "mag") + [A("mag", "spin", rate=4, axis="z"),
                                   A([f"mag_fin_{i}" for i in range(5)] + ["mag_filament_leads"], "hide")],
     [cam("static", "mag_anode", ["mag_anode"], -10, 70, lens=60)],
     parts=["mag_cathode", "mag_anode", "mag_electrons"] + [f"mag_vane_{i}" for i in range(8)],
     background="dark", note=ILLUS)

_grid = [(x, 0.0, z) for z in (1.3, 0.0, -1.3) for x in (-1.3, 0.0, 1.3)]
shot("water_molecules_jostle", "a crowd of water molecules twisting back and forth with the flipping field, "
     "rubbing together: the friction becomes heat (they glow warmer)",
     [{"id": f"w{i}", "kit": "water_molecule", "position": list(p), "rotation": [0, 37 * i % 90, 0], "scale": 0.7}
      for i, p in enumerate(_grid)],
     [A([f"w{i}_charge_{c}" for i in range(9) for c in ("neg", "pos")], "hide")] +
     [A(f"w{i}", "oscillate", amplitude=50, hz=1.6, phase=(i * 0.37) % 1, axis="y") for i in range(9)] +
     [A([f"w{i}_oxygen" for i in range(9)], "highlight", 1.8, stagger=0.12, color=WARM, strength=1.2, hold=True)],
     [cam("push_in", "w4", [f"w{i}" for i in range(9)], -12, 8, lens=55)],
     parts=["w4", "w4_oxygen"], background="blue", note=ILLUS)

shot("water_dipole_flip", "one water molecule (a tiny magnet-like dipole) flipping to follow the microwave's "
     "electric field, billions of times per second",
     [{"id": "w", "kit": "water_molecule", "scale": 1.1},
      {"id": "field", "kit": "em_wave", "position": [0, 0.9, 0], "scale": 0.9}],
     [A("w", "oscillate", amplitude=80, hz=1.2, axis="y")],
     [cam("static", "w", ["w", "field_direction"], -18, 10, lens=50)],
     parts=["w_oxygen", "w_hydrogen_0", "w_charge_neg", "w_charge_pos", "field"], background="dark", note=ILLUS)

shot("soup_heating", "close-up of a bowl of soup heating up, steam rising",
     [{"id": "soup", "kit": "bowl_of_soup", "scale": 1.3},
      {"id": "steam", "kind": "flow", "material": "air", "params": {
          "points": [[0.45, 0, 0.35], [0.7, 0, 0.9], [0.4, 0, 1.5], [0.75, 0, 2.1]], "count": 10, "radius": 0.05,
          "speed": 0.6, "radial_copies": 5, "axis": "z"}}],
     motion("bowl_of_soup", "soup"),
     [cam("orbit", "soup", ["soup_bowl"], -15, 30, orbit=40, lens=60)],
     parts=["soup_soup", "soup_bowl", "soup_steam"], background="dark")  # dark: the white steam must read


# ── Storyboard -> SceneSpec ──

def catalog() -> str:
    """Prompt text: every shot, what it shows, and the part ids it can call out."""
    return "\n".join(f"- {n}: {s['desc']}." + (f" Callout parts: {', '.join(s['parts'][:14])}." if s["parts"] else "")
                     for n, s in SHOTS.items())


LABEL_MAX, MAX_LABELS = 18, 2  # chars per label; labels per reel (more is clutter)
# One real photographed place per reel (assets/hdri), so consecutive reels never look alike.
LOOKS = {"autoshop": "car repair workshop", "machine_shop": "metal machine shop", "powerplant": "industrial power plant hall",
         "neon": "dark studio with neon lights", "garage": "sunlit home garage", "aero_lab": "engineering lab / workshop",
         "street": "sunny city street outdoors", "hangar": "aircraft hangar"}
DEFAULT_ORBIT = {"orbit": 40, "top_down": 25, "static": 5}  # the renderer's defaults, used to speed them up
PACE, BLEND = 2.0, 0.35  # orbits sweep 2x faster; shot changes snap instead of drifting


# Each scene moves the camera differently, so a reel is never five left-to-right sweeps in a row.
MOVES = [
    lambda c: c.update(orbit=-abs(c["orbit"]), azimuth=-c.get("azimuth", -30)),           # sweep right to left
    lambda c: c.update(orbit=c["orbit"] * 0.3, rise=40, elevation=max(4, c.get("elevation", 20) - 12)),  # crane up
    lambda c: c.update(type="pull_out", orbit=c["orbit"] * 0.4, rise=-25),                 # reveal, settling down
    lambda c: c.update(orbit=abs(c["orbit"]), elevation=min(50, c.get("elevation", 20) + 22), rise=-15),  # high sweep
]


def _vary(c: dict, scene_no: int) -> None:
    MOVES[(scene_no - 1) % len(MOVES)](c)


def pace(cams: list[dict], narration: str, callouts: list[dict], scene_no: int) -> list[dict]:
    """Energetic camera: faster sweeps, a crash zoom on the hook, and a cut to a second angle inside each scene
    (onto the part being named, else at the second sentence) so no scene is one long slow orbit."""
    for c in cams:
        c["orbit"] = (c.get("orbit") if c.get("orbit") is not None else DEFAULT_ORBIT.get(c["type"], 12)) * PACE
        c["blend"] = BLEND
    first = cams[0]
    if scene_no == 0 and first["type"] in ("orbit", "push_in"):
        first["type"] = "rush"
    elif scene_no and first["type"] in ("orbit", "push_in", "pull_out"):
        _vary(first, scene_no)
    if len(cams) > 1:  # hand-timed multi-shot scenes keep their own cuts
        return cams
    sentences = [x for x in re.split(r"(?<=[.?!])\s+", narration.strip()) if x]
    side = 1 if first.get("azimuth", -30) < 0 else -1
    if callouts and isinstance(callouts[0].get("at"), str):
        c = callouts[0]
        cams.append({"type": "macro", "target": c["part"], "frame": [c["part"]], "at": c["at"],
                     "azimuth": first.get("azimuth", -30) + 18 * side, "elevation": first.get("elevation", 20) + 8,
                     "orbit": 16, "blend": BLEND})
    elif len(sentences) > 1 and len(sentences[1].split()) >= 3:
        cams.append({**first, "type": "push_in", "at": " ".join(sentences[1].split()[:3]), "rise": 0.0,
                     "azimuth": first.get("azimuth", -30) + 65 * side,
                     "elevation": 34 if first.get("elevation", 20) < 25 else 22, "blend": BLEND})
    return cams


def build(board: dict) -> dict:
    """Storyboard {"title", "scenes": [{"id", "shot", "narration", "keywords"?, "callouts"?, "label"?}]}
    -> SceneSpec source dict. Raises ValueError with a message the AI can act on."""
    scenes, errs, labels = [], [], 0
    look = board.get("look") if board.get("look") in LOOKS else None
    for i, sb in enumerate(board.get("scenes") or []):
        sid = re.sub(r"[^A-Za-z0-9_]", "_", str(sb.get("id") or f"s{i}"))
        name = sb.get("shot")
        if name not in SHOTS:
            errs.append(f"scene {sid}: unknown shot {name!r}; pick one from SHOT LIBRARY")
            continue
        s = copy.deepcopy(SHOTS[name])
        acts = s["actions"]
        for c in sb.get("callouts") or []:
            if c.get("part") not in s["parts"]:
                errs.append(f"scene {sid}: callout part {c.get('part')!r} not in {name}'s callout parts {s['parts']}")
                continue
            acts.append({"target": c["part"], "do": "highlight", "at": c.get("at", 0.5), "duration": 2.0,
                         "params": {"color": "#FFD24A", "strength": 1.2}, "sfx": "pop"})
        label = None
        if sb.get("label") and labels < MAX_LABELS:  # a 2D tag on screen: a 3D label made the camera back off
            labels += 1
            label = str(sb["label"]).upper()[:LABEL_MAX]
        s["shots"] = pace(s["shots"], sb.get("narration", ""), sb.get("callouts") or [], i)
        own = s["background"] or (s["note"] and BACKGROUNDS[i % len(BACKGROUNDS)])  # diagrams keep a clean backdrop
        scenes.append({"id": sid, "narration": sb.get("narration", ""), "objective": s["desc"],
                       "background": own or look or BACKGROUNDS[i % len(BACKGROUNDS)],
                       "keywords": sb.get("keywords") or [], **({"note": s["note"]} if s["note"] else {}),
                       **({"label": label} if label else {}), "objects": s["objects"], "actions": acts, "shots": s["shots"]})
    used = [sb.get("shot") for sb in board.get("scenes") or []]
    errs += [f"shot {n!r} is used {used.count(n)} times; max 2 (repeats look like a frozen reel), pick other shots"
             for n in dict.fromkeys(used) if used.count(n) > 2]
    if errs:
        raise ValueError("\n".join(errs))
    hook = " ".join(str(board.get("hook_text") or "").upper().split()[:6])[:40]
    return {"title": board.get("title") or "Untitled", **({"hook_text": hook} if hook else {}), "scenes": scenes}


if __name__ == "__main__":  # render one still per shot into a contact sheet
    import sys
    from pathlib import Path

    from PIL import Image, ImageDraw

    from engine.studio import pipeline
    from engine.studio.spec import VideoSpec, resolve, tokens

    out = Path(sys.argv[1])
    names = sys.argv[2].split(",") if len(sys.argv) > 2 else list(SHOTS)
    board = {"title": "shots", "scenes": [{"id": n, "shot": n, "narration": "This is the part we are looking at "
                                           "today, and it is working right now in front of you."} for n in names]}
    spec = VideoSpec.model_validate(build(board))
    pipeline.resolve_assets(spec)
    toks = tokens(spec.script)
    plan = resolve(spec, [(t, i / 2.6, i / 2.6 + 0.3) for i, t in enumerate(toks)], len(toks) / 2.6)
    stills = pipeline.render_stills(plan, out)
    ims = [Image.open(p).resize((270, 480)) for p in stills]
    cols = min(6, len(ims))
    sheet = Image.new("RGB", (270 * cols, 500 * math.ceil(len(ims) / cols)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (im, n) in enumerate(zip(ims, names)):
        x, y = (i % cols) * 270, (i // cols) * 500
        sheet.paste(im, (x, y))
        d.text((x + 5, y + 482), n, fill="black")
    sheet.save(out / "sheet.jpg")
    print(out / "sheet.jpg")
