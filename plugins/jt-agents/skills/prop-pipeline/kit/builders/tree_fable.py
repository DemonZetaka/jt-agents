"""SM_Tree_01_FableAncient - the Fable Tree, rebuilt to Rydia's prop-pipeline standards.

An ancient fantasy tree from JT's marker drawing: a wide coral-to-orchid trunk wound with a soft, slightly
irregular drill-bit spiral, teal light running in the floors of the bark grooves, flared roots, limbs held
close, and a lime / emerald / teal crown.

What this builder does, in order:
    1. textures  - leaf atlas and canopy-core sheet painted with texkit (height -> normal/AO, never colour)
    2. trunk     - dense sculpt (~580k faces): tubes -> voxel remesh -> randomized spiral -> age story
                   (grey weathering, ground-contact earth and moss, a snapped limb with rot at the break)
    3. bake      - ~20k-tri game trunk in two 4K texture sets (lower trunk + roots / upper trunk + limbs),
                   colour, roughness, emission, normal and AO baked from the sculpt; dirt added in the joints
    4. foliage   - real two-sided leaf geometry on twig sprays (no alpha), soft bent normals, a textured
                   opaque canopy core between the clusters; separate foliage per LOD (decimation ruins leaves)
    5. finish    - LOD0/1/2, UCX boxes, .blend, Unity FBX, unity_manifest.json, repacked textures, README

usage:   RYDIA_KIT=<kit> <venv python> tree_fable.py
         NOTEX=1 ... tree_fable.py          # geometry only: coarse sculpt, no painting or baking
then:    SPP=24 <venv python> <kit>/render.py SM_Tree_01_FableAncient hero side back low
"""
import sys, os, math, random, json, shutil, time
import numpy as np
from PIL import Image

sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from lib import meshkit as mk, texkit as tk, pipeline as pl
import bpy, bmesh
from mathutils import Vector, Matrix, noise

# ---------------------------------------------------------------------------------------------------
# Names, switches and adjustable values
# ---------------------------------------------------------------------------------------------------
ASSET = "SM_Tree_01_FableAncient"
SEED = 7                                   # every random choice hangs off this
TEX = os.environ.get("NOTEX") != "1"       # NOTEX=1 -> mesh only, reuse textures already on disk
BAKE = int(os.environ.get("BAKERES", "4096"))
VOXEL = float(os.environ.get("VOXEL", "0.014" if TEX else "0.03"))   # sculpt resolution (m)

TRUNK_TRIS = (20000, 8000, 2500)           # game trunk per LOD
CORE_TRIS = (3200, 1200, 500)              # opaque canopy core per LOD
SPLIT_Z = 2.6                              # bark texture sets: below = Lower (roots + trunk), above = Upper
BARK_GLOW = 1.2                            # emission strength of the bark veins (Unity HDR intensity)
LEAF_GLOW = 0.6                            # emission strength of the gold leaf veins
LEAF_LEN = 0.42                            # LOD0 leaf length (m); a large-leaved fantasy tree
DETAIL_TILE = 0.35                         # metres covered by one repeat of the bark detail normal

# Foliage per LOD: (sprays, leaves per spray range, leaf scale, stations along the leaf, twigs?)
FOLIAGE = [(520, (6, 9), 1.00, 2, True),
           (200, (5, 7), 1.50, 1, True),
           (80, (4, 5), 2.40, 0, False)]

BARK_LO, BARK_HI, LEAF, CORE = 0, 1, 2, 3  # material slots, in the order handed to finish

CANOPY_C = Vector((0, 0, 6.2))             # crown centre and radii (ellipsoid used for soft normals)
CANOPY_R = Vector((4.6, 3.2, 2.4))


def log(*a):
    print("[tree]", *a, flush=True)


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))      # sRGB 0..1 (texkit's colour space)


def lin(c):
    """sRGB 0..1 -> linear, for Blender colour sockets."""
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def apply_mods(ob):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    for m in list(ob.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)


def vnoise(co, scale, offset=(0, 0, 0)):
    off = Vector(offset)
    return np.array([noise.noise(Vector(c) * scale + off) for c in co], np.float32)


def co_nrm(me):
    n = len(me.vertices)
    co = np.empty(n * 3, np.float32); me.vertices.foreach_get("co", co)
    nr = np.empty(n * 3, np.float32); me.vertices.foreach_get("normal", nr)
    return co.reshape(-1, 3), nr.reshape(-1, 3)


