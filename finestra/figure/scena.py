"""The 3D diagram of the first view, made once with Blender on the processor; the program only shows the pictures.

    blender -b --factory-startup -P finestra/figure/scena.py -- <folder> [width] [samples] [layer ...]

One picture for each layer (an object, a cable, a model on the graphics card), on or off, all with the same frame, transparent, with
its own soft shadow; and punti.json with where things are in the frame (0..1), for labels and moving dots. taglia.py cuts them to size."""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = Path(ARGS[0] if ARGS else "resa").resolve()
WIDTH = int(ARGS[1]) if len(ARGS) > 1 else 1240
SAMPLES = int(ARGS[2]) if len(ARGS) > 2 else 64
ONLY = ARGS[3:]
FRAME, RATIO, UP = 21.0, 400 / 812, 0.62  # width of what the camera sees, height over width, how much higher than the origin it looks
R2, R6 = math.sqrt(2), math.sqrt(6)


def linear(colour):
    out = []
    for i in (1, 3, 5):
        c = int(colour[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return (*out, 1.0)


def frame(point):
    """Where a point of the scene falls in the picture: (0..1, 0..1) from the top left."""
    x, y, z = point
    sx, sy = (x + y) / R2, (y - x) / R6 + 2 * z / R6 - UP
    return round(0.5 + sx / FRAME, 4), round(0.5 - sy / (FRAME * RATIO), 4)


# ---------------------------------------------------------------- materials
def material(name, colour, rough=0.35, metal=0.0, coat=0.0, glow=0.0):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for socket, value in (("Base Color", linear(colour)), ("Roughness", rough), ("Metallic", metal), ("Coat Weight", coat), ("Coat Roughness", 0.12),
                          ("Emission Color", linear(colour)), ("Emission Strength", glow)):
        p.inputs[socket].default_value = value
    return m


def look(on):
    """The materials of an object: porcelain and Prussian blue, or all pale clay when it is off."""
    if on:
        return {"body": material("porcelain", "#f3f4f6", 0.32, coat=0.35), "accent": material("prussian", "#1e4e8c", 0.24, coat=0.6),
                "ink": material("ink", "#1b2027", 0.38, coat=0.2), "brass": material("brass", "#e0a63a", 0.28, metal=0.55, coat=0.3),
                "light": material("lit window", "#ffcf73", 0.4, glow=1.6), "roof": material("prussian matte", "#1e4e8c", 0.62), "sky": material("sky porcelain", "#cfdcec", 0.42, coat=0.25), "metal": material("aluminium", "#c9ced6", 0.32, metal=0.9)}
    clay = material("clay", "#e3e6ea", 0.55)
    dark = material("clay dark", "#b9c0c9", 0.55)
    return {"body": clay, "accent": dark, "ink": material("clay ink", "#8f98a4", 0.6), "brass": dark, "light": dark, "metal": dark, "roof": dark, "sky": clay}


# ---------------------------------------------------------------- shapes
def finish(ob, mat, bevel=0.0, segments=6, layer=None):
    ob.data.materials.append(mat)
    for f in ob.data.polygons:
        f.use_smooth = True
    if bevel:
        b = ob.modifiers.new("bevel", "BEVEL")
        b.width, b.segments, b.limit_method, b.angle_limit, b.harden_normals = bevel, segments, "ANGLE", math.radians(30), True
    layer.objects.link(ob)
    return ob


def mesh(name, build):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    build(bm)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    return bpy.data.objects.new(name, me)


def box(layer, mat, centre, size, bevel=0.1, turn=0.0, cuts=()):
    def build(bm):
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    ob = mesh("box", build)
    ob.location, ob.rotation_euler.z = centre, turn
    finish(ob, mat, bevel, layer=layer)
    for c in cuts:
        m = ob.modifiers.new("cut", "BOOLEAN")
        m.operation, m.object, m.solver = "DIFFERENCE", c, "EXACT"
    if cuts:
        m = ob.modifiers.new("edge", "BEVEL")
        m.width, m.segments, m.limit_method, m.angle_limit, m.harden_normals = 0.022, 3, "ANGLE", math.radians(50), True
    return ob


def cutter(centre, size, bevel=0.12):
    """A box that carves another; never in the picture."""
    def build(bm):
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
        edges = [e for e in bm.edges if abs((e.verts[0].co - e.verts[1].co).normalized().z) > 0.9]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=6, affect="EDGES", profile=0.5)
    ob = mesh("cutter", build)
    ob.location, ob.hide_render = centre, True
    bpy.context.scene.collection.objects.link(ob)
    ob.display_type = "WIRE"
    return ob


def cylinder(layer, mat, centre, radius, height, bevel=0.05, axis="Z", sides=96):
    ob = mesh("cylinder", lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=height))
    ob.location = centre
    if axis == "X":
        ob.rotation_euler.y = math.pi / 2
    elif axis == "Y":
        ob.rotation_euler.x = math.pi / 2
    return finish(ob, mat, bevel, 5, layer)


