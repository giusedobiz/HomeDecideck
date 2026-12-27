"""The 3D picture of the access screen: this device, the lock the data goes through, the program on the PC. Same camera, light and
materials as the diagram of the window (finestra/figure/scena.py), made once with Blender on the processor.

    blender -b --factory-startup -P decisioni/figure/scena_accesso.py -- <folder> 2400 160 preview

"preview" makes one picture with everything in it (all_on.png); ritaglia.py cuts it for the page."""
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "finestra" / "figure"))
import scena as s  # noqa: E402

DEVICE, LOCK, HUB = (-5.45, 0.37), (-0.45, 0.37), (4.6, 0.37)
s.HUB = HUB


def device(layer, m):
    x, y = DEVICE
    s.box(layer, m["ink"], (x, y - 0.1, 0.05), (2.7, 1.9, 0.1), 0.04)
    s.box(layer, m["body"], (x, y - 0.1, 0.2), (3.0, 2.15, 0.2), 0.085)
    s.box(layer, m["metal"], (x, y + 0.08, 0.302), (2.5, 0.86, 0.02), 0.009)
    for row in range(3):
        for i in range(9):
            s.box(layer, m["body"], (x - 1.08 + i * 0.27, y + 0.34 - row * 0.27, 0.325), (0.215, 0.205, 0.05), 0.02)
    s.box(layer, m["metal"], (x, y - 0.78, 0.302), (0.86, 0.42, 0.02), 0.009)
    lean = math.radians(12)
    up, back = math.cos(lean), math.sin(lean)
    bottom = Vector((x, y + 0.95, 0.3))

    def leaf(mat, size, height, ahead, shift=0.0, bevel=0.05):  # a slab that leans with the screen
        ob = s.box(layer, mat, (0, 0, 0), size, bevel)
        ob.rotation_euler.x = -lean
        ob.location = bottom + Vector((shift, back * height - up * ahead, up * height + back * ahead))
    leaf(m["body"], (3.0, 0.15, 2.05), 1.03, 0, bevel=0.065)
    leaf(m["accent"], (2.72, 0.05, 1.76), 1.05, 0.07, bevel=0.02)
    for width, height, shift in ((1.3, 1.5, -0.45), (1.9, 1.12, -0.15), (1.55, 0.74, -0.325)):
        leaf(m["body"], (width, 0.05, 0.13), height, 0.085, shift, 0.02)


def lock(layer, m):
    x, y = LOCK
    s.cylinder(layer, m["body"], (x, y, 0.13), 1.0, 0.26, 0.09)
    s.cylinder(layer, m["accent"], (x, y, 0.275), 0.86, 0.05, 0.02)
    s.box(layer, m["brass"], (x, y, 0.86), (1.12, 0.56, 1.0), 0.16)
    for side in (-0.3, 0.3):
        s.cylinder(layer, m["metal"], (x + side, y, 1.5), 0.09, 0.5, 0.01)
    curve = bpy.data.curves.new("shackle", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", 0.09, 10
    line = curve.splines.new("POLY")
    line.points.add(32)
    for i, p in enumerate(line.points):
        a = math.pi * i / 32
        p.co = (x + 0.3 * math.cos(a), y, 1.74 + 0.3 * math.sin(a), 1)
    line.use_smooth = True
    ob = bpy.data.objects.new("shackle", curve)
    curve.materials.append(m["metal"])
    layer.objects.link(ob)
    s.cylinder(layer, m["ink"], (x, y - 0.27, 0.94), 0.115, 0.05, 0.01, "Y")
    s.box(layer, m["ink"], (x, y - 0.27, 0.76), (0.085, 0.05, 0.3), 0.02)


s.CABLES.update(c_in=[(-4.0, 0.37), (-1.4, 0.37)], c_out=[(0.5, 0.37), (3.45, 0.37)])
s.LAYERS.clear()
s.LAYERS.update({"device": device, "c_in": s.wire("c_in"), "lock": lock, "c_out": s.wire("c_out"), "hub": s.hub})
s.ALWAYS |= set(s.LAYERS)
s.ORDER[:] = ["device", "c_in", "lock", "c_out", "hub"]
s.main()