def tri_total(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ===================================================================================================
# 1. Textures (painted; normals and AO always come from the painted height, never from colour)
# ===================================================================================================
LEAF_TEX = 2048
CELL_W, CELL_H = 1024, 960                 # 2 x 2 leaf cells ...
TWIG_Y0 = 2 * CELL_H                       # ... and a 128 px twig-bark strip along the bottom (rows 1920-2047)
LEAF_PALETTES = [                          # (base, tip, edge, vein glow)
    ("#5fae34", "#a4dc58", "#3c7d26", (1.0, 0.78, 0.30)),    # lime
    ("#1f8a68", "#4fcfae", "#14624c", (0.55, 1.0, 0.85)),    # emerald-teal
    ("#93c93e", "#c7ef6a", "#b8458f", (1.0, 0.55, 0.85)),    # chartreuse, magenta-blushed rim
    ("#2a9d88", "#62c9a8", "#d7a43a", (1.0, 0.80, 0.35)),    # teal, gold rim
]


def leaf_width(t):
    """Half-width profile of a leaf, 0 at base and tip. Shared by the mesh and the texture so edges line up."""
    t = np.clip(t, 0.0, 1.0)
    return np.clip(np.sin(np.pi * t), 0, 1) ** 0.75 * (1 - 0.25 * t)   # clip: float32 sin(pi) can dip below 0


def leaf_uv(cell, side, t):
    """side in -1..1 (fraction of the half-width at the widest point), t 0..1 base->tip -> atlas UV."""
    cx, cy = cell % 2, cell // 2
    u = (cx * CELL_W + CELL_W * (0.5 + 0.46 * side)) / LEAF_TEX
    vpix = cy * CELL_H + CELL_H * (0.96 - 0.92 * t)                    # image row (top = 0)
    return u, 1.0 - vpix / LEAF_TEX


def paint_leaf_atlas(texdir):
    c = tk.Canvas(LEAF_TEX, LEAF_TEX, base=(0.3, 0.5, 0.25), rough=0.6)
    c.e = np.zeros((LEAF_TEX, LEAF_TEX, 3), np.float32)
    yy, xx = np.mgrid[0:CELL_H, 0:CELL_W].astype(np.float32)
    side = (xx / CELL_W - 0.5) / 0.46                                   # -1..1 across the widest point
    t = (0.96 - yy / CELL_H) / 0.92                                     # 0 base .. 1 tip
    w = leaf_width(t)
    inside = np.clip((w - np.abs(side)) * 40 + 0.5, 0, 1)              # soft leaf outline (used for edge shading)
    edge = 1 - np.clip((w - np.abs(side)) / 0.18, 0, 1)                # 1 at the rim
    for cell, (base, tip, rim, glow) in enumerate(LEAF_PALETTES):
        rng = np.random.default_rng(SEED + cell)
        x0, y0 = (cell % 2) * CELL_W, (cell // 2) * CELL_H
        a = np.zeros((CELL_H, CELL_W, 3), np.float32)
        tt = np.clip(t, 0, 1)[..., None]
        a[:] = np.array(hexc(base)) * (1 - tt) + np.array(hexc(tip)) * tt
        mot = tk.fbm((CELL_H, CELL_W), 6, 1.6, SEED + 20 + cell)
        a *= (0.86 + 0.24 * mot)[..., None]
        a = a * (1 - edge[..., None] * 0.55) + np.array(hexc(rim)) * edge[..., None] * 0.55
        # veins: midrib + 7 pairs of side veins sweeping toward the tip
        mid = np.clip(1 - np.abs(side * 0.46 * CELL_W) / 5.0, 0, 1) * (t > 0) * (t < 0.97)
        sv = np.zeros_like(mid)
        for k in range(7):
            tk0 = 0.12 + k * 0.115
            for s in (-1, 1):
                # line from (side 0, t=tk0) toward the rim at ~40 degrees in pixel space
                px0, py0 = CELL_W * 0.5, CELL_H * (0.96 - 0.92 * tk0)
                dx, dy = s * math.cos(math.radians(40)), -math.sin(math.radians(40))
                rx, ry = xx - px0, yy - py0
                along = rx * dx + ry * dy
                dist = np.abs(rx * dy - ry * dx)
                L = CELL_W * 0.46 * float(leaf_width(tk0)) * 1.25
                sv = np.maximum(sv, np.clip(1 - dist / 2.6, 0, 1) * (along > 0) * (along < L) * np.clip(1 - along / L, 0, 1) ** 0.5)   # clip before the power: NaN otherwise
        veins = np.maximum(mid, sv * 0.8)
        a = a * (1 - veins[..., None] * 0.35)
        a = np.clip(a * (0.92 + 0.08 * rng.random()), 0, 1)
        # height: soft bulges between veins, raised midrib, edges falling away
        ht = (1 - edge) * 0.6 + mot * 0.25 - sv * 0.35 + mid * 0.5
        c.a[y0:y0 + CELL_H, x0:x0 + CELL_W] = a
        c.ht[y0:y0 + CELL_H, x0:x0 + CELL_W] = ht * inside
        c.r[y0:y0 + CELL_H, x0:x0 + CELL_W] = 0.62 + 0.1 * veins       # high-ish: a cluster must not flash
        c.e[y0:y0 + CELL_H, x0:x0 + CELL_W] = np.array(glow) * (mid * 0.9 + sv * 0.35)[..., None]
    # twig strip: plum-brown bark running along u
    sh = LEAF_TEX - TWIG_Y0
    f = tk.fbm((sh, LEAF_TEX), 4, 1.5, SEED + 40, aniso=(1, 10))
    c.a[TWIG_Y0:] = np.array(hexc("#6e3d4a")) * (0.7 + 0.5 * f)[..., None]
    c.ht[TWIG_Y0:] = f * 0.8
    c.r[TWIG_Y0:] = 0.8
    c.save(texdir, f"{ASSET}_Leaf", nstrength=5.0, ao_strength=0.5, wrap=False)


def paint_core_sheet(texdir):
    """Tiling 'deep foliage' for the opaque core: hundreds of overlapping leaves, darker the deeper they sit.
    Painted on a torus (wrapped indices) so it tiles; one repeat = 1 m on the core mesh."""
    S = 2048
    c = tk.Canvas(S, S, base=hexc("#0f3326"), rough=0.75)
    rng = np.random.default_rng(SEED + 50)
    cols = [hexc(h) for h in ("#2f7a3c", "#3f9a4a", "#1f7a60", "#58b04a", "#2a8f78", "#6cbc56")]
    n = 420
    for i in range(n):
        depth = i / n                                                  # later = nearer the surface = lighter
        L = rng.uniform(150, 260); W = L * rng.uniform(0.28, 0.36)
        cx, cy, ang = rng.uniform(0, S), rng.uniform(0, S), rng.uniform(0, 2 * np.pi)
        R = int(L) + 4
        ys = (np.arange(int(cy) - R, int(cy) + R)) % S
        xs = (np.arange(int(cx) - R, int(cx) + R)) % S
        gy, gx = np.mgrid[-R:R, -R:R].astype(np.float32)
        gx += int(cx) - cx; gy += int(cy) - cy
        u = gx * math.cos(ang) + gy * math.sin(ang)
        v = -gx * math.sin(ang) + gy * math.cos(ang)
        t = u / L
        w = W * leaf_width(t)
        m = np.clip((w - np.abs(v)) * 0.8, 0, 1) * (u > 0) * (u < L)
        if not m.any():
            continue
        col_ = np.array(cols[rng.integers(len(cols))]) * (0.35 + 0.65 * depth) * rng.uniform(0.85, 1.1)
        bulge = np.clip((w - np.abs(v)) / max(W, 1), 0, 1) ** 0.5
        mid = np.clip(1 - np.abs(v) / 2.0, 0, 1) * m
        ix = np.ix_(ys, xs)
        c.a[ix] = c.a[ix] * (1 - m[..., None]) + (col_ * (1 - 0.3 * mid[..., None])) * m[..., None]
        c.ht[ix] = c.ht[ix] * (1 - m) + (depth * 1.5 + bulge * 0.6) * m
    c.save(texdir, f"{ASSET}_CanopyCore", nstrength=3.0, ao_strength=1.0, wrap=True)


# ===================================================================================================
# 2. Trunk sculpt (high poly bake source)
# ===================================================================================================
def catmull(points, radii, step=0.06):
    P = [Vector(p) for p in points]
    P = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    R = [radii[0]] + list(radii) + [radii[-1]]
    out_p, out_r = [], []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        n = max(2, int((p2 - p1).length / step))
        for k in range(n):
            t = k / n
            out_p.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
            out_r.append(R[i] + (R[i + 1] - R[i]) * (t * t * (3 - 2 * t)))
    out_p.append(P[-2]); out_r.append(R[-2])
    return out_p, out_r


def sweep_tube(bm, points, radii, segs=24, wobble=0.0):
    """Ring swept along a Catmull-Rom curve with parallel-transport frames (no flips)."""
    pts, rad = catmull(points, radii)
    rings = []
    tan = (pts[1] - pts[0]).normalized()
    nrm = tan.cross(Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))).normalized()
    for i, p in enumerate(pts):
        t_new = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        axis = tan.cross(t_new)
        if axis.length > 1e-6:
            nrm = (Matrix.Rotation(tan.angle(t_new), 3, axis.normalized()) @ nrm).normalized()
        tan = t_new
        b = tan.cross(nrm).normalized()
        ring = []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            r = rad[i] * (1 + wobble * noise.noise(Vector((math.cos(a) * 2, math.sin(a) * 2, i * 0.15))))
            ring.append(bm.verts.new(p + (nrm * math.cos(a) + b * math.sin(a)) * r))
        rings.append(ring)
    for a, b in zip(rings, rings[1:]):
        for s in range(segs):
            bm.faces.new((a[s], a[(s + 1) % segs], b[(s + 1) % segs], b[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def build_trunk_high():
    """The approved silhouette (wide trunk, close limbs) plus one snapped limb. Returns (object, break point)."""
    random.seed(SEED)
    bm = bmesh.new()
    trunk = [(0, 0, -0.6), (0.02, 0, 0.3), (-0.05, 0.02, 1.3), (0.0, 0.0, 2.3), (0.06, -0.03, 3.1), (0.0, 0.0, 3.8)]
    sweep_tube(bm, trunk, [1.75, 1.35, 0.98, 0.88, 0.95, 1.02], segs=56, wobble=0.10)
    for i in range(9):                                                 # roots dive below z = 0, cut later
        a = i / 9 * 2 * math.pi + random.uniform(-0.25, 0.25)
        d = Vector((math.cos(a), math.sin(a), 0))
        L = random.uniform(2.3, 3.1)
        pts = [Vector((0, 0, 0.95)), d * 1.15 + Vector((0, 0, 0.42)), d * L * 0.6 + Vector((0, 0, 0.14)),
               d * L + Vector((0, 0, -0.32))]
        pts[2] += Vector((random.uniform(-.2, .2), random.uniform(-.2, .2), 0))
        sweep_tube(bm, pts, [0.6, 0.48, 0.3, 0.2], segs=24, wobble=0.15)        # still broad where z = 0 cuts it
    limbs = []
    for i in range(8):
        a = i / 8 * 2 * math.pi + random.uniform(-0.3, 0.3)
        d = Vector((math.cos(a) * 1.1, math.sin(a) * 0.8, 0))
        h = random.uniform(3.1, 3.7); L = random.uniform(1.9, 2.8); rise = random.uniform(1.1, 1.8)
        pts = [Vector((0, 0, h - 0.4)), d * 0.75 + Vector((0, 0, h + 0.35)),
               d * L * 0.45 + Vector((0, 0, h + rise * 0.8)), d * L * 0.8 + Vector((0, 0, h + rise * 1.15)),
               d * L + Vector((0, 0, h + rise * 1.3 + random.uniform(-.2, .3)))]
        sweep_tube(bm, pts, [0.5, 0.38, 0.24, 0.12, 0.05], segs=28, wobble=0.12)
        limbs.append(pts)
    for pts in limbs:
        for _ in range(2):
            base = pts[2].lerp(pts[3], random.uniform(0.0, 0.6))
            out_d = (pts[3] - pts[2]).normalized()
            side = out_d.cross(Vector((0, 0, 1))).normalized() * random.choice([-1, 1])
            tip = base + out_d * random.uniform(0.3, 0.7) + side * random.uniform(0.3, 0.7) + Vector((0, 0, random.uniform(0.9, 1.6)))
            sweep_tube(bm, [base, base.lerp(tip, 0.5) + Vector((0, 0, 0.15)), tip], [0.13, 0.08, 0.03], segs=16)
    # Story: a limb on the viewer's side (-Y) snapped off in a storm long ago. It leaves a thick stub with a
    # splintered end and rot around the break, at a height the player can see.
    front = min(limbs, key=lambda p: (p[1] - Vector((0, 0, p[1].z))).normalized().y)
    s0 = front[1].lerp(front[2], 0.35)
    sdir = ((front[2] - front[1]).normalized() + Vector((0, -0.6, -0.2))).normalized()
    s_end = s0 + sdir * 0.75
    sweep_tube(bm, [s0 - sdir * 0.2, s0 + sdir * 0.4, s_end], [0.2, 0.17, 0.15], segs=20, wobble=0.1)
    ob = bpy.data.objects.new("trunk_high", bpy.data.meshes.new("trunk_high"))
    bm.to_mesh(ob.data); bm.free()
    bpy.context.scene.collection.objects.link(ob)
    rm = ob.modifiers.new("Remesh", "REMESH"); rm.mode = "VOXEL"; rm.voxel_size = VOXEL
    sm = ob.modifiers.new("Smooth", "SMOOTH"); sm.factor = 0.6; sm.iterations = 8 if TEX else 3
    apply_mods(ob)
    sculpt_surface(ob, s_end, sdir)
    # Ground line: cut everything below z = 0 so the tree stands on the floor; roots enter the ground there.
    bm = bmesh.new(); bm.from_mesh(ob.data)
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                           plane_co=(0, 0, 0), plane_no=(0, 0, 1), clear_inner=True)
    bm.to_mesh(ob.data); bm.free()
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob, s_end


def sculpt_surface(ob, s_end, sdir):
    """Randomized drill-bit spiral, splinters at the break, and the attributes the bake material reads."""
    me = ob.data
    co, nr = co_nrm(me)
    x, y, z = co[:, 0], co[:, 1], co[:, 2]
    theta = np.arctan2(y, x)
    zdrift = np.array([noise.noise(Vector((0.0, 3.3, zz * 0.45))) for zz in z], np.float32) * 1.4  # pitch drifts
    local = vnoise(co, 0.8, (3, 1, 7)) * 1.3                                                      # flutes wander
    phase = 6.5 * z + zdrift
    twist = theta * 7 + phase + local + 0.9 * np.sin(theta * 3 + 1.7)                              # uneven spacing
    amp = 0.75 + 0.5 * vnoise(co, 0.7, (9, 4, 2))
    ridge = (0.5 + 0.5 * np.sin(twist)) ** 1.4
    trunk_w = np.clip(1.9 - z * 0.25, 0.35, 1.0)
    disp = (0.04 * ridge * amp + 0.008 * vnoise(co, 7.0, (11, 2, 5)) + 0.012 * np.clip(vnoise(co, 1.6, (5, 5, 5)), 0, 1)) * trunk_w - 0.02
    # the break: splinters pushed out along the stub axis near its end, a few long, most short
    e = np.array(s_end, np.float32); sd = np.array(sdir, np.float32)
    rel = co - e
    along = rel @ sd
    radial = np.linalg.norm(rel - along[:, None] * sd, axis=1)
    near_end = np.clip(1 - np.abs(along) / 0.12, 0, 1) * (radial < 0.3)
    spl = np.clip(vnoise(co * np.array([1, 1, 1], np.float32), 14.0, (1, 2, 3)) * 1.8, -0.5, 1) * 0.12
    move = nr * disp[:, None] + sd[None, :] * (near_end * spl)[:, None]
    me.vertices.foreach_set("co", (co + move).ravel())
    me.update()
    groove = ridge / np.maximum(amp, 0.3)
    valley = np.clip(1 - groove / 0.35, 0, 1) * trunk_w
    gate = np.clip(vnoise(co, 2.4, (2, 8, 4)) * 4.0 - 0.35, 0, 1)
    vein = np.clip(1 - groove / 0.012, 0, 1) ** 1.5 * gate * trunk_w
    rot = np.clip(1 - np.linalg.norm(rel, axis=1) / 0.45, 0, 1) ** 0.8                           # rot around the break
    ang = phase / 7.0
    r = np.sqrt(x * x + y * y)
    fib = np.stack([r * np.cos(theta + ang), r * np.sin(theta + ang), z], -1)                      # space unwound along the helix
    for nm, arr in (("valley", valley), ("vein", vein * (1 - rot)), ("rot", rot)):
        a = me.attributes.new(nm, "FLOAT", "POINT"); a.data.foreach_set("value", arr.astype(np.float32))
    a = me.attributes.new("fiber", "FLOAT_VECTOR", "POINT"); a.data.foreach_set("vector", fib.astype(np.float32).ravel())


def bark_bake_material():
    """Procedural bark on the sculpt. Returns (material, sockets) - colour, roughness and emission are baked
    through an Emission shader one at a time; the BSDF (with bump) is used for the normal bake."""
    m = bpy.data.materials.new("bake_bark")
    m.use_nodes = True
    nt = m.node_tree; N, L = nt.nodes, nt.links
    for n in list(N):
        N.remove(n)
    out = N.new("ShaderNodeOutputMaterial")

    def attr(name):
        a = N.new("ShaderNodeAttribute"); a.attribute_name = name; return a

    def ramp(sock, stops):
        r = N.new("ShaderNodeValToRGB")
        els = r.color_ramp.elements
        while len(els) < len(stops):
            els.new(0.5)
        for el, (p, c) in zip(els, stops):
            el.position = p; el.color = (*c, 1)
        L.new(sock, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(fac, a, b, blend="MIX"):
        x = N.new("ShaderNodeMix"); x.data_type = "RGBA"; x.blend_type = blend
        for sock, idx in ((fac, 0), (a, 6), (b, 7)):
            if isinstance(sock, (float, int)):
                x.inputs[idx].default_value = sock
            elif isinstance(sock, tuple):
                x.inputs[idx].default_value = (*sock, 1)
            else:
                L.new(sock, x.inputs[idx])
        return x.outputs[2]

    def math_(op, a, b=None, clamp=False):
        x = N.new("ShaderNodeMath"); x.operation = op; x.use_clamp = clamp
        for sock, idx in ((a, 0), (b, 1)):
            if sock is None:
                continue
            if isinstance(sock, (float, int)):
                x.inputs[idx].default_value = sock
            else:
                L.new(sock, x.inputs[idx])
        return x.outputs[0]

    def mrange(sock, a, b, c=0.0, d=1.0):
        x = N.new("ShaderNodeMapRange")
        x.inputs["From Min"].default_value = a; x.inputs["From Max"].default_value = b
        x.inputs["To Min"].default_value = c; x.inputs["To Max"].default_value = d
        L.new(sock, x.inputs["Value"]); return x.outputs["Result"]

    def noise_tex(vec, scale, detail=8, rough=0.55, dist=0.0, mscale=None):
        if mscale:
            mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = mscale
            L.new(vec, mp.inputs["Vector"]); vec = mp.outputs["Vector"]
        t = N.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value = scale
        t.inputs["Detail"].default_value = detail; t.inputs["Roughness"].default_value = rough
        t.inputs["Distortion"].default_value = dist
        L.new(vec, t.inputs["Vector"]); return t.outputs["Fac"]

    def edge_dist(vec, scale, mscale, rnd=0.9):
        mp = N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value = mscale
        L.new(vec, mp.inputs["Vector"])
        v = N.new("ShaderNodeTexVoronoi"); v.feature = "DISTANCE_TO_EDGE"
        v.inputs["Scale"].default_value = scale; v.inputs["Randomness"].default_value = rnd
        L.new(mp.outputs["Vector"], v.inputs["Vector"]); return v.outputs["Distance"]

    fib = attr("fiber").outputs["Vector"]
    valley = attr("valley").outputs["Fac"]
    vein = attr("vein").outputs["Fac"]
    rot = attr("rot").outputs["Fac"]
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ"); L.new(tc.outputs["Object"], sep.inputs["Vector"])
    geo = N.new("ShaderNodeNewGeometry")
    sepn = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Normal"], sepn.inputs["Vector"])
    zpos, nz = sep.outputs["Z"], sepn.outputs["Z"]

    fibres = noise_tex(fib, 4.0, 15, 0.62, 0.5, (3.5, 3.5, 0.55))                  # fibres along the helix
    crack = mrange(edge_dist(fib, 3.2, (3.0, 3.0, 0.22)), 0.0, 0.022, 1.0, 0.0)   # long bark plates, fine cracks
    # deep checks: a few long splits, mostly on the lower trunk where the tree is oldest
    checks = mrange(edge_dist(fib, 1.6, (2.2, 2.2, 0.12), 1.0), 0.0, 0.012, 1.0, 0.0)
    low = mrange(zpos, 2.2, 0.4)                                                   # 1 near the ground, 0 above 2.2 m
    checks = math_("MULTIPLY", checks, low)
    # colour by height: coral roots -> hot pink -> orchid limbs
    hcol = ramp(mrange(zpos, -0.2, 6.5), [(0.0, lin(hexc("#c9503f"))), (0.35, lin(hexc("#e2706e"))),
                                          (0.7, lin(hexc("#d24f96"))), (1.0, lin(hexc("#9a45c4")))])
    fcol = ramp(fibres, [(0.3, (0.62, 0.42, 0.5)), (0.5, (1, 1, 1)), (0.72, (1.08, 1.0, 0.98))])
    c = mix(0.9, hcol, fcol, "MULTIPLY")
    c = mix(math_("MULTIPLY", crack, 0.5), c, lin(hexc("#3a1032")))
    c = mix(math_("MULTIPLY", checks, 0.9), c, lin(hexc("#241020")))
    c = mix(math_("MULTIPLY", valley, 0.6), c, lin(hexc("#3d0d3c")))              # grooves carry the spiral
    # AGE 1 - grey weathering where rain and sun hit: upward-facing ridges, in broad soft patches
    up = mrange(nz, 0.15, 0.85)
    patch = mrange(noise_tex(tc.outputs["Object"], 1.1, 4), 0.42, 0.62)
    ridge = math_("SUBTRACT", 1.0, valley, clamp=True)
    weather = math_("MULTIPLY", math_("MULTIPLY", up, patch), math_("MULTIPLY", ridge, 0.45))
    c = mix(weather, c, lin(hexc("#a3929c")))
    # AGE 2 - ground contact: earth splash and moss on the root tops in the first half-metre
    gnd = mrange(zpos, 0.7, 0.0)
    c = mix(math_("MULTIPLY", gnd, 0.75), c, lin(hexc("#4a3229")))
    moss_n = mrange(noise_tex(tc.outputs["Object"], 3.5, 6), 0.58, 0.68)
    moss = math_("MULTIPLY", math_("MULTIPLY", moss_n, mrange(nz, 0.2, 0.7)), mrange(zpos, 0.45, 0.05))
    c = mix(math_("MULTIPLY", moss, 0.7), c, lin(hexc("#45592c")))
    # AGE 3 - rot around the snapped limb: dark, crumbly, rough
    c = mix(rot, c, lin(hexc("#2b1a14")))
    color = c
    # roughness: plates 0.6, cracks 0.88, groove floors glossier (sap), weathering/moss/rot dry and rough
    r = mrange(crack, 0.0, 1.0, 0.6, 0.88)
    r = math_("ADD", r, math_("MULTIPLY", valley, -0.25))
    r = math_("ADD", r, math_("MULTIPLY", math_("MAXIMUM", weather, math_("MAXIMUM", moss, rot)), 0.25), clamp=True)
    rough = r
    # glow: the vein core plus fine tributaries inside the grooves; none in moss or rot
    trib = mrange(edge_dist(fib, 5.0, (4.0, 4.0, 1.2), 1.0), 0.0, 0.012, 1.0, 0.0)
    g = math_("MAXIMUM", vein, math_("MULTIPLY", math_("MULTIPLY", trib, valley), 0.85), clamp=True)
    g = math_("MULTIPLY", g, math_("SUBTRACT", 1.0, math_("MAXIMUM", moss, rot), clamp=True))
    emis = mix(g, (0, 0, 0), lin(hexc("#12d6c0")))
    bsdf = N.new("ShaderNodeBsdfPrincipled")
    L.new(color, bsdf.inputs["Base Color"]); L.new(rough, bsdf.inputs["Roughness"])
    h = math_("ADD", math_("MULTIPLY", crack, -0.6), fibres)
    h = math_("ADD", h, math_("MULTIPLY", checks, -1.2))
    h = math_("ADD", h, math_("MULTIPLY", rot, mrange(noise_tex(tc.outputs["Object"], 18, 4), 0.3, 0.7, -0.6, 0.6)))
    bump = N.new("ShaderNodeBump"); bump.inputs["Strength"].default_value = 0.55; bump.inputs["Distance"].default_value = 0.02
    L.new(h, bump.inputs["Height"]); L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    L.new(bsdf.outputs[0], out.inputs["Surface"])
    em = N.new("ShaderNodeEmission")
    return m, {"out": out, "bsdf": bsdf, "emit": em, "color": color, "rough": rough, "emis": emis}


# ===================================================================================================
# 3. Game trunk: decimate, unwrap per texture set, bake
# ===================================================================================================
def decimate_copy(src, name, tris):
    me = src.data.copy(); me.name = name
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    d = ob.modifiers.new("Dec", "DECIMATE"); d.ratio = min(1.0, tris / max(tri_total(src), 1))
    d.use_collapse_triangulate = True
    apply_mods(ob)
    for nm in ("valley", "vein", "rot", "fiber"):
        if nm in ob.data.attributes:
            ob.data.attributes.remove(ob.data.attributes[nm])
    return ob


def split_by_z(ob, z):
    """Return (lower, upper) objects: faces whose centre is below z, and the rest."""
    halves = []
    for keep_low in (True, False):
        me = ob.data.copy()
        bm = bmesh.new(); bm.from_mesh(me)
        dead = [f for f in bm.faces if (f.calc_center_median().z < z) != keep_low]
        bmesh.ops.delete(bm, geom=dead, context="FACES")
        bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(ob.name + ("_lo" if keep_low else "_hi"), me)
        bpy.context.scene.collection.objects.link(o)
        halves.append(o)
    return halves


def smart_uv(ob):
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.003, area_weight=0.0)
    bpy.ops.uv.select_all(action="SELECT")
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003, shape_method="CONCAVE")   # tighter than smart_project's own pack
    bpy.ops.object.mode_set(mode="OBJECT")


def metres_per_uv(ob):
    """sqrt(surface area / UV area): how many metres one UV unit spans (for texel density and detail tiling)."""
    me = ob.data
    uv = me.uv_layers.active.data
    A = U = 0.0
    for p in me.polygons:
        A += p.area
        idx = list(p.loop_indices)
        pts = [uv[i].uv for i in idx]
        for k in range(1, len(pts) - 1):
            a, b, c = pts[0], pts[k], pts[k + 1]
            U += abs((b.x - a.x) * (c.y - a.y) - (c.x - a.x) * (b.y - a.y)) / 2
    return math.sqrt(A / max(U, 1e-9))


def bake_set(high, low, mat, S, texdir, prefix):
    """Bake colour, roughness, emission (via Emission), normal and AO from the sculpt onto `low`.
    Colour/rough/emission/normal at 1 sample (procedural, nothing to denoise); AO at 16."""
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"
    sc.render.bake.margin = 16; sc.render.bake.use_clear = True
    nt = mat.node_tree
    lm = bpy.data.materials.new("bake_target"); lm.use_nodes = True
    node = lm.node_tree.nodes.new("ShaderNodeTexImage"); lm.node_tree.nodes.active = node
    low.data.materials.clear(); low.data.materials.append(lm)
    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True); low.select_set(True); bpy.context.view_layer.objects.active = low
    res = {}

    def bake(name, btype, sock=None, samples=1, noncolor=True):
        img = bpy.data.images.new("bk_" + name, BAKE, BAKE, alpha=False)
        img.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
        node.image = img
        for l_ in list(S["out"].inputs["Surface"].links):
            nt.links.remove(l_)
        if btype == "EMIT":
            for l_ in list(S["emit"].inputs["Color"].links):
                nt.links.remove(l_)
            nt.links.new(sock, S["emit"].inputs["Color"])
            nt.links.new(S["emit"].outputs[0], S["out"].inputs["Surface"])
        else:
            nt.links.new(S["bsdf"].outputs[0], S["out"].inputs["Surface"])
        sc.cycles.samples = samples
        t0 = time.time()
        kw = dict(type=btype, use_selected_to_active=True, cage_extrusion=0.06, max_ray_distance=0.16, margin=16)
        if btype == "NORMAL":
            kw.update(normal_space="TANGENT", normal_r="POS_X", normal_g="POS_Y", normal_b="POS_Z")   # OpenGL
        bpy.ops.object.bake(**kw)
        buf = np.empty(BAKE * BAKE * 4, np.float32); img.pixels.foreach_get(buf)
        res[name] = buf.reshape(BAKE, BAKE, 4)[::-1, :, :3].copy()                # row 0 = top
        bpy.data.images.remove(img)
        log(f"bake {prefix} {name}: {time.time() - t0:.0f}s")

    bake("color", "EMIT", S["color"], 1, noncolor=False)
    bake("rough", "EMIT", S["rough"], 1)
    bake("emis", "EMIT", S["emis"], 1, noncolor=False)
    bake("normal", "NORMAL")
    bake("ao", "AO", samples=16)
    ao = np.clip(res["ao"][..., 0] * 1.1, 0, 1)
    # AGE 4 - dirt settles in the joints: crotches, root junctions and deep grooves darken with grime
    grime = np.clip((0.8 - ao) / 0.55, 0, 1) ** 1.2 * 0.65
    bc = res["color"] * (1 - grime[..., None]) + np.array(hexc("#2e2026"))[None, None, :] * grime[..., None]
    rough = np.clip(res["rough"][..., 0] + grime * 0.15, 0, 1)
    os.makedirs(texdir, exist_ok=True)

    def save(arr, tag):
        Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(texdir, f"T_{prefix}_{tag}.png"))
    save(bc, "BC"); save(res["normal"], "N"); save(res["emis"], "E")
    save(np.dstack([ao, rough, np.zeros_like(ao)]), "ORM")
    bpy.data.materials.remove(lm)