def sphere(layer, mat, centre, radius):
    ob = mesh("sphere", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=96, v_segments=48, radius=radius))
    ob.location = centre
    return finish(ob, mat, layer=layer)


def ring(layer, mat, centre, radius, thick, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=radius, minor_radius=thick, major_segments=128, minor_segments=24, location=centre, rotation=turn)
    ob = bpy.context.object
    for c in list(ob.users_collection):
        c.objects.unlink(ob)
    return finish(ob, mat, layer=layer)


def prism(layer, mat, outline, axis_from, axis_to, bevel=0.06):
    """A flat outline in the (y, z) plane pushed along x."""
    def build(bm):
        a, b = ([bm.verts.new((x, y, z)) for y, z in outline] for x in (axis_from, axis_to))
        bm.faces.new(a[::-1]), bm.faces.new(b)
        for i in range(len(outline)):
            j = (i + 1) % len(outline)
            bm.faces.new((a[i], a[j], b[j], b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    return finish(mesh("prism", build), mat, bevel, layer=layer)


def route(points, radius=0.7, steps=14):
    """The corners of a path on the floor made round."""
    out = [Vector((*points[0], 0))]
    for a, b, c in zip(points, points[1:], points[2:]):
        a, b, c = (Vector((*p, 0)) for p in (a, b, c))
        r = min(radius, (a - b).length / 2, (c - b).length / 2)
        start, end = b + (a - b).normalized() * r, b + (c - b).normalized() * r
        out += [(1 - k) ** 2 * start + 2 * k * (1 - k) * b + k ** 2 * end for k in (i / steps for i in range(steps + 1))]
    return [*out, Vector((*points[-1], 0))]


def cable(layer, mat, collar, points, height=0.17, thick=0.115):
    path = route(points)
    curve = bpy.data.curves.new("cable", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution, curve.use_fill_caps = "3D", thick, 10, True
    line = curve.splines.new("POLY")
    line.points.add(len(path) - 1)
    for p, v in zip(line.points, path):
        p.co = (v.x, v.y, height, 1)
    ob = bpy.data.objects.new("cable", curve)
    curve.materials.append(mat)
    layer.objects.link(ob)
    for end, other in ((path[0], path[1]), (path[-1], path[-2])):
        along = (other - end).normalized()
        cylinder(layer, collar, (end.x + along.x * 0.16, end.y + along.y * 0.16, height), thick * 1.75, 0.34, 0.04, "X" if abs(along.x) > 0.5 else "Y")
    return path


# ---------------------------------------------------------------- the diagram
HUB, HOUSE, GLOBE = (-0.37, 0.37), (-0.37, 6.15), (5.75, 0.37)
CARD, CLOUD = (-2.75, -6.1), (-7.7, -0.75)
SLOTS = [CARD[0] + x for x in (-0.95, 0.15, 1.25, 2.35)]
# where a cable ends in front of an object it stops at its edge, where it ends behind it goes in: the pictures are laid one over the
# other in the order of ORDER, from the farthest
CABLES = {"c_card": [(-2.2, -5.0), (-2.2, -0.25), (-1.4, -0.25)], "c_cloud": [(-6.6, -0.75), (-4.3, -0.75), (-4.3, 0.95), (-1.4, 0.95)],
          "c_home": [(-0.37, 1.4), (-0.37, 4.84)], "c_internet": [(0.79, 0.37), (4.6, 0.37)]}
ORDER = ["cloud", "c_cloud", "home", "c_home", "c_card", "hub", "c_internet", "internet", "card", "model0", "model1", "model2", "model3"]


def puck(layer, m, at, radius=1.32):
    cylinder(layer, m["body"], (*at, 0.13), radius, 0.26, 0.09)
    cylinder(layer, m["accent"], (*at, 0.275), radius * 0.86, 0.05, 0.02)


def hub(layer, m):
    x, y = HUB
    box(layer, m["accent"], (x, y, 0.62), (2.35, 2.35, 1.12), 0.34)
    box(layer, m["ink"], (x, y, 0.07), (2.05, 2.05, 0.14), 0.05)
    box(layer, m["body"], (x, y, 1.2), (1.3, 1.3, 0.16), 0.05)  # the diamond of the icon: seen from here, a square is one
    box(layer, m["accent"], (x - 0.02, y - 0.02, 1.29), (1.35, 0.11, 0.04), 0.018, math.pi / 4)
    sphere(layer, m["brass"], (x + 0.6, y + 0.6, 1.3), 0.165)


def card(layer, m):
    x, y = CARD
    holes = [cutter((s, y - 0.02, 0.75), (0.92, 1.72, 0.62), 0.12) for s in SLOTS]
    fan = cutter((x - 2.3, y, 0.8), (1.0, 1.0, 0.7), 0.499)
    box(layer, m["body"], (x, y, 0.38), (6.5, 2.35, 0.52), 0.13, cuts=[*holes, fan])
    box(layer, m["ink"], (x + 0.1, y, 0.08), (6.1, 2.0, 0.12), 0.04)
    cylinder(layer, m["ink"], (x - 2.3, y, 0.46), 0.48, 0.02, 0.005)
    for i in range(9):
        a = i * math.tau / 9
        box(layer, m["metal"], (x - 2.3 + 0.27 * math.cos(a), y + 0.27 * math.sin(a), 0.5), (0.34, 0.1, 0.03), 0.012, a + 0.55)
    cylinder(layer, m["accent"], (x - 2.3, y, 0.54), 0.13, 0.07, 0.02)
    for i in range(11):  # the contacts
        box(layer, m["brass"], (x - 0.6 + i * 0.26, y - 1.2, 0.2), (0.16, 0.1, 0.16), 0.015)
    box(layer, m["metal"], (x - 3.32, y, 0.5), (0.09, 2.3, 0.98), 0.03)


def model(slot):
    def build(layer, m):
        box(layer, m["accent"], (SLOTS[slot], CARD[1] - 0.02, 0.86), (0.84, 1.64, 0.96), 0.13)
        box(layer, m["body"], (SLOTS[slot], CARD[1] - 0.02, 1.345), (0.46, 1.2, 0.03), 0.012)
    return build


def house(layer, m):
    x, y = HOUSE
    puck(layer, m, HOUSE)
    box(layer, m["body"], (x, y, 0.86), (1.34, 1.3, 1.14), 0.05)
    half, low, top, thick = 0.92, 1.24, 2.14, 0.17
    prism(layer, m["body"], [(y - 0.64, 1.36), (y + 0.64, 1.36), (y, 1.98)], x - 0.66, x + 0.66, 0.02)
    prism(layer, m["roof"], [(y - half, low), (y, top), (y + half, low), (y + half, low + thick * 1.1), (y, top + thick * 1.25), (y - half, low + thick * 1.1)], x - 0.86, x + 0.86, 0.045)
    box(layer, m["body"], (x - 0.3, y + 0.42, 2.0), (0.26, 0.26, 0.6), 0.03)
    box(layer, m["ink"], (x + 0.67, y - 0.28, 0.66), (0.05, 0.36, 0.7), 0.02)
    box(layer, m["light"], (x + 0.67, y + 0.27, 0.9), (0.05, 0.38, 0.38), 0.02)
    box(layer, m["light"], (x + 0.02, y - 0.65, 0.92), (0.42, 0.05, 0.4), 0.02)


def globe(layer, m):
    x, y = GLOBE
    puck(layer, m, GLOBE)
    z, r = 1.52, 1.06
    cylinder(layer, m["metal"], (x, y, 0.4), 0.34, 0.3, 0.05)
    sphere(layer, m["accent"], (x, y, z), r)
    for turn in ((0, 0, 0), (math.pi / 2, 0, 0), (math.pi / 2, 0, math.pi / 3), (math.pi / 2, 0, -math.pi / 3)):
        ring(layer, m["body"], (x, y, z), r + 0.004, 0.028, turn)
    for up in (0.56, -0.56):
        ring(layer, m["body"], (x, y, z + up), math.sqrt(r * r - up * up) + 0.004, 0.028)


def cloud(layer, m):
    x, y = CLOUD
    puck(layer, m, CLOUD, 1.12)
    cylinder(layer, m["metal"], (x, y, 0.55), 0.09, 0.6, 0.02)
    ball = bpy.data.metaballs.new("cloud")
    ball.resolution, ball.render_resolution, ball.threshold = 0.045, 0.045, 0.35
    for a, up, r in ((-0.98, 0.0, 0.62), (-0.34, 0.34, 0.86), (0.42, 0.24, 0.78), (1.02, -0.02, 0.58), (0.0, -0.06, 0.75)):
        e = ball.elements.new()
        e.co, e.radius = (a / R2 * 0.86, a / R2 * 0.86, up * 0.86), r * 1.08
    ob = bpy.data.objects.new("cloud", ball)
    ob.location = (x, y, 1.3)
    layer.objects.link(ob)
    bpy.context.view_layer.update()
    solid = bpy.data.objects.new("cloud", bpy.data.meshes.new_from_object(ob.evaluated_get(bpy.context.evaluated_depsgraph_get())))
    solid.location = ob.location
    layer.objects.unlink(ob)
    finish(solid, m["sky"], layer=layer)


def wire(name):
    def build(layer, m):
        cable(layer, m["accent"], m["metal"], CABLES[name])
    return build


LAYERS = {"hub": hub, "card": card, "home": house, "internet": globe, "cloud": cloud, **{f"model{i}": model(i) for i in range(4)}, **{n: wire(n) for n in CABLES}}
ALWAYS = {"hub", *(f"model{i}" for i in range(4))}  # these have no "off": the program is running, a model that is not there is not drawn


# ---------------------------------------------------------------- studio
def studio():
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device, s.cycles.samples, s.cycles.use_denoising, s.cycles.denoiser = "CPU", SAMPLES, True, "OPENIMAGEDENOISE"
    s.cycles.use_adaptive_sampling, s.cycles.adaptive_threshold = True, 0.01
    s.cycles.sample_clamp_indirect = 4
    s.render.film_transparent = True
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = WIDTH, round(WIDTH * RATIO), 100
    s.render.image_settings.file_format, s.render.image_settings.color_mode, s.render.image_settings.color_depth = "PNG", "RGBA", "8"
    s.view_settings.view_transform, s.view_settings.look = "Khronos PBR Neutral", "None"
    camera = bpy.data.cameras.new("camera")
    camera.type, camera.ortho_scale, camera.clip_end = "ORTHO", FRAME, 200
    c = bpy.data.objects.new("camera", camera)
    c.location = Vector((1, -1, 1)).normalized() * 60 + Vector((-1, 1, 2)) / R6 * UP
    c.rotation_euler = (math.acos(1 / math.sqrt(3)), 0, math.pi / 4)
    s.collection.objects.link(c)
    s.camera = c
    floor = mesh("floor", lambda bm: bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=60))
    floor.is_shadow_catcher = True
    s.collection.objects.link(floor)
    world = bpy.data.worlds.new("world")
    s.world = world
    world.use_nodes = True
    back = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    back.inputs["Color"].default_value, back.inputs["Strength"].default_value = (0.93, 0.96, 1.0, 1), 0.72
    for place, size, power, colour in (((-9, -5, 13), 9, 1500, (1.0, 0.985, 0.96)), ((10, -9, 9), 12, 420, (0.92, 0.96, 1.0)), ((0, 14, 8), 8, 380, (1, 1, 1))):
        light = bpy.data.lights.new("softbox", "AREA")
        light.shape, light.size, light.energy, light.color = "DISK", size, power, colour
        ob = bpy.data.objects.new("softbox", light)
        ob.location = place
        ob.rotation_euler = (Vector((-1, 0, 0)) - Vector(place)).to_track_quat("-Z", "Y").to_euler()
        s.collection.objects.link(ob)
    return s


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = studio()
    OUT.mkdir(parents=True, exist_ok=True)
    built = {}
    for name, build in LAYERS.items():
        for on in ((True,) if name in ALWAYS else (True, False)):
            layer = bpy.data.collections.new(f"{name}_{'on' if on else 'off'}")
            scene.collection.children.link(layer)
            build(layer, look(on))
            built[layer.name] = layer
    points = {name: [frame((v.x, v.y, 0.17)) for v in route(path)] for name, path in CABLES.items()}
    points.update({f"model{i}": [frame((s, CARD[1], 1.36))] for i, s in enumerate(SLOTS)})
    points.update(hub=[frame((*HUB, 0.6))], home=[frame((*HOUSE, 1.0))], internet=[frame((*GLOBE, 1.4))], cloud=[frame((*CLOUD, 1.4))], card=[frame((*CARD, 0.4))])
    (OUT / "punti.json").write_text(json.dumps({"order": ORDER, "ratio": RATIO, "points": points}), encoding="utf-8")
    shots = [("all_on", [n for n in built if n.endswith("_on")]), ("all_off", [n for n in built if n.endswith("_off") or n == "hub_on"])] if ONLY == ["preview"] \
        else [(n, [n]) for n in built if not ONLY or n in ONLY]
    for file, shown in shots:
        for name, layer in built.items():
            layer.hide_render = name not in shown
        scene.render.filepath = str(OUT / f"{file}.png")
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
