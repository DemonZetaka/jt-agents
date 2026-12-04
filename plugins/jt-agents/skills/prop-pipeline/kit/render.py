"""QA render: <venv python> render.py <asset> [shot ...]   shots: hero near front top face close side low back
env: SPP (48), SCALE (1), MOOD (warm|cool|dark|light)"""
import bpy, math, sys, os, json
from mathutils import Vector
asset = sys.argv[1]
shots = sys.argv[2:] or ["hero"]
KIT = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(os.environ.get("RYDIA_WORK") or os.path.join(os.path.expanduser("~"), "rydia-work"), "out", asset)
bpy.ops.wm.open_mainfile(filepath=f"{D}/{asset}.blend")
st = json.load(open(f"{D}/stats.json"))["bounds"]
lo, hi = Vector(st["lo"]), Vector(st["hi"])
c = (lo + hi) / 2
W, Dp, H = st["width"], st["depth"], st["height"]
R = max(W, Dp, H)
sc = bpy.context.scene
for o in bpy.data.objects:
    if not o.name.endswith("LOD0") or o.name.startswith("UCX"):
        o.hide_render = True
mood = os.environ.get("MOOD", "warm")
M = {"warm": ((0.16, 0.13, 0.11), (1.0, 0.86, 0.7), (0.7, 0.8, 1.0), 0.25),
     "cool": ((0.13, 0.14, 0.17), (0.8, 0.88, 1.0), (1.0, 0.8, 0.6), 0.25),
     "dark": ((0.05, 0.05, 0.06), (1.0, 0.9, 0.8), (0.6, 0.7, 1.0), 0.08),
     "light": ((0.5, 0.5, 0.5), (1.0, 0.97, 0.92), (0.85, 0.9, 1.0), 0.6)}[mood]


def plane(name, size, loc, rot, colr, rough):
    bpy.ops.mesh.primitive_plane_add(size=size, location=loc, rotation=rot)
    p = bpy.context.object
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*colr, 1)
    b.inputs["Roughness"].default_value = rough
    p.data.materials.append(m)


plane("floor", R * 30, (c.x, c.y, lo.z - 0.0005), (0, 0, 0), M[0], 0.55)
plane("wall", R * 30, (c.x, hi.y + R * 2.5, 0), (math.radians(90), 0, 0), tuple(x * 0.8 for x in M[0]), 0.9)


def area(loc, energy, size, colr, tgt):
    bpy.ops.object.light_add(type="AREA", location=loc)
    l = bpy.context.object
    l.data.energy = energy
    l.data.size = size
    l.data.color = colr
    l.rotation_euler = (Vector(tgt) - l.location).to_track_quat("-Z", "Y").to_euler()


E = 120 * R * R
area((c.x - R * 1.6, c.y - R * 1.8, hi.z + R * 1.6), E * 2.2, R * 1.2, M[1], c)
area((c.x + R * 2.0, c.y - R * 1.2, c.z + R * 0.6), E * 0.8, R * 1.8, M[2], c)
area((c.x + R * 0.3, c.y + R * 1.6, hi.z + R * 1.0), E * 1.0, R * 1.0, (1, 1, 1), c)
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
w.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.52, 0.56, 1)
w.node_tree.nodes["Background"].inputs[1].default_value = M[3]
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = int(os.environ.get("SPP", "48"))
sc.cycles.use_denoising = True
sc.view_settings.view_transform = "AgX"
sc.view_settings.look = "AgX - Medium High Contrast"
scale = float(os.environ.get("SCALE", "1"))
cd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
SH = {
    "hero": ((c.x + R * 0.85, c.y - R * 1.45, c.z + R * 0.65 + H * 0.2), c, 45, (1400, 1000)),
    "near": ((c.x + W * 0.55 + Dp * 0.25, c.y - Dp * 0.75 - W * 0.45, hi.z + max(W, Dp) * 0.55), (c.x, c.y, c.z), 45, (1400, 1000)),
    "side": ((c.x + R * 0.55, c.y - R * 0.95, lo.z + H * 0.75), (c.x, c.y, lo.z + H * 0.45), 45, (1400, 1000)),
    "face": ((c.x + R * 0.05, c.y - R * 0.5, hi.z + R * 0.62), (c.x, c.y - R * 0.02, hi.z), 45, (1400, 1000)),
    "front": ((c.x, c.y - R * 1.9, c.z + H * 0.08), (c.x, c.y, c.z), 50, (1400, 1000)),     # straight on: proves front lettering reads
    "top": ((c.x + R * 0.02, c.y - R * 0.3, hi.z + R * 1.45), (c.x, c.y, hi.z), 45, (1400, 1000)),
    "close": ((c.x + R * 0.45, c.y - R * 0.75, hi.z + R * 0.32), (c.x + R * 0.1, c.y - R * 0.1, hi.z - H * 0.08), 50, (1400, 1000)),
    "low": ((c.x - R * 0.8, c.y - R * 1.5, lo.z + H * 0.5), c, 45, (1400, 1000)),
    "back": ((c.x - R * 1.25, c.y + R * 2.1, c.z + R * 0.9), c, 45, (1400, 1000)),
}
os.makedirs(f"{D}/renders", exist_ok=True)
for n in shots:
    loc, tgt, fl, res = SH[n]
    cam.location = loc
    cam.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd.lens = fl
    cd.clip_start = 0.01
    sc.render.resolution_x, sc.render.resolution_y = int(res[0] * scale), int(res[1] * scale)
    sc.render.filepath = f"{D}/renders/{n}.png"
    bpy.ops.render.render(write_still=True)
    print("RENDER", sc.render.filepath)