# ===================================================================================================
# 4. Foliage: crown clusters, opaque textured core, leaf-geometry sprays
# ===================================================================================================
def crown_clusters():
    """The crown is many overlapping rounded clusters (metaball elements). Returns [(centre, radius)]."""
    rng = random.Random(SEED + 1)
    out = []
    while len(out) < 100:
        u = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.15, 1)))
        if u.length_squared > 1:
            continue
        out.append((Vector((u.x * 4.2, u.y * 2.6, 5.9 + u.z * 1.7)), rng.uniform(1.0, 1.55)))
    return out


def build_crown_blob(clusters):
    mb = bpy.data.metaballs.new("crown"); mb.resolution = 0.12; mb.render_resolution = 0.12; mb.threshold = 0.6
    ob = bpy.data.objects.new("crown", mb); bpy.context.scene.collection.objects.link(ob)
    for c, r in clusters:
        e = mb.elements.new(); e.co = c; e.radius = r; e.stiffness = 2.0
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    blob = bpy.context.view_layer.objects.active
    rm = blob.modifiers.new("R", "REMESH"); rm.mode = "VOXEL"; rm.voxel_size = 0.08
    apply_mods(blob)
    co, nr = co_nrm(blob.data)
    under = np.clip((5.1 - co[:, 2]) * 0.6, 0, 1)                                  # flatter underside
    d = (0.32 * vnoise(co, 0.9, (1, 9, 3)) + 0.14 * vnoise(co, 2.6, (7, 3, 1))) * (1 - 0.6 * under)
    blob.data.vertices.foreach_set("co", (co + nr * d[:, None]).ravel()); blob.data.update()
    return blob


