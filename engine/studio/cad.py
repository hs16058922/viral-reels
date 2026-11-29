"""Run AI-written CadQuery code safely and export each part as an STL the renderer can animate.

The code must define PARTS = [{"id", "shape", "material", "pivot"?, "parent"?, "nocut"?}, ...] (shapes in mm, any
size). Every part is exported centred on its pivot (its spin/hinge point) and the whole device is scaled to ~3 units,
so the kit can spin a gear about its own axle. The code runs in a separate interpreter with no environment (no API
keys), a time limit, and only cadquery / cq_gears / math importable.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

ALLOWED_IMPORTS = {"cadquery", "cq_gears", "math"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "__import__", "globals", "locals", "vars", "getattr", "setattr",
                "delattr", "input", "breakpoint", "memoryview", "help", "exit", "quit"}
SIZE = 3.0  # device's largest dimension in scene units


def check_code(code: str) -> None:
    """Reject anything but plain modelling code (ValueError with the reason)."""
    tree = ast.parse(code)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            bad = [a.name for a in n.names if a.name.split(".")[0] not in ALLOWED_IMPORTS]
        elif isinstance(n, ast.ImportFrom):
            bad = [] if (n.module or "").split(".")[0] in ALLOWED_IMPORTS else [n.module]
        elif isinstance(n, ast.Name) and n.id in BANNED_NAMES:
            bad = [n.id]
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__"):
            bad = [n.attr]
        else:
            continue
        if bad:
            raise ValueError(f"not allowed in the CAD code: {bad} (only cadquery, cq_gears, math)")


HARNESS = r'''
import json, sys
import cadquery as cq
code, out = sys.stdin.read(), sys.argv[1]
ns = {}
exec(code, ns)
parts = ns.get("PARTS")
assert isinstance(parts, list) and parts, "the code must define PARTS = [ {...}, ... ]"
def shape_of(s):
    if isinstance(s, cq.Workplane):
        v = [x for x in s.vals() if isinstance(x, cq.Shape)]
        assert v, "a part's Workplane has no solid"
        return v[0] if len(v) == 1 else cq.Compound.makeCompound(v)
    assert isinstance(s, cq.Shape), f"shape must be a cadquery Workplane or Shape, got {type(s).__name__}"
    return s
shapes = [shape_of(p["shape"]) for p in parts]
bb = shapes[0].BoundingBox()
for s in shapes[1:]:
    bb.add(s.BoundingBox())
c = cq.Vector(bb.center.x, bb.center.y, bb.center.z)
k = SIZE / max(bb.xlen, bb.ylen, bb.zlen, 1e-6)
rows, world = [], {}
for p, s in zip(parts, shapes):
    pid = str(p["id"])
    piv = cq.Vector(*p["pivot"]) if p.get("pivot") is not None else s.BoundingBox().center
    pw = (piv - c) * k
    s2 = s.translate(-c).scale(k).translate(-pw)
    cq.exporters.export(s2, f"{out}/{pid}.stl", tolerance=0.004, angularTolerance=0.15)
    world[pid] = pw
    par = p.get("parent")
    rel = pw - world[par] if par else pw
    rows.append({"id": pid, "material": p.get("material", "steel"), "parent": par, "nocut": bool(p.get("nocut")),
                 "position": [round(rel.x, 5), round(rel.y, 5), round(rel.z, 5)]})
json.dump(rows, open(f"{out}/parts.json", "w"))
'''.replace("SIZE", repr(SIZE))


def build(code: str, out_dir: Path, timeout: int = 240) -> list[dict]:
    """Code -> STL per part in out_dir; returns [{id, material, parent, nocut, position, file}]."""
    check_code(code)
    out_dir.mkdir(parents=True, exist_ok=True)
    for f in out_dir.glob("*.stl"):
        f.unlink()
    r = subprocess.run([sys.executable, "-I", "-c", HARNESS, str(out_dir)], input=code, capture_output=True, text=True,
                       timeout=timeout, cwd=out_dir, env={"PATH": "/usr/bin:/bin"})
    if r.returncode:
        raise ValueError("CAD code failed:\n" + r.stderr.strip()[-1500:])
    rows = json.loads((out_dir / "parts.json").read_text())
    for row in rows:
        row["file"] = str((out_dir / f"{row['id']}.stl").resolve())
    return rows
