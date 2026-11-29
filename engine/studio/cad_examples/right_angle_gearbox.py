# Right-angle gearbox: input shaft -> spur pair -> bevel pair turns the drive 90 degrees. Units: mm, Z up.
import math
import cadquery as cq
from cq_gears import BevelGear, SpurGear

M = 2.0  # gear module (tooth size)
pinion = SpurGear(module=M, teeth_number=12, width=10, bore_d=6).build()            # axis = Z
wheel = SpurGear(module=M, teeth_number=24, width=10, bore_d=8).build().translate((M * (12 + 24) / 2, 0, 0))
bevel_a = BevelGear(module=M, teeth_number=20, cone_angle=45, face_width=8, bore_d=8).build() \
    .translate((M * 18, 0, 14))                                                        # on the wheel's shaft, axis Z
bevel_b = BevelGear(module=M, teeth_number=20, cone_angle=45, face_width=8, bore_d=8).build() \
    .rotate((0, 0, 0), (1, 0, 0), 90).rotate((0, 0, 0), (0, 0, 1), 9).translate((M * 18, -20, 34))  # axis = Y, meshes
shaft_in = cq.Workplane("XY").circle(3).extrude(60).translate((0, 0, -40))
shaft_mid = cq.Workplane("XY").circle(4).extrude(60).translate((M * 18, 0, -12))
shaft_out = cq.Workplane("XZ").circle(4).extrude(-50).translate((M * 18, -20, 34))
case = (cq.Workplane("XY").box(100, 70, 80).translate((M * 9, -5, 12))
        .faces(">Z").shell(-3))                                                        # hollow box, open top

PARTS = [
    {"id": "case", "shape": case, "material": "clay"},
    {"id": "pinion", "shape": pinion, "material": "brass", "pivot": (0, 0, 0), "nocut": True},
    {"id": "shaft_in", "shape": shaft_in, "material": "chrome", "pivot": (0, 0, 0), "parent": "pinion", "nocut": True},
    {"id": "wheel", "shape": wheel, "material": "steel", "pivot": (M * 18, 0, 0), "nocut": True},
    {"id": "shaft_mid", "shape": shaft_mid, "material": "chrome", "pivot": (M * 18, 0, 0), "parent": "wheel", "nocut": True},
    {"id": "bevel_a", "shape": bevel_a, "material": "accent", "pivot": (M * 18, 0, 0), "parent": "wheel", "nocut": True},
    {"id": "bevel_b", "shape": bevel_b, "material": "blue", "pivot": (M * 18, 0, 34), "nocut": True},
    {"id": "shaft_out", "shape": shaft_out, "material": "chrome", "pivot": (M * 18, 0, 34), "parent": "bevel_b", "nocut": True},
]
# MOTION (JSON, in the answer): pinion spin 120 deg/s about z; wheel -60 (24/12 teeth, opposite);
# bevel_b 60 about y (20/20 teeth): spin rates follow the tooth ratios.