def build_core(blob, tris, name):
    """Opaque core inside the leaves, pulled 10% toward the crown centre, box-projected tiling foliage texture."""
    ob = decimate_copy(blob, name, tris)
    co, _ = co_nrm(ob.data)
    c = np.array(CANOPY_C, np.float32)
    ob.data.vertices.foreach_set("co", (c + (co - c) * 0.9).ravel()); ob.data.update()
    bm = bmesh.new(); bm.from_mesh(ob.data)
    uvl = bm.loops.layers.uv.new("UVMap")
    for f in bm.faces:
        n = f.normal; ax = max(range(3), key=lambda i: abs(n[i]))
        for l_ in f.loops:
            p = l_.vert.co
            l_[uvl].uv = {0: (p.y, p.z), 1: (p.x, p.z), 2: (p.x, p.y)}[ax]       # 1 UV unit = 1 m = one tile
        f.material_index = CORE
        f.smooth = True
    bm.to_mesh(ob.data); bm.free()
    return ob


class Foliage:
    """Mesh accumulator with per-corner custom normals (MB has none)."""

    def __init__(self):
        self.v, self.f, self.uv, self.n, self.mat = [], [], [], [], []

    def face(self, pts, uvs, nrm, mat, want):
        """Add one face; flips winding so its geometric normal agrees with `want`."""
        a, b, c = pts[0], pts[1], pts[2]
        if (b - a).cross(c - a).dot(want) < 0:
            pts, uvs, nrm = pts[::-1], uvs[::-1], nrm[::-1]
        base = len(self.v)
        self.v.extend(pts); self.f.append(tuple(range(base, base + len(pts))))
        self.uv.append(uvs); self.n.extend(nrm); self.mat.append(mat)

    def to_object(self, name):
        me = bpy.data.meshes.new(name)
        me.from_pydata([tuple(p) for p in self.v], [], self.f)
        uvl = me.uv_layers.new(name="UVMap")
        li = 0
        for p, uv in zip(me.polygons, self.uv):
            for k in range(p.loop_total):
                uvl.data[li + k].uv = uv[k]
            li += p.loop_total
        for p, m in zip(me.polygons, self.mat):
            p.material_index = m; p.use_smooth = True
        me.update()
        me.normals_split_custom_set([tuple(n) for n in self.n])                 # one per loop, in face order
        ob = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(ob)
        return ob


def soft_normal(p, own, clusters_np, cl_c):
    """Cluster outward 60% / whole crown 25% / own 15% - one cluster lights as one soft volume."""
    q = np.array(p, np.float32)
    i = int(np.argmin(np.linalg.norm(clusters_np - q, axis=1)))
    cl = (p - cl_c[i]).normalized()
    cr = Vector(((p.x - CANOPY_C.x) / CANOPY_R.x ** 2, (p.y - CANOPY_C.y) / CANOPY_R.y ** 2,
                 (p.z - CANOPY_C.z) / CANOPY_R.z ** 2)).normalized()
    return (cl * 0.6 + cr * 0.25 + own * 0.15).normalized()


def add_leaf(F, base, axis, nrm, length, stations, cell, clusters_np, cl_c, rng):
    """One two-sided leaf: midrib fold, droop along the length, real outline. 8/6/2 tris per side by stations."""
    side = axis.cross(nrm).normalized()
    nrm = side.cross(axis).normalized()
    W = length * 0.36
    fold = rng.uniform(0.12, 0.3) * W                                   # edges lift above the midrib (V section)
    droop = rng.uniform(0.08, 0.2) * length

    def P(t, s):
        wt = float(leaf_width(t)) * W
        return base + axis * (length * t) + side * (s * wt) + nrm * (fold * abs(s) * float(leaf_width(t)) - droop * t * t)

    ts = {2: [1 / 3, 2 / 3], 1: [0.5], 0: [0.45]}[stations]
    tip, b0 = P(1.0, 0), base
    rows = [[P(t, -1), P(t, 0), P(t, 1)] for t in ts]
    uvr = [[leaf_uv(cell, -float(leaf_width(t)), t), leaf_uv(cell, 0, t), leaf_uv(cell, float(leaf_width(t)), t)] for t in ts]
    ub, ut = leaf_uv(cell, 0, 0.0), leaf_uv(cell, 0, 1.0)
    faces = []
    if stations == 0:
        L_, M_, R_ = rows[0]; uL, uM, uR = uvr[0]
        faces += [([b0, R_, tip, L_], [ub, uR, ut, uL])]
    else:
        L_, M_, R_ = rows[0]; uL, uM, uR = uvr[0]
        faces += [([b0, M_, L_], [ub, uM, uL]), ([b0, R_, M_], [ub, uR, uM])]
        for k in range(len(rows) - 1):
            (L0, M0, R0), (L1, M1, R1) = rows[k], rows[k + 1]
            (a0, m0, r0), (a1, m1, r1) = uvr[k], uvr[k + 1]
            faces += [([L0, M0, M1], [a0, m0, m1]), ([L0, M1, L1], [a0, m1, a1]),
                      ([M0, R0, R1], [m0, r0, r1]), ([M0, R1, M1], [m0, r1, m1])]
        L_, M_, R_ = rows[-1]; uL, uM, uR = uvr[-1]
        faces += [([L_, M_, tip], [uL, uM, ut]), ([M_, R_, tip], [uM, uR, ut])]
    off = nrm * 0.0015
    for pts, uvs in faces:
        ns = [soft_normal(p, nrm, clusters_np, cl_c) for p in pts]
        if len(pts) == 4:                                              # LOD2 diamond: split for exact counts
            F.face([pts[0], pts[1], pts[2]], [uvs[0], uvs[1], uvs[2]], [ns[0], ns[1], ns[2]], LEAF, nrm)
            F.face([pts[0], pts[2], pts[3]], [uvs[0], uvs[2], uvs[3]], [ns[0], ns[2], ns[3]], LEAF, nrm)
            F.face([p - off for p in (pts[0], pts[1], pts[2])], [uvs[0], uvs[1], uvs[2]], [ns[0], ns[1], ns[2]], LEAF, -nrm)
            F.face([p - off for p in (pts[0], pts[2], pts[3])], [uvs[0], uvs[2], uvs[3]], [ns[0], ns[2], ns[3]], LEAF, -nrm)
        else:
            F.face(pts, uvs, ns, LEAF, nrm)                                    # front
            F.face([p - off for p in pts], uvs, ns, LEAF, -nrm)               # back: same soft normals, so it
                                                                               # lights like the front from outside


def add_twig(F, pts, r0, r1, clusters_np, cl_c):
    """3-sided prism along a short polyline, UVs in the atlas's bark strip. 12 tris."""
    v0 = 1.0 - TWIG_Y0 / LEAF_TEX
    rings = []
    for i, p in enumerate(pts):
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        a = t.orthogonal().normalized(); b = t.cross(a)
        r = r0 + (r1 - r0) * i / (len(pts) - 1)
        rings.append([p + (a * math.cos(k * 2.094) + b * math.sin(k * 2.094)) * r for k in range(3)])
    for i in range(len(rings) - 1):
        for k in range(3):
            q = [rings[i][k], rings[i][(k + 1) % 3], rings[i + 1][(k + 1) % 3], rings[i + 1][k]]
            out_ = ((q[0] + q[1]) / 2 - pts[i]).normalized()
            uvs = [(i * 0.4, v0 * k / 3), (i * 0.4, v0 * (k + 1) / 3), ((i + 1) * 0.4, v0 * (k + 1) / 3), ((i + 1) * 0.4, v0 * k / 3)]
            uvs = [(u % 1.0, v) for u, v in uvs]
            ns = [((p - pts[min(i + (j >= 2), len(pts) - 1)]).normalized()) for j, p in enumerate(q)]
            F.face([q[0], q[1], q[2]], [uvs[0], uvs[1], uvs[2]], [ns[0], ns[1], ns[2]], LEAF, out_)
            F.face([q[0], q[2], q[3]], [uvs[0], uvs[2], uvs[3]], [ns[0], ns[2], ns[3]], LEAF, out_)


def sample_surface(ob, count, rng):
    me = ob.data
    me.calc_loop_triangles()
    v, _ = co_nrm(me)
    idx = np.empty(len(me.loop_triangles) * 3, np.int32); me.loop_triangles.foreach_get("vertices", idx)
    idx = idx.reshape(-1, 3)
    a, b, c = v[idx[:, 0]], v[idx[:, 1]], v[idx[:, 2]]
    cr = np.cross(b - a, c - a); area = np.linalg.norm(cr, axis=1)
    pick = rng.choice(len(idx), count, p=area / area.sum())
    r1, r2 = rng.random(count), rng.random(count); s = np.sqrt(r1)
    pts = a[pick] * (1 - s)[:, None] + b[pick] * (s * (1 - r2))[:, None] + c[pick] * (s * r2)[:, None]
    return pts, cr[pick] / np.maximum(area[pick][:, None], 1e-9)


def build_foliage(blob, clusters, lod):
    """Sprays of leaves on short twigs, rooted just inside the crown surface and reaching outward."""
    n_spray, per, scale, stations, twigs = FOLIAGE[lod]
    rng = np.random.default_rng(SEED + 100 + lod)
    prng = random.Random(SEED + 200 + lod)
    cl_c = [c for c, _ in clusters]
    clusters_np = np.array([tuple(c) for c in cl_c], np.float32)
    pts, nrms = sample_surface(blob, n_spray, rng)
    F = Foliage()
    cells = rng.choice(4, 100000, p=[0.34, 0.30, 0.18, 0.18])
    ci = 0
    leaves = 0
    for p, n in zip(pts, nrms):
        p, n = Vector(p), Vector(n)
        er = math.sqrt(((p.x - CANOPY_C.x) / 5.6) ** 2 + ((p.y - CANOPY_C.y) / 4.0) ** 2 + ((p.z - CANOPY_C.z) / 3.4) ** 2)
        rim = min(1.0, max(0.0, (er - 0.85) / 0.25))                   # smaller, sparser toward the rim
        hang = n.z < -0.45 and prng.random() < 0.35                    # a few sprays hang under the crown
        jit = Vector((prng.gauss(0, 0.35), prng.gauss(0, 0.35), prng.gauss(0, 0.2)))
        tang = n.orthogonal().normalized()
        tang.rotate(Matrix.Rotation(prng.uniform(0, 2 * math.pi), 3, n))
        if hang:
            d = (n * 0.4 + Vector((0, 0, -1.0)) + jit * 0.5).normalized()
        else:
            d = (tang + n * 0.45 + jit * 0.3).normalized()
        base = p - n * 0.18
        tl = LEAF_LEN * scale * prng.uniform(1.4, 2.0) * (1 - 0.25 * rim)
        tip = base + d * tl
        mid = base.lerp(tip, 0.5) + Vector((0, 0, -0.05 * tl))
        if twigs:
            add_twig(F, [base, mid, tip], 0.014 * scale ** 0.5, 0.005, clusters_np, cl_c)
        k_n = prng.randint(*per) - (1 if rim > 0.5 else 0)
        for k in range(k_n):
            t = 0.25 + 0.75 * k / max(k_n - 1, 1)
            at = base.lerp(tip, t) if t < 0.5 else mid.lerp(tip, (t - 0.5) * 2)
            s = 1 if k % 2 == 0 else -1
            sidev = d.cross(n)
            sidev = sidev.normalized() if sidev.length > 1e-3 else d.orthogonal().normalized()
            if k == k_n - 1:
                ax = d                                                 # terminal leaf continues the twig
            else:
                ax = (d * 0.55 + sidev * s * 0.8 + n * 0.1).normalized()
            ax.rotate(Matrix.Rotation(prng.uniform(-0.35, 0.35), 3, d))
            up_ = (n + Vector((prng.gauss(0, 0.25), prng.gauss(0, 0.25), prng.gauss(0, 0.25)))).normalized()
            ln = LEAF_LEN * scale * prng.uniform(0.8, 1.15) * (1 - 0.2 * rim)
            add_leaf(F, at, ax, up_, ln, stations, int(cells[ci]), clusters_np, cl_c, prng)
            ci += 1; leaves += 1
    ob = F.to_object(f"foliage_lod{lod}")
    log(f"foliage LOD{lod}: {leaves} leaves, {tri_total(ob)} tris")
    return ob


# ===================================================================================================
# 5. Finish: LOD objects, colliders, .blend, FBX, manifest, textures, README (pipeline.finish, multi-part)
# ===================================================================================================
def join(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name; ob.data.name = name
    return ob


def assign_slots(ob, materials):
    """Make the object's slots exactly `materials`, keeping each face's slot index."""
    me = ob.data
    idx = [p.material_index for p in me.polygons]
    me.materials.clear()
    for m in materials:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", idx)


def finish(lods, materials, colliders, desc, details):
    """Same outputs and settings as pipeline.finish, for an asset whose LODs are built part by part
    (decimating a leaf canopy destroys it, so pipeline.finish's make_lod cannot be used)."""
    d = pl.asset_dir(ASSET)
    for o in lods:
        assign_slots(o, materials)
    for i, (a, b) in enumerate(colliders):
        mk.ucx_box(f"UCX_{ASSET}_{i + 1:02d}", a, b)
    xs, ys, zs = [], [], []
    for v in lods[0].data.vertices:
        xs.append(v.co.x); ys.append(v.co.y); zs.append(v.co.z)
    lo, hi = Vector((min(xs), min(ys), min(zs))), Vector((max(xs), max(ys), max(zs)))
    tris = [pl.tri_count(o) for o in lods]
    stats = {"asset": ASSET, "tris": tris,
             "bounds": {"lo": list(lo), "hi": list(hi), "width": hi.x - lo.x, "depth": hi.y - lo.y, "height": hi.z - lo.z}}
    json.dump(stats, open(os.path.join(d, "stats.json"), "w"), indent=1)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(d, ASSET + ".blend"))
    pack = os.path.join(pl.PACKS, ASSET)
    if os.path.isdir(pack):
        shutil.rmtree(pack)
    os.makedirs(pack)
    for o in bpy.data.objects:
        o.select_set(o.type == "MESH")
    bpy.ops.export_scene.fbx(filepath=os.path.join(pack, ASSET + ".fbx"), use_selection=True, object_types={"MESH"},
                             apply_scale_options="FBX_SCALE_ALL", bake_space_transform=True, axis_forward="-Z", axis_up="Y",
                             mesh_smooth_type="OFF", use_tspace=True, use_mesh_modifiers=True, add_leaf_bones=False,
                             path_mode="STRIP", embed_textures=False, use_custom_props=False)
    man = pl.manifest_from_scene(ASSET)
    json.dump(man, open(os.path.join(pack, "unity_manifest.json"), "w"), indent=1)
    ntex = pl.repack_textures(os.path.join(d, "textures"), os.path.join(pack, "Textures"))
    if details and not all(os.path.exists(os.path.join(pl.DETAILS, f + ".png")) for f in details):
        import importlib.util
        spec = importlib.util.spec_from_file_location("rydia_details", os.path.join(pl.KIT, "details.py"))
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        mod.generate(pl.DETAILS)
    for f in details:
        src = os.path.join(pl.DETAILS, f + ".png")
        if os.path.exists(src):
            shutil.copy(src, os.path.join(pack, "Textures", f + ".png"))
    size = f"{hi.x - lo.x:.2f} W x {hi.y - lo.y:.2f} D x {hi.z - lo.z:.2f} H"
    extra = ("\n## Notes for this asset\n\n"
             "- **Normals: Import** on the model. The leaves carry soft custom normals (cluster 60% / crown 25% / own 15%).\n"
             "- Leaves are real two-sided geometry: no alpha, no special material settings.\n"
             "- Bark and leaf emission are the glowing veins; pair with Bloom in a post-processing Volume.\n"
             "- Colliders cover the trunk only, so the player can walk over the roots and under the crown.\n")
    open(os.path.join(pack, "README_Unity.md"), "w").write(
        pl.README.format(asset=ASSET, desc=desc, tris=" / ".join(str(t) for t in tris), size=size) + extra)
    log(f"DONE {ASSET}: tris {tris}, {len(man['materials'])} mats, {ntex} tex, {size}")
    return stats


# ===================================================================================================
if __name__ == "__main__":
    T0 = time.time()
    d = pl.asset_dir(ASSET)
    texdir = os.path.join(d, "textures")
    mk.clear_scene()
    if TEX:
        log("painting leaf atlas + canopy core"); paint_leaf_atlas(texdir); paint_core_sheet(texdir)

    log("trunk sculpt")
    high, s_end = build_trunk_high()
    log(f"sculpt faces: {len(high.data.polygons):,}")
    trunk0 = decimate_copy(high, "trunk_lod0", TRUNK_TRIS[0])
    lower, upper = split_by_z(trunk0, SPLIT_Z)
    bpy.data.objects.remove(trunk0)
    density = {}
    for part, prefix in ((lower, f"{ASSET}_BarkLower"), (upper, f"{ASSET}_BarkUpper")):
        smart_uv(part)
        mpu = metres_per_uv(part)
        density[prefix] = (mpu, BAKE / mpu)
        log(f"{prefix}: 1 UV unit = {mpu:.2f} m -> {BAKE / mpu:.0f} px/m")
        if TEX:
            mat, S = bark_bake_material()
            high.data.materials.clear(); high.data.materials.append(mat)
            bake_set(high, part, mat, S, texdir, prefix)
            bpy.data.materials.remove(mat)
    # Every part gets the same four placeholder slots before joining, so slot numbers survive the join.
    PH = [bpy.data.materials.new(f"tmp{i}") for i in range(4)]
    for part, slot in ((lower, BARK_LO), (upper, BARK_HI)):
        part.data.polygons.foreach_set("material_index", [slot] * len(part.data.polygons))
        assign_slots(part, PH)
    trunk0 = join([lower, upper], "trunk_lod0")
    trunks = [trunk0, decimate_copy(trunk0, "trunk_lod1", TRUNK_TRIS[1]), decimate_copy(trunk0, "trunk_lod2", TRUNK_TRIS[2])]
    bpy.data.objects.remove(high)

    log("crown")
    clusters = crown_clusters()
    blob = build_crown_blob(clusters)
    lods = []
    for i in range(3):
        core = build_core(blob, CORE_TRIS[i], f"core_lod{i}")
        fol = build_foliage(blob, clusters, i)
        assign_slots(core, PH); assign_slots(fol, PH)
        lods.append(join([trunks[i], core, fol], f"{ASSET}_LOD{i}"))
    bpy.data.objects.remove(blob)

    tile = lambda prefix: density[prefix][0] / DETAIL_TILE
    materials = [
        mk.make_mat(f"M_{ASSET}_BarkLower", texdir, f"{ASSET}_BarkLower", roughness=0.7, emissive=True,
                    emission_strength=BARK_GLOW, detail=f"T_Detail_WoodGrain_N|{tile(f'{ASSET}_BarkLower'):.1f}|0.4"),
        mk.make_mat(f"M_{ASSET}_BarkUpper", texdir, f"{ASSET}_BarkUpper", roughness=0.7, emissive=True,
                    emission_strength=BARK_GLOW, detail=f"T_Detail_WoodGrain_N|{tile(f'{ASSET}_BarkUpper'):.1f}|0.4"),
        mk.make_mat(f"M_{ASSET}_Leaf", texdir, f"{ASSET}_Leaf", roughness=0.62, emissive=True, emission_strength=LEAF_GLOW),
        mk.make_mat(f"M_{ASSET}_CanopyCore", texdir, f"{ASSET}_CanopyCore", roughness=0.75),
    ]
    # colliders: trunk only - the flare and the column - so roots and the crown stay walkable
    colliders = [((-1.0, -1.0, 0.0), (1.0, 1.0, 1.1)), ((-0.8, -0.8, 1.1), (0.8, 0.8, 3.6))]
    stats = finish(lods, materials, colliders,
                   desc=("Ancient fantasy tree: a wide coral-to-orchid trunk wound with a soft drill-bit spiral, teal "
                         "light in the bark grooves, flared roots with earth and moss at the ground, one storm-snapped "
                         "limb rotting at the break, and a lime / emerald / teal crown of real leaf geometry with gold "
                         "glowing veins."),
                   details=("T_Detail_WoodGrain_N",))
    json.dump({k: {"m_per_uv": v[0], "px_per_m": v[1]} for k, v in density.items()},
              open(os.path.join(d, "texel_density.json"), "w"), indent=1)
    log(f"total {time.time() - T0:.0f}s")
