"""The Spool: a decrepit wooden cable reel with burned-in initials, splintered and overgrown.  usage: python spool.py"""
import sys, os, math, random
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl
import spool_carve
import bpy
from mathutils import Vector, Matrix
from mathutils.geometry import tessellate_polygon
from shapely.geometry import Polygon, Point, box, MultiPolygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import affinity

V = Vector
TEX = os.environ.get("NOTEX") != "1"
ASSET = "SM_TheSpool"
TOP, WOOD, METAL, VINE = 0, 1, 2, 3
R, T = 0.60, 0.045            # flange radius / thickness
DR, DT = 0.30, 0.026          # drum outer radius / stave thickness
TRAV = 0.62                   # distance between flanges
H = TRAV + 2 * T
TEXH = R / 0.99               # world half-extent of the carved-face texture
HUB_FRAC = 0.2134
HUBR = HUB_FRAC * TEXH        # rusted hub plate covers the sketch's scribbled centre
WS = 1.5                      # body wood: uv per metre (1 uv = 0.67 m)
SEED = 5150
PINE_L, PINE_D = (0.80, 0.62, 0.39), (0.56, 0.39, 0.21)

rng = random.Random(SEED)
# plank boundaries of the carved (top) flange, planks run along Y
XS = [-R - 0.01, -0.468, -0.338, -0.204, -0.071, 0.071, 0.206, 0.339, 0.471, R + 0.01]
GAPS = [0.0, 0.006, 0.004, 0.009, 0.005, 0.007, 0.004, 0.008, 0.005, 0.0]   # crack width at each boundary


# ====================================================================== geometry helpers
def top_uv(x, y):
    return (0.5 + x / (2 * TEXH), 0.5 + y / (2 * TEXH))


def extrude_shape(mb, poly, z0, z1, top, bot, side_mat, M=None, grain="y"):
    """Extrude a shapely polygon. top/bot: (mat, uvfn(x, y))."""
    poly = orient(poly, 1.0)
    loops = [list(poly.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in poly.interiors]
    verts, faces, uvs, mats = [], [], [], []
    ids = []
    for P in loops:
        lo = list(range(len(verts), len(verts) + len(P)))
        verts.extend(V((x, y, z0)) for x, y in P)
        hi = list(range(len(verts), len(verts) + len(P)))
        verts.extend(V((x, y, z1)) for x, y in P)
        ids.append((lo, hi))
        m = len(P)
        for i in range(m):
            i2 = (i + 1) % m
            a, b = P[i], P[i2]
            # along-grain coordinate for u so the grain runs the right way on plank sides
            ua, ub = (a[1], b[1]) if grain == "y" else (a[0], b[0])
            if abs(ua - ub) < 1e-5:
                ua, ub = (a[0], b[0]) if grain == "y" else (a[1], b[1])
            faces.append((lo[i], lo[i2], hi[i2], hi[i]))
            uvs.append([(ua * WS, z0 * WS), (ub * WS, z0 * WS), (ub * WS, z1 * WS), (ua * WS, z1 * WS)])
            mats.append(side_mat)
    allp = [p for P in loops for p in P]
    offs = []
    o = 0
    for P in loops:
        offs.append(o); o += len(P)

    def gi(j, topf):
        k = 0
        while k + 1 < len(offs) and j >= offs[k + 1]:
            k += 1
        return (ids[k][1] if topf else ids[k][0])[j - offs[k]]
    tris = tessellate_polygon([[V((x, y, 0)) for x, y in P] for P in loops])
    for tri in tris:
        tri = mk.ccw_tri(allp, tri)
        faces.append(tuple(gi(j, True) for j in tri)); uvs.append([top[1](*allp[j]) for j in tri]); mats.append(top[0])
        tr = tri[::-1]
        faces.append(tuple(gi(j, False) for j in tr)); uvs.append([bot[1](*allp[j]) for j in tr]); mats.append(bot[0])
    if M is not None:
        verts = [M @ v for v in verts]
    base = len(mb.verts)
    mb.verts.extend(verts)
    for f, uv, m in zip(faces, uvs, mats):
        if len(set(f)) < 3:
            continue
        mb.faces.append(tuple(base + i for i in f)); mb.uvs.append(uv); mb.mats.append(m)


def jag_line(x0, x1, y, rng, amp=0.03, spike=0.09, step=(0.004, 0.012)):
    """Splintered break line across a plank end: points (x, y+dy) with saw teeth and the odd long splinter."""
    pts = []
    x = x0
    while x < x1:
        r = rng.random()
        dy = rng.uniform(-amp, amp) + (rng.uniform(0.3, 1.0) * spike if r < 0.14 else 0.0) - (rng.uniform(0.3, 1.0) * spike * 0.6 if r > 0.9 else 0.0)
        pts.append((x, y + dy))
        x += rng.uniform(*step)
    pts.append((x1, y + rng.uniform(-amp, amp)))
    return pts


def break_region(x0, x1, y, sign, rng, **kw):
    """Polygon to subtract: everything beyond the jagged line (sign=+1 removes y > line)."""
    line = jag_line(x0 - 0.002, x1 + 0.002, y, rng, **kw)
    if sign < 0:
        line = [(x, 2 * y - yy) for x, yy in line]
    far = sign * (R + 0.3)
    return Polygon(line + [(x1 + 0.002, far), (x0 - 0.002, far)])


def bite(cx, cy, r, rng, n=26):
    pts = []
    for i in range(n):
        a = math.tau * i / n
        rr = r * (1 + rng.uniform(-0.28, 0.28))
        # teeth along the grain (y): stretch alternately
        pts.append((cx + math.cos(a) * rr * 0.9, cy + math.sin(a) * rr * (1.25 if i % 2 else 0.8)))
    return Polygon(pts).buffer(0)


def shard(mb, p, d, L, w, t, mat=WOOD):
    """Thin splinter: rectangular base tapering to a point along d."""
    p = V(p); d = V(d).normalized()
    side = d.cross(V((0, 0, 1)))
    side = side.normalized() if side.length > 1e-4 else V((1, 0, 0))
    up = side.cross(d).normalized()
    b = [p - side * w / 2 - up * t / 2, p + side * w / 2 - up * t / 2, p + side * w / 2 + up * t / 2, p - side * w / 2 + up * t / 2]
    tip = p + d * L
    verts = b + [tip]
    faces = [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0)]
    uvs = []
    for f in faces:
        uvs.append([((verts[i] - p).dot(d) * WS * 1.0 + p.y * WS, (verts[i] - p).dot(side) * WS + p.x * WS) for i in f])
    # make sure faces point outwards
    cen = sum(verts, V()) / 5
    for f, uv in zip(faces, uvs):
        P = [verts[i] for i in f]
        n = (P[1] - P[0]).cross(P[2] - P[0])
        if n.dot(sum(P, V()) / len(P) - cen) < 0:
            f = f[::-1]; uv = uv[::-1]
        mb.add(verts, [f], [uv], mat)


# ====================================================================== big rim losses, placed where the sketch has no lettering
def rim_losses():
    """Polygons (carved-face frame) of large chunks broken out of the rim, kept clear of every burned stroke."""
    from scipy import ndimage as ndi
    r = random.Random(SEED + 77)
    S = 1024
    m, _, _ = spool_carve.extract(S)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    wx = (xx / S * 2 - 1) * TEXH
    wy = (1 - yy / S * 2) * TEXH
    rad = np.sqrt(wx * wx + wy * wy)
    th = np.arctan2(wy, wx)
    NA = 720
    ink = m > 0.25
    ai = ((th[ink] + math.pi) / math.tau * NA).astype(int) % NA
    rin = np.full(NA, HUBR, np.float32)
    np.maximum.at(rin, ai, rad[ink])
    rin = ndi.maximum_filter1d(rin, 2 * 14 + 1, mode="wrap") + 0.03          # +-7 degrees, 3 cm clearance
    free = np.clip(R - rin, 0, None)
    polys, cents = [], []
    used = np.zeros(NA, bool)
    for _ in range(6):
        score = ndi.uniform_filter1d(free, 50, mode="wrap") * (~used)
        c = int(np.argmax(score))
        if score[c] < 0.035:
            break
        half = r.randint(28, 52)
        idx = [(c + k) % NA for k in range(-half, half + 1)]
        used[[(c + k) % NA for k in range(-half - 30, half + 31)]] = True
        inner, outer = [], []
        for j, i in enumerate(idx):
            t = j / (len(idx) - 1)
            win = math.sin(math.pi * t) ** 0.45
            depth = float(free[i]) * win * r.uniform(0.75, 1.0)
            a = i / NA * math.tau - math.pi
            rb = R - depth + (r.uniform(-0.006, 0.006) if 0 < j < len(idx) - 1 else 0.0)
            if r.random() < 0.12:
                rb = min(R, rb + r.uniform(0.01, 0.035))                        # a tongue of wood left standing
            inner.append((math.cos(a) * rb, math.sin(a) * rb))
            outer.append((math.cos(a) * (R + 0.08), math.sin(a) * (R + 0.08)))
        poly = Polygon(inner + outer[::-1]).buffer(0)
        if poly.is_empty or poly.area < 0.002:
            continue
        polys.append(poly)
        a = c / NA * math.tau - math.pi
        cents.append((math.cos(a) * (R - float(free[c]) * 0.5), math.sin(a) * (R - float(free[c]) * 0.5)))
    return polys, cents


RIM_LOSS, RIM_CENTS = rim_losses()


# ====================================================================== the spool
def build_flange(mb, z0, carved, rot_deg, damage, rng, shards):
    """One plank-built flange. damage: list of shapely polygons (in the flange's own XY frame) to remove."""
    disc = Point(0, 0).buffer(R, 28)
    hole = Point(0, 0).buffer(0.046, 10)
    dmg = unary_union(damage) if damage else None
    M = Matrix.Translation((0, 0, 0)) @ mk.rotz(rot_deg)
    wood_uv = lambda x, y: (y * WS, x * WS)
    for i in range(len(XS) - 1):
        a = XS[i] + GAPS[i] / 2
        b = XS[i + 1] - GAPS[i + 1] / 2
        shape = box(a, -R - 0.05, b, R + 0.05).intersection(disc).difference(hole)
        if dmg is not None:
            shape = shape.difference(dmg)
        parts = list(shape.geoms) if isinstance(shape, MultiPolygon) else [shape]
        dz = rng.uniform(-0.0025, 0.0025) if not carved else rng.uniform(-0.0012, 0.0012)
        for part in parts:
            if part.is_empty or part.area < 2e-4:
                continue
            part = part.simplify(0.0006)
            extrude_shape(mb, part, z0 + dz, z0 + T + dz, (TOP, top_uv) if carved else (WOOD, wood_uv), (WOOD, wood_uv), WOOD, M)


def stave_shape(w, h, rng, broken=None):
    """Stave face polygon in local (x across, y up)."""
    if broken is None:
        return box(-w / 2, 0, w / 2, h)
    kind, lvl = broken
    line = jag_line(-w / 2, w / 2, lvl, rng, amp=0.035, spike=0.12, step=(0.004, 0.011))
    if kind == "low":      # lower part survives
        return Polygon([(-w / 2, 0), (w / 2, 0)] + line[::-1]).buffer(0)
    return Polygon([(w / 2, h), (-w / 2, h)] + line).buffer(0)       # upper part survives


def build(asset, texdir):
    rng = random.Random(SEED)
    mb = mk.MB()
    vine_starts = {"rim_top": [], "rim_bot": [], "drum_gap": [], "breaks": []}
    # ---------------- carved top flange: mild edge damage only, kept away from the lettering
    dmg_top = [
        break_region(XS[0], XS[1], 0.26, +1, rng, amp=0.02, spike=0.07),          # outermost left plank: far end snapped
        break_region(XS[8], XS[9], -0.22, -1, rng, amp=0.02, spike=0.06),         # outermost right plank: near end snapped
        bite(-0.20, 0.585, 0.045, rng), bite(0.36, -0.50, 0.04, rng), bite(0.565, 0.21, 0.035, rng),
        bite(-0.585, -0.13, 0.03, rng), bite(0.02, -0.605, 0.03, rng),
    ] + RIM_LOSS
    build_flange(mb, H - T, True, 0.0, dmg_top, rng, None)
    # ---------------- bottom flange: heavy loss
    dmg_bot = [
        break_region(XS[0], XS[2], -0.05, -1, rng, amp=0.04, spike=0.14),
        break_region(XS[6], XS[7], 0.22, +1, rng, amp=0.035, spike=0.12),
        break_region(XS[3], XS[4], 0.36, +1, rng, amp=0.03, spike=0.1),
        bite(0.52, -0.30, 0.16, rng), bite(-0.1, -0.56, 0.11, rng), bite(0.3, 0.52, 0.09, rng), bite(-0.45, 0.4, 0.07, rng),
    ]
    build_flange(mb, 0.0, False, 63.0, dmg_bot, rng, None)
    # ---------------- drum staves
    N = 22
    missing = {3, 4, 5, 14}
    broken = {2: ("low", 0.22), 6: ("high", 0.40), 13: ("low", 0.34), 15: ("high", 0.25), 19: ("low", 0.47)}
    sw = math.tau * (DR - DT / 2) / N
    for k in range(N):
        if k in missing:
            continue
        a = math.tau * (k + 0.5) / N
        gap = rng.uniform(0.002, 0.007)
        shp = stave_shape(sw - gap, TRAV, rng, broken.get(k))
        parts = list(shp.geoms) if isinstance(shp, MultiPolygon) else [shp]
        # local x -> tangent, local y -> world z, local z (thickness) -> radial out
        t = V((-math.sin(a), math.cos(a), 0)); r_ = V((math.cos(a), math.sin(a), 0))
        lean = rng.uniform(-0.012, 0.012)
        M = Matrix(((t.x, 0, r_.x, r_.x * (DR - DT)), (t.y, 0, r_.y, r_.y * (DR - DT)), (0, 1, 0, T), (0, 0, 0, 1))) @ Matrix.Rotation(lean, 4, "X")
        uvf = lambda x, y: (y * WS, x * WS + k * 0.137)
        for part in parts:
            if part.is_empty or part.area < 1e-4:
                continue
            extrude_shape(mb, part.simplify(0.0006), 0.0, DT, (WOOD, uvf), (WOOD, uvf), WOOD, M, grain="y")
        if k in broken:
            lvl = broken[k][1]
            for j in range(rng.randint(2, 4)):
                p = r_ * (DR - DT / 2) + t * rng.uniform(-sw * 0.35, sw * 0.35) + V((0, 0, T + lvl))
                up = 1 if broken[k][0] == "low" else -1
                shard(mb, p, V((r_.x * rng.uniform(-0.1, 0.5), r_.y * rng.uniform(-0.1, 0.5), up)), rng.uniform(0.05, 0.16), rng.uniform(0.004, 0.012), 0.004)
    for k in sorted(missing):
        vine_starts["drum_gap"].append(math.tau * (k + 0.5) / N)
    # a fallen stave lying on the bottom flange / ground, and one leaning
    fall = mk.MB()
    extrude_shape(fall, stave_shape(sw - 0.004, 0.52, rng, ("low", 0.4)), 0.0, DT, (WOOD, lambda x, y: (y * WS, x * WS)), (WOOD, lambda x, y: (y * WS, x * WS)), WOOD)
    mb.merge(fall, Matrix.Translation((0.62, -0.52, 0.004)) @ mk.rotz(28) @ mk.rotx(0))
    fall2 = mk.MB()
    extrude_shape(fall2, stave_shape(sw - 0.004, 0.36, rng, ("low", 0.3)), 0.0, DT, (WOOD, lambda x, y: (y * WS, x * WS)), (WOOD, lambda x, y: (y * WS, x * WS)), WOOD)
    a = math.tau * 4.5 / N
    mb.merge(fall2, Matrix.Translation((math.cos(a) * 0.36, math.sin(a) * 0.36, T + 0.002)) @ mk.rotz(math.degrees(a) + 100) @ mk.rotx(0))
    # broken-off flange pieces on the ground
    for (x, y, rot, w, l) in ((0.78, -0.30, 40, 0.11, 0.24), (-0.80, 0.18, -70, 0.09, 0.17), (0.25, 0.86, 15, 0.12, 0.2)):
        piece = Polygon(jag_line(-w / 2, w / 2, l / 2, rng, amp=0.02, spike=0.05) + [(w / 2, -l / 2 + rng.uniform(-0.02, 0.02)), (-w / 2, -l / 2 + rng.uniform(-0.02, 0.02))]).buffer(0)
        if piece.is_empty or isinstance(piece, MultiPolygon):
            piece = box(-w / 2, -l / 2, w / 2, l / 2)
        pm = mk.MB()
        extrude_shape(pm, piece, 0.0, T, (WOOD, lambda x_, y_: (y_ * WS, x_ * WS)), (WOOD, lambda x_, y_: (y_ * WS, x_ * WS)), WOOD)
        mb.merge(pm, Matrix.Translation((x, y, 0.002)) @ mk.rotz(rot) @ mk.rotx(rng.uniform(-4, 4)))
    # ---------------- hub plates, bolts, through rods
    def to_metal(sub, u0=0.0, v0=0.0, sc=1.6):
        sub.uvs = [[((sub.verts[i].x) * sc + 0.5 + u0, (sub.verts[i].y) * sc + 0.5 + v0) for i in f] for f in sub.faces]
        sub.mats = [METAL] * len(sub.mats)
        return sub
    sub = mk.MB()
    mk.lathe(sub, [(0.047, 0.0), (HUBR - 0.004, 0.0), (HUBR, 0.003), (HUBR, 0.006), (HUBR - 0.004, 0.008), (0.05, 0.008), (0.047, 0.006)], METAL, segments=40, cap=False)
    mk.lathe(sub, [(0.047, 0.006), (0.047, -T - 0.004), (0.043, -T - 0.004), (0.043, 0.006)][::-1], METAL, segments=24, cap=False)   # sleeve inside the arbor hole
    for i in range(4):
        a = math.tau * (i + 0.5) / 4
        mk.lathe(sub, [(0.0, 0.008), (0.013, 0.008), (0.013, 0.016), (0.009, 0.019), (0.0, 0.019)], METAL, segments=6, center=(math.cos(a) * HUBR * 0.72, math.sin(a) * HUBR * 0.72, 0), cap=False)
    mb.merge(to_metal(sub), Matrix.Translation((0, 0, H + 0.001)))
    for i in range(4):
        a = math.tau * (i + 0.15) / 4 + 0.4
        sub = mk.MB()
        x, y = math.cos(a) * (DR - 0.075), math.sin(a) * (DR - 0.075)
        mk.tube(sub, [V((x, y, T * 0.5)), V((x, y, H - T * 0.5))], 0.007, METAL, segs=8, caps=False, uvscale=(1, 3))
        mb.merge(sub)
    # ---------------- splinters: lifted slivers along cracks and at the rim (kept small on the carved face)
    for i in range(1, len(XS) - 1):
        for j in range(rng.randint(2, 4)):
            x = XS[i] + rng.choice([-1, 1]) * (GAPS[i] / 2 + 0.002)
            ymax = math.sqrt(max(0.0, R * R - x * x))
            y = rng.uniform(-ymax * 0.95, ymax * 0.95)
            s = rng.choice([-1, 1])
            shard(mb, (x, y, H - 0.001), V((rng.uniform(-0.06, 0.06), s, rng.uniform(0.05, 0.22))), rng.uniform(0.03, 0.07), rng.uniform(0.003, 0.006), 0.0025)
    for j in range(46):   # rim splinters, both flanges
        a = rng.uniform(0, math.tau)
        topf = rng.random() < 0.45
        z = (H - rng.uniform(0.0, T)) if topf else rng.uniform(0.004, T)
        p = V((math.cos(a) * (R - 0.004), math.sin(a) * (R - 0.004), z))
        d = V((math.cos(a) * rng.uniform(0.2, 0.9), math.sin(a) * rng.uniform(0.2, 0.9), rng.uniform(-0.5, 0.5))) + V((0, rng.choice([-1, 1]) * 0.8, 0))
        shard(mb, p, d, rng.uniform(0.03, 0.11), rng.uniform(0.003, 0.009), 0.003)
    # shards bristling from the big breaks
    for (x0, x1, y, sgn, z) in ((XS[0], XS[1], 0.26, 1, H - T / 2), (XS[8], XS[9], -0.22, -1, H - T / 2)):
        for j in range(7):
            shard(mb, (rng.uniform(x0, x1), y + sgn * rng.uniform(-0.01, 0.02), z + rng.uniform(-T * 0.4, T * 0.4)), V((rng.uniform(-0.2, 0.2), sgn, rng.uniform(-0.25, 0.35))),
                  rng.uniform(0.04, 0.13), rng.uniform(0.004, 0.012), 0.004)
    for poly in RIM_LOSS:                      # splinters along the edges of the big rim losses (they follow the grain, +-Y)
        ring = list(poly.exterior.coords)
        for j in range(16):
            x, y = ring[rng.randrange(len(ring))]
            if math.hypot(x, y) > R - 0.004:
                continue
            sgn = 1 if y > 0 else -1
            shard(mb, (x, y, H - rng.uniform(0.004, T - 0.004)), V((rng.uniform(-0.15, 0.15), sgn, rng.uniform(-0.2, 0.35))), rng.uniform(0.03, 0.12), rng.uniform(0.004, 0.011), 0.0035)
    rb = mk.rotz(63.0)
    for (x0, x1, y, sgn) in ((XS[0], XS[2], -0.05, -1), (XS[6], XS[7], 0.22, 1), (XS[3], XS[4], 0.36, 1)):
        for j in range(9):
            p = rb @ V((rng.uniform(x0, x1), y + sgn * rng.uniform(-0.01, 0.03), rng.uniform(0.006, T)))
            d = rb @ V((rng.uniform(-0.25, 0.25), sgn, rng.uniform(-0.1, 0.45)))
            shard(mb, p, d, rng.uniform(0.05, 0.18), rng.uniform(0.005, 0.014), 0.004)
    nveg = grow_vines(mb, rng)
    col = [((-R * 0.72, -R * 0.72, H - T), (R * 0.72, R * 0.72, H)), ((-R, -R * 0.4, H - T), (R, R * 0.4, H)), ((-R * 0.4, -R, H - T), (R * 0.4, R, H)),
           ((-DR * 0.9, -DR * 0.9, T), (DR * 0.9, DR * 0.9, H - T)), ((-R * 0.72, -R * 0.72, 0), (R * 0.72, R * 0.72, T))]
    return mb, col


# ====================================================================== vines
LEAF = [(0, 0), (0.22, -0.1), (0.48, -0.02), (0.4, 0.22), (0.56, 0.5), (0.3, 0.5), (0.2, 0.72), (0, 1.0), (-0.2, 0.72), (-0.3, 0.5), (-0.56, 0.5), (-0.4, 0.22), (-0.48, -0.02), (-0.22, -0.1)]


def vcell(ci, s, t, pad=0.04):
    c, r = ci % 4, ci // 4
    s = pad + (1 - 2 * pad) * min(1, max(0, s))
    t = pad + (1 - 2 * pad) * min(1, max(0, t))
    return ((c + s) / 4, 1 - (r + t) / 4)


def leaf_mesh(mb, base, along, normal, size, cell, rng, droop=0.0):
    """Ivy leaf: base point, `along` = leaf axis, `normal` = face normal."""
    y = V(along).normalized()
    n = V(normal)
    n = (n - y * n.dot(y))
    n = n.normalized() if n.length > 1e-5 else V((0, 0, 1))
    x = y.cross(n).normalized()
    fold = rng.uniform(0.1, 0.35) + droop * 0.5
    curl = rng.uniform(-0.15, 0.25) + droop
    pts = []
    for (lx, ly) in LEAF:
        z = fold * abs(lx) * 0.6 - curl * ly * ly * 0.5
        pts.append(V(base) + (x * lx + y * ly + n * z) * size)
    c = V(base) + (y * 0.38 - n * 0.04) * size
    uvc = vcell(cell, 0.5, 1 - (0.38 + 0.12) / 1.14)
    uv = [vcell(cell, 0.5 + lx / 1.2, 1 - (ly + 0.12) / 1.14) for lx, ly in LEAF]
    m = len(LEAF)
    verts = pts + [c]
    off = n * 0.0006
    back = [p - off for p in verts]
    faces, uvs = [], []
    for i in range(m):
        i2 = (i + 1) % m
        faces.append((i, i2, m)); uvs.append([uv[i], uv[i2], uvc])
    mb.add(verts, faces, uvs, VINE)
    mb.add(back, [(b, a, c_) for (a, b, c_) in faces], [[u[1], u[0], u[2]] for u in uvs], VINE)


def vine(mb, pts, nrm, rng, r0=0.006, r1=0.0018, dead=0.2, leaf_gap=0.045, leaf_size=(0.035, 0.07), leaf_scale_fn=None, stem=None):
    """pts: list of Vector; nrm: list of surface normals (same length)."""
    if len(pts) < 3:
        return
    is_dead = rng.random() < dead
    stem_cell = stem if stem is not None else (2 if is_dead else rng.choice([0, 0, 1]))
    L = [0.0]
    for i in range(1, len(pts)):
        L.append(L[-1] + (pts[i] - pts[i - 1]).length)
    tot = L[-1]
    if tot < 0.03:
        return
    sub = mk.MB()
    k = r1 / r0
    mk.tube(sub, pts, r0, VINE, segs=6, caps=True, scale_fn=lambda t: (1 + (k - 1) * t, 1 + (k - 1) * t), uvscale=(1, 6))
    sub.uvs = [[vcell(stem_cell, u % 1.0 if u <= 1 else 0.999, (v * 0.6) % 1.0) for (u, v) in f] for f in sub.uvs]
    mb.merge(sub)
    s = rng.uniform(0.01, leaf_gap)
    side = rng.choice([-1, 1])
    i = 1
    while s < tot - 0.005:
        while i < len(pts) - 1 and L[i] < s:
            i += 1
        t = (s - L[i - 1]) / max(L[i] - L[i - 1], 1e-9)
        p = pts[i - 1].lerp(pts[i], t)
        tang = (pts[i] - pts[i - 1]).normalized()
        n = nrm[i].normalized() if nrm[i].length > 1e-6 else V((0, 0, 1))
        sv = n.cross(tang)
        sv = sv.normalized() if sv.length > 1e-5 else V((1, 0, 0))
        along = (sv * side + tang * rng.uniform(0.1, 0.7) + n * rng.uniform(0.05, 0.5)).normalized()
        sz = rng.uniform(*leaf_size) * (1 - 0.35 * s / tot)
        if leaf_scale_fn:
            sz *= leaf_scale_fn(p)
        if sz > 0.012 and not (is_dead and rng.random() < 0.55):
            r = rng.random()
            if is_dead:
                cell = rng.choice([10, 11, 11])
            else:
                cell = rng.choice([4, 5, 6]) if r < 0.5 else (rng.choice([7, 8]) if r < 0.75 else (9 if r < 0.9 else rng.choice([10, 11])))
            droop = 0.5 if cell >= 10 else (0.2 if cell >= 9 else 0.0)
            fn = (n + V((0, 0, -0.5 * droop)) + V((rng.uniform(-0.3, 0.3), rng.uniform(-0.3, 0.3), rng.uniform(-0.1, 0.3))))
            leaf_mesh(mb, p + n * (r0 * 0.6), along, fn, sz, cell, rng, droop)
        side = -side
        s += rng.uniform(0.5, 1.3) * leaf_gap
    return True


def wobble(rng, n, amp):
    ph = [rng.uniform(0, 6.28) for _ in range(3)]
    fr = [rng.uniform(1, 2.5), rng.uniform(3, 5), rng.uniform(6, 9)]
    return [amp * (math.sin(fr[0] * t * 6.28 + ph[0]) * 0.6 + math.sin(fr[1] * t * 6.28 + ph[1]) * 0.3 + math.sin(fr[2] * t * 6.28 + ph[2]) * 0.15) for t in np.linspace(0, 1, n)]


def top_leaf_scale(p):
    """Keep foliage small on the carved face so the lettering stays readable; full size elsewhere."""
    if p.z > H - 0.01 and math.hypot(p.x, p.y) < R - 0.015 and math.hypot(p.x, p.y) > HUBR:
        return 0.42
    return 1.0


def grow_vines(mb, rng):
    count = 0
    # 1) drum climbers (helical)
    for k in range(20):
        th0 = rng.uniform(0, math.tau)
        turns = rng.uniform(0.35, 1.3) * rng.choice([-1, 1])
        z0, z1 = T + rng.uniform(0.0, 0.05), H - T - rng.uniform(0.0, 0.25)
        n = 46
        wb = wobble(rng, n, 0.25)
        rv = rng.uniform(0.004, 0.007)
        pts, nr = [], []
        for i in range(n):
            t = i / (n - 1)
            th = th0 + turns * math.tau * t + wb[i]
            rr = DR + rv + 0.004 * math.sin(t * 40)
            pts.append(V((math.cos(th) * rr, math.sin(th) * rr, z0 + (z1 - z0) * t ** 0.85)))
            nr.append(V((math.cos(th), math.sin(th), 0)))
        vine(mb, pts, nr, rng, r0=rv, leaf_gap=0.04); count += 1
    # 2) ground runners
    for k in range(22):
        th = rng.uniform(0, math.tau)
        r0_, r1_ = rng.uniform(0.3, 0.62), rng.uniform(0.75, 1.15)
        n = 34
        wb = wobble(rng, n, 0.35)
        rv = rng.uniform(0.004, 0.007)
        pts = []
        for i in range(n):
            t = i / (n - 1)
            a = th + wb[i] * (0.4 + t)
            rr = r0_ + (r1_ - r0_) * t
            pts.append(V((math.cos(a) * rr, math.sin(a) * rr, rv + 0.003 * math.sin(t * 30) + (T + 0.002 if rr < 0.55 else 0.0) * (1 if rr < 0.55 else 0))))
        # drop off the bottom flange edge smoothly
        for i in range(1, n):
            if pts[i].z < pts[i - 1].z - 0.02:
                pts[i - 1].z = (pts[i - 1].z + pts[i].z) / 2
        vine(mb, pts, [V((0, 0, 1))] * n, rng, r0=rv, leaf_gap=0.045, leaf_size=(0.04, 0.08)); count += 1
    # 3) drapers: creep out of a crack in the carved face, over the rim and hang
    for k in range(38):
        gi = rng.randrange(1, len(XS) - 1)
        x = XS[gi] + rng.uniform(-0.004, 0.004)
        sgn = rng.choice([-1, 1])
        yr = math.sqrt(max(0.0, R * R - x * x))
        inl = rng.uniform(0.03, 0.14)
        rv = rng.uniform(0.0035, 0.006)
        pts, nr = [], []
        m1 = 8
        for i in range(m1):                           # along the crack, half sunk into it
            t = i / (m1 - 1)
            pts.append(V((x + 0.003 * math.sin(t * 9 + k), sgn * (yr - inl * (1 - t)), H + rv * 0.5 - 0.004 * (1 - t))))
            nr.append(V((0, 0, 1)))
        out = V((x, sgn * yr, 0)).normalized()
        for i in range(1, 6):                         # over the edge
            a = math.pi / 2 * i / 5
            pts.append(V((x, sgn * yr, H)) + out * (rv + 0.004) * math.sin(a) * 1.0 + V((0, 0, (rv) * math.cos(a) - 0.012 * (i / 5))))
            nr.append((out * math.sin(a) + V((0, 0, math.cos(a)))).normalized())
        drop = rng.uniform(0.12, H - 0.02) if rng.random() < 0.75 else H - 0.004
        m3 = 22
        sway = wobble(rng, m3, 0.03)
        tang = V((-out.y, out.x, 0))
        base = pts[-1].copy()
        for i in range(1, m3):
            t = i / (m3 - 1)
            pts.append(base + V((0, 0, -drop * t)) + tang * sway[i] + out * (0.012 * math.sin(t * 3.0) + 0.02 * t * (1 - t) * 4))
            nr.append(out)
        if drop > H - 0.01:                           # reaches the ground and wanders off
            g0 = pts[-1].copy()
            for i in range(1, 12):
                t = i / 11
                pts.append(V((g0.x + out.x * 0.3 * t + tang.x * 0.1 * math.sin(t * 5), g0.y + out.y * 0.3 * t + tang.y * 0.1 * math.sin(t * 5), rv)))
                nr.append(V((0, 0, 1)))
        vine(mb, pts, nr, rng, r0=rv, leaf_gap=0.04, leaf_scale_fn=top_leaf_scale); count += 1
    # 4) spilling out of the drum where staves are gone
    N = 22
    for k in range(17):
        a = math.tau * (rng.choice([3, 4, 5, 14]) + rng.uniform(0.1, 0.9)) / N
        out = V((math.cos(a), math.sin(a), 0))
        tang = V((-out.y, out.x, 0))
        z_in = T + rng.uniform(0.05, TRAV - 0.08)
        rv = rng.uniform(0.004, 0.0075)
        p0 = out * rng.uniform(0.02, 0.12) + tang * rng.uniform(-0.08, 0.08) + V((0, 0, z_in))
        p1 = out * (DR + 0.03) + V((0, 0, z_in + rng.uniform(-0.05, 0.1)))
        p2 = out * (DR + rng.uniform(0.1, 0.22)) + tang * rng.uniform(-0.1, 0.1) + V((0, 0, T + 0.06))
        p3 = out * rng.uniform(0.42, 0.6) + tang * rng.uniform(-0.15, 0.15) + V((0, 0, T + rv))
        pts = mk.bezier(p0, p1, p2, p3, 26)
        nr = [out.lerp(V((0, 0, 1)), i / 26).normalized() for i in range(27)]
        # continue over the lower rim to the ground
        o2 = V((p3.x, p3.y, 0)).normalized()
        e = o2 * (R + rv + 0.004)
        if rng.random() < 0.7:
            pts += [V((o2.x * (R - 0.03), o2.y * (R - 0.03), T + rv)), V((e.x, e.y, T * 0.6)), V((e.x * 1.03, e.y * 1.03, rv)), V((e.x * 1.25 + tang.x * 0.08, e.y * 1.25 + tang.y * 0.08, rv)), V((e.x * 1.5 - tang.x * 0.05, e.y * 1.5 - tang.y * 0.05, rv))]
            nr += [V((0, 0, 1)), o2, o2, V((0, 0, 1)), V((0, 0, 1))]
        vine(mb, pts, nr, rng, r0=rv, leaf_gap=0.038, leaf_size=(0.04, 0.085)); count += 1
    # 5) sprouting through the arbor hole, sprawling over the rusted hub plate only
    for k in range(10):
        a = rng.uniform(0, math.tau)
        out = V((math.cos(a), math.sin(a), 0))
        tang = V((-out.y, out.x, 0))
        rv = rng.uniform(0.003, 0.005)
        reach = rng.uniform(0.07, HUBR * 1.0)
        p0 = out * 0.02 + V((0, 0, H - 0.08))
        p1 = out * 0.03 + V((0, 0, H + rng.uniform(0.03, 0.12)))
        p2 = out * reach * 0.7 + tang * rng.uniform(-0.05, 0.05) + V((0, 0, H + rng.uniform(0.04, 0.1)))
        p3 = out * reach + tang * rng.uniform(-0.05, 0.05) + V((0, 0, H + 0.012 + rv))
        pts = mk.bezier(p0, p1, p2, p3, 16)
        vine(mb, pts, [V((0, 0, 1))] * 17, rng, r0=rv, leaf_gap=0.03, leaf_size=(0.03, 0.055), dead=0.1); count += 1
    # 6) creepers on the lower flange and under the upper one
    for k in range(18):
        th0 = rng.uniform(0, math.tau)
        span = rng.uniform(0.5, 1.8) * rng.choice([-1, 1])
        rad = rng.uniform(DR + 0.04, R - 0.04)
        n = 30
        wb = wobble(rng, n, 0.05)
        rv = rng.uniform(0.004, 0.006)
        low = rng.random() < 0.7
        pts = [V((math.cos(th0 + span * i / (n - 1)) * (rad + wb[i]), math.sin(th0 + span * i / (n - 1)) * (rad + wb[i]), (T + rv) if low else (H - T - rv - 0.002))) for i in range(n)]
        vine(mb, pts, [V((0, 0, 1 if low else -1))] * n, rng, r0=rv, leaf_gap=0.04); count += 1
    # 7) rim wraps: hugging the edge of each flange, then dropping
    for k in range(16):
        th0 = rng.uniform(0, math.tau)
        span = rng.uniform(0.5, 2.2) * rng.choice([-1, 1])
        topf = rng.random() < 0.5
        zc = (H - T / 2) if topf else T / 2
        n = 36
        wb = wobble(rng, n, T * 0.3)
        rv = rng.uniform(0.0035, 0.006)
        pts, nr = [], []
        for i in range(n):
            th = th0 + span * i / (n - 1)
            pts.append(V((math.cos(th) * (R + rv), math.sin(th) * (R + rv), zc + wb[i])))
            nr.append(V((math.cos(th), math.sin(th), 0)))
        if topf:
            o = nr[-1]
            b = pts[-1].copy()
            dl = rng.uniform(0.15, 0.45)
            for i in range(1, 12):
                pts.append(b + V((0, 0, -dl * i / 11)) + o * 0.01 * math.sin(i / 11 * 3))
                nr.append(o)
        vine(mb, pts, nr, rng, r0=rv, leaf_gap=0.04); count += 1
    # 8) short tufts rooted in the bigger breaks and bites of the carved face (stay at the rim)
    for (x, y) in [(-0.535, 0.27), (0.535, -0.23), (-0.20, 0.585), (0.36, -0.50), (0.565, 0.21), (-0.585, -0.13), (0.02, -0.6)] + [c for c in RIM_CENTS for _ in range(2)]:
        for j in range(3):
            o = V((x, y, 0)).normalized()
            tang = V((-o.y, o.x, 0))
            rv = rng.uniform(0.003, 0.005)
            p0 = V((x, y, H - T * 0.7)) - o * 0.01
            p1 = p0 + V((0, 0, 0.09)) + tang * rng.uniform(-0.04, 0.04)
            p2 = p0 + o * rng.uniform(0.04, 0.1) + V((0, 0, 0.07)) + tang * rng.uniform(-0.08, 0.08)
            p3 = p0 + o * rng.uniform(0.08, 0.16) + V((0, 0, -rng.uniform(0.05, 0.3))) + tang * rng.uniform(-0.1, 0.1)
            vine(mb, mk.bezier(p0, p1, p2, p3, 18), [o] * 19, rng, r0=rv, leaf_gap=0.035, leaf_size=(0.03, 0.06)); count += 1
    # 9) crack creepers: thin stems lying in the gaps between the carved planks, tiny leaves only, so the lettering stays clear
    for gi in range(1, len(XS) - 1):
        x = XS[gi]
        yr = math.sqrt(max(0.0, R * R - x * x))
        for j in range(3):
            y0 = rng.uniform(-yr * 0.95, yr * 0.6)
            ln = rng.uniform(0.18, 0.55)
            y1 = min(yr * 0.97, y0 + ln)
            if abs(x) < HUBR and y0 < HUBR and y1 > -HUBR:
                continue
            n = 18
            rv = rng.uniform(0.0022, 0.0034)
            ph = rng.uniform(0, 6)
            pts = [V((x + 0.0025 * math.sin(ph + i * 0.9), y0 + (y1 - y0) * i / (n - 1), H - 0.002 + rv * 0.6 + 0.002 * math.sin(ph + i * 1.7))) for i in range(n)]
            if rng.random() < 0.5:
                pts = pts[::-1]
            vine(mb, pts, [V((0, 0, 1))] * n, rng, r0=rv, r1=0.0012, leaf_gap=0.05, leaf_size=(0.016, 0.026), dead=0.3); count += 1
    # 10) roots / stems squeezing out between the drum staves and climbing down
    for k in range(14):
        a = math.tau * (rng.randrange(22) + 0.0) / 22
        out = V((math.cos(a), math.sin(a), 0))
        tang = V((-out.y, out.x, 0))
        z0 = T + rng.uniform(0.15, TRAV - 0.05)
        rv = rng.uniform(0.0035, 0.006)
        n = 20
        sway = wobble(rng, n, 0.05)
        pts, nr = [], []
        for i in range(n):
            t = i / (n - 1)
            pts.append(out * (DR - 0.01 + 0.02 * min(1, t * 6) + rv) + tang * sway[i] + V((0, 0, z0 - (z0 - T - rv) * t)))
            nr.append(out)
        vine(mb, pts, nr, rng, r0=rv, leaf_gap=0.036, leaf_size=(0.035, 0.07)); count += 1
    return count


# ====================================================================== textures
def weathered_pine(shape, seed, along, nplanks, rng_np):
    h, w = shape
    a = np.zeros((h, w, 3), np.float32)
    ht = np.zeros((h, w), np.float32)
    return a, ht


def pine_strip(shape, seed, along):
    r = np.random.default_rng(seed)
    tone = r.uniform(0.9, 1.08)
    a, ht, pm = tk.wood(shape, seed, dark=PINE_D, light=PINE_L, rings=r.uniform(1.4, 3.0), along=along, figure=0.25)
    warm = r.uniform(-0.03, 0.03)
    a = a * tone + np.array([warm, 0, -warm], np.float32)
    return np.clip(a, 0, 1), ht


def add_knots(c, seed, n, along="y"):
    r = random.Random(seed)
    h, w = c.h, c.w
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for _ in range(n):
        cx, cy = r.uniform(0.05, 0.95) * w, r.uniform(0.05, 0.95) * h
        rx = r.uniform(0.004, 0.011) * max(w, h)
        ry = rx * r.uniform(1.3, 2.0)
        if along == "x":
            rx, ry = ry, rx
        d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
        core = np.clip(1 - d, 0, 1)
        ringm = np.clip(1 - np.abs(d - 1.0) / 0.5, 0, 1) * 0.5 + np.clip(1 - np.abs(d - 1.9) / 0.6, 0, 1) * 0.25
        c.paint(np.clip(core * 1.4, 0, 1), color=(0.22, 0.12, 0.06), rough=0.6)
        c.paint(ringm * 0.6, color=(0.42, 0.26, 0.12))
        c.ht += core * 1.2 - ringm * 0.3


def add_checks(c, seed, n, along="y", maxlen=0.35):
    """Drying cracks along the grain."""
    r = random.Random(seed)
    im = tk.new_mask(c.w, c.h)
    d = ImageDraw.Draw(im)
    for _ in range(n):
        x, y = r.uniform(0, c.w), r.uniform(0, c.h)
        L = r.uniform(0.03, maxlen) * max(c.w, c.h)
        pts = []
        for i in range(12):
            t = i / 11
            off = math.sin(t * r.uniform(2, 6) + r.uniform(0, 6)) * r.uniform(1, 5)
            pts.append((x + off, y + L * t) if along == "y" else (x + L * t, y + off))
        d.line(pts, fill=r.randint(140, 255), width=r.choice([1, 2, 2, 3, 4]))
    m = tk.blur(tk.mask_arr(im), 0.8, wrap=False)
    c.paint(m * 0.9, color=(0.13, 0.085, 0.05), rough=0.95)
    c.ht -= m * 3.0
    return m


def weather(c, seed, strength=0.5, along="y"):
    h, w = c.h, c.w
    an = (6, 1) if along == "y" else (1, 6)
    n1 = tk.fbm((h, w), 3, 1.8, seed + 1)
    n2 = tk.fbm((h, w), 14, 1.2, seed + 2, aniso=an)
    grey = tk.smoothstep(0.42, 0.85, n1 * 0.7 + n2 * 0.3) * strength
    lum = c.a.mean(axis=2, keepdims=True)
    silver = lum * np.array([0.92, 0.9, 0.86], np.float32) * 0.82 + 0.06
    c.a = c.a * (1 - grey[..., None]) + silver * grey[..., None]
    # water stains and grime
    st = tk.smoothstep(0.6, 0.9, tk.fbm((h, w), 5, 1.6, seed + 3))
    c.a *= (1 - 0.28 * st[..., None] * np.array([0.7, 0.9, 1.0], np.float32))
    fine = tk.fbm((h, w), 90, 0.4, seed + 4, aniso=an)
    c.a *= (0.93 + 0.14 * fine[..., None])
    c.ht += fine * 0.7
    c.r[:] = np.clip(0.72 + 0.15 * grey + 0.1 * (fine - 0.5), 0, 1)


def tex_top(texdir):
    S = 4096
    c = tk.Canvas(S, S)
    px = lambda x: int(round((x / TEXH * 0.5 + 0.5) * S))
    edges = [0] + [px(x) for x in XS[1:-1]] + [S]
    for i in range(len(edges) - 1):
        x0, x1 = edges[i], edges[i + 1]
        a, ht = pine_strip((S, x1 - x0), SEED + 31 * i, "y")
        c.a[:, x0:x1] = a
        c.ht[:, x0:x1] = ht * 0.9
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    wx = (xx / S * 2 - 1) * TEXH
    wy = (1 - yy / S * 2) * TEXH
    rad = np.sqrt(wx * wx + wy * wy)
    add_knots(c, SEED + 5, 16, "y")
    rim = tk.smoothstep(R * 0.72, R, rad)
    weather(c, SEED + 7, 0.62, along="y")
    lum = c.a.mean(axis=2, keepdims=True)
    c.a = c.a * (1 - 0.3 * rim[..., None]) + (lum * 0.8 + 0.05) * 0.3 * rim[..., None]
    add_checks(c, SEED + 9, 130, "y", 0.26)
    # rot creeping in from the rim, the snapped plank ends and the bitten-out chunks
    rot = tk.smoothstep(R * 0.86, R * 1.0, rad) * 0.7
    for (bx, by, br) in ((-0.20, 0.585, 0.11), (0.36, -0.50, 0.10), (0.565, 0.21, 0.09), (-0.585, -0.13, 0.08), (0.02, -0.605, 0.08), (-0.535, 0.27, 0.12), (0.535, -0.23, 0.12)):
        rot = np.maximum(rot, 1 - tk.smoothstep(br * 0.35, br, np.sqrt((wx - bx) ** 2 + (wy - by) ** 2)))
    lim = tk.new_mask(S, S)
    dl = ImageDraw.Draw(lim)
    for poly in RIM_LOSS:
        dl.polygon([((x / TEXH * 0.5 + 0.5) * S, (0.5 - y / TEXH * 0.5) * S) for x, y in poly.exterior.coords], fill=255)
    rot = np.maximum(rot, np.clip(tk.blur(tk.mask_arr(lim), S * 0.012, wrap=False) * 2.2, 0, 1))
    rot = np.clip(rot * (0.45 + 0.9 * tk.fbm((S, S), 10, 1.4, SEED + 21, aniso=(4, 1))), 0, 1)
    c.paint(rot * 0.62, color=(0.23, 0.17, 0.11), rough=0.95)
    c.ht -= rot * 0.8
    lichen = tk.smoothstep(0.66, 0.8, tk.fbm((S, S), 9, 1.3, SEED + 22)) * tk.smoothstep(R * 0.45, R * 0.95, rad)
    c.paint(lichen * 0.4, color=(0.52, 0.56, 0.42), rough=0.95)
    # plank joints: dark, dirty, a little mossy
    joint = np.zeros((S, S), np.float32)
    for i in range(1, len(XS) - 1):
        d = np.abs(wx - XS[i])
        joint = np.maximum(joint, 1 - tk.smoothstep(GAPS[i] / 2, GAPS[i] / 2 + 0.012, d))
    grime = joint * (0.5 + 0.5 * tk.fbm((S, S), 12, 1.3, SEED + 11))
    c.paint(grime * 0.6, color=(0.2, 0.15, 0.09), rough=0.9)
    moss = joint * tk.smoothstep(0.5, 0.75, tk.fbm((S, S), 6, 1.6, SEED + 12))
    c.paint(moss * 0.55, color=(0.3, 0.36, 0.16), rough=0.95)
    # nail heads where the planks are fixed to the drum, with rust weeping along the grain
    im = tk.new_mask(S, S)
    d = ImageDraw.Draw(im)
    streak = tk.new_mask(S, S)
    ds = ImageDraw.Draw(streak)
    rr_ = DR - DT / 2
    for i in range(len(XS) - 1):
        xm0, xm1 = max(XS[i], -R), min(XS[i + 1], R)
        for xn in (xm0 + (xm1 - xm0) * 0.27, xm0 + (xm1 - xm0) * 0.73):
            if abs(xn) < rr_:
                yn = math.sqrt(rr_ * rr_ - xn * xn)
                for s_ in (-1, 1):
                    X, Y = (xn / TEXH * 0.5 + 0.5) * S, (0.5 - s_ * yn / TEXH * 0.5) * S
                    d.ellipse((X - 9, Y - 9, X + 9, Y + 9), fill=255)
                    ds.ellipse((X - 14, Y - 60, X + 14, Y + 60), fill=120)
    nails = tk.blur(tk.mask_arr(im), 1.0, wrap=False)
    c.paint(tk.blur(tk.mask_arr(streak), 9, wrap=False) * 0.6, color=(0.42, 0.2, 0.08))
    c.paint(nails, color=(0.2, 0.1, 0.06), rough=0.7, metal=0.6)
    c.ht -= nails * 1.5
    # rust bleeding out from under the hub plate
    halo = (1 - tk.smoothstep(HUBR, HUBR + 0.05, rad)) * (0.5 + 0.5 * tk.fbm((S, S), 9, 1.4, SEED + 13))
    c.paint(halo * 0.5, color=(0.4, 0.2, 0.09))
    # ---- the burned carvings, straight from the sketch
    m, hubf, rimf = spool_carve.extract(S)
    core = tk.blur(m, 0.7, wrap=False)
    scorch = np.clip(tk.blur(m, 7, wrap=False) * 1.7, 0, 1)
    scorch2 = np.clip(tk.blur(m, 22, wrap=False) * 1.5, 0, 1)
    c.paint(scorch2 * 0.38, color=(0.43, 0.25, 0.11))
    c.paint(scorch * 0.78, color=(0.22, 0.105, 0.045), rough=0.85)
    grainshow = 0.82 + 0.18 * tk.fbm((S, S), 120, 0.4, SEED + 15, aniso=(8, 1))
    char = np.array([0.045, 0.03, 0.022], np.float32) * grainshow[..., None] * 1.3
    c.paint(core * 0.97, color=char, rough=0.92)
    c.ht -= core * 4.2 + scorch * 1.0
    c.r -= core * 0.0
    Image.fromarray((m * 255).astype(np.uint8)).save(os.path.join(os.path.dirname(texdir), "carvings_mask.png"))
    c.save(texdir, f"{ASSET}_Top", nstrength=3.0, ao_strength=0.8, wrap=False, ao_sigma=5)


def tex_wood(texdir):
    S = 2048
    c = tk.Canvas(S, S)
    cuts = [0, 660, 1380, S]
    for i in range(3):
        a, ht = pine_strip((cuts[i + 1] - cuts[i], S), SEED + 200 + i, "x")
        c.a[cuts[i]:cuts[i + 1]] = a
        c.ht[cuts[i]:cuts[i + 1]] = ht * 0.9
    add_knots(c, SEED + 205, 7, "x")
    weather(c, SEED + 207, 0.8, along="x")
    add_checks(c, SEED + 209, 80, "x", 0.3)
    rotn = tk.smoothstep(0.52, 0.8, tk.fbm((S, S), 4, 1.6, SEED + 211, aniso=(1, 3)))
    c.paint(rotn * 0.5, color=(0.22, 0.16, 0.1), rough=0.95)
    mossn = tk.smoothstep(0.62, 0.8, tk.fbm((S, S), 7, 1.4, SEED + 212))
    c.paint(mossn * 0.4, color=(0.3, 0.36, 0.17), rough=0.95)
    for y in cuts[1:-1]:
        c.a[y - 2:y + 3] *= 0.45
        c.ht[y - 2:y + 3] -= 2
    c.save(texdir, f"{ASSET}_Wood", nstrength=3.0, ao_strength=0.6, ao_sigma=4)


def tex_metal(texdir):
    S = 1024
    c = tk.Canvas(S, S, base=(0.3, 0.14, 0.07), rough=0.85, metal=0.35)
    n = tk.fbm(S, 5, 1.6, SEED + 300)
    f = tk.fbm(S, 40, 0.9, SEED + 301)
    c.paint(tk.smoothstep(0.35, 0.7, n) * 0.8, color=(0.45, 0.22, 0.08))
    c.paint(tk.smoothstep(0.6, 0.85, f) * 0.7, color=(0.14, 0.09, 0.07), rough=0.7, metal=0.8)
    steel = tk.smoothstep(0.7, 0.9, tk.fbm(S, 8, 1.4, SEED + 302))
    c.paint(steel * 0.6, color=(0.2, 0.2, 0.22), rough=0.55, metal=0.95)
    c.a *= (0.8 + 0.4 * f[..., None])
    c.ht[:] = f * 2.5 - tk.smoothstep(0.75, 0.92, tk.fbm(S, 60, 0.5, SEED + 303)) * 3
    c.save(texdir, f"{ASSET}_Metal", nstrength=3.0, ao_strength=0.5, ao_sigma=3)


def tex_vines(texdir):
    S = 1024
    C = 256
    V_ = tk.Canvas(S, S, base=(0.2, 0.25, 0.1), rough=0.7)

    def put(ci, c):
        V_.stamp(c, (ci % 4) * C, (ci // 4) * C)
    for i, colr in enumerate(((0.22, 0.27, 0.11), (0.27, 0.19, 0.10), (0.20, 0.16, 0.12), (0.3, 0.3, 0.15))):
        c = tk.Canvas(C, C, base=colr, rough=0.8)
        b = tk.fbm((C, C), 40, 0.5, SEED + 400 + i, aniso=(12, 1))
        c.a *= (0.65 + 0.7 * b[..., None])
        c.ht[:] = b * 3
        put(i, c)
    leafcols = [((0.16, 0.30, 0.09), None, 0.0), ((0.20, 0.34, 0.10), None, 0.0), ((0.13, 0.24, 0.08), None, 0.1),
                ((0.38, 0.40, 0.10), (0.5, 0.42, 0.1), 0.35), ((0.46, 0.42, 0.10), (0.55, 0.36, 0.08), 0.5),
                ((0.50, 0.38, 0.09), (0.36, 0.2, 0.07), 0.7), ((0.36, 0.22, 0.09), (0.25, 0.14, 0.06), 0.9), ((0.28, 0.17, 0.08), (0.18, 0.11, 0.06), 1.0)]
    yy, xx = np.mgrid[0:C, 0:C].astype(np.float32)
    lx = (xx / C - 0.5) * 1.2
    ly = (1 - yy / C) * 1.14 - 0.12
    tips = [(0, 1.0), (0.56, 0.5), (-0.56, 0.5), (0.48, -0.02), (-0.48, -0.02)]
    for i, (c0, c1, dying) in enumerate(leafcols):
        c = tk.Canvas(C, C, base=c0, rough=0.5 + 0.35 * dying)
        n = tk.fbm((C, C), 6, 1.5, SEED + 420 + i)
        c.a *= (0.78 + 0.44 * n[..., None])
        if c1 is not None:
            edge = tk.smoothstep(0.25, 0.75, np.sqrt(lx * lx + (ly - 0.38) ** 2) / 0.6 + (n - 0.5) * 0.6)
            c.paint(edge * (0.4 + 0.5 * dying), color=c1)
            spots = tk.smoothstep(0.72, 0.85, tk.fbm((C, C), 16, 1.0, SEED + 440 + i))
            c.paint(spots * dying * 0.9, color=(0.2, 0.12, 0.05))
        im = tk.new_mask(C, C)
        d = ImageDraw.Draw(im)
        P = lambda x, y: ((x / 1.2 + 0.5) * C, (1 - (y + 0.12) / 1.14) * C)
        for (tx, ty) in tips:
            d.line((*P(0, 0.02), *P(tx * 0.5, ty * 0.5 + 0.03), *P(tx * 0.95, ty * 0.95)), fill=255, width=3, joint="curve")
            for k in (0.35, 0.6):
                bx, by = tx * k, ty * k
                d.line((*P(bx, by), *P(bx + ty * 0.12, by - tx * 0.12 + 0.05)), fill=200, width=1)
                d.line((*P(bx, by), *P(bx - ty * 0.12, by + tx * 0.12 + 0.05)), fill=200, width=1)
        vein = tk.blur(tk.mask_arr(im), 0.7, wrap=False)
        vcol = tuple(min(1, v * 1.7 + 0.08) for v in c0)
        c.paint(vein * 0.7, color=vcol)
        c.ht[:] = -vein * 2 + n
        put(4 + i, c)
    V_.save(texdir, f"{ASSET}_Vines", nstrength=2.5, ao_strength=0.4, wrap=False, ao_sigma=2)


def mats(texdir):
    det = "T_Detail_WoodGrain_N|10|0.5"
    return [mk.make_mat(f"M_{ASSET}_CarvedFace", texdir, f"{ASSET}_Top", roughness=0.75, detail=det),
            mk.make_mat(f"M_{ASSET}_Wood", texdir, f"{ASSET}_Wood", roughness=0.75, detail=det),
            mk.make_mat(f"M_{ASSET}_RustedSteel", texdir, f"{ASSET}_Metal", roughness=0.8),
            mk.make_mat(f"M_{ASSET}_Vines", texdir, f"{ASSET}_Vines", roughness=0.6)]


DESC = ("The Spool. A decrepit wooden cable reel standing on one flange. The upper face carries the initials and signatures from carvings_top, burned and cut into the planks; "
        "the scribbled centre of the sketch is the rusted hub plate. Plank ends are snapped and splintered, staves and whole chunks are missing, and ivy grows out of every crack.")

if __name__ == "__main__":
    d = pl.asset_dir(ASSET)
    texdir = os.path.join(d, "textures")
    mk.clear_scene()
    if TEX:
        which = os.environ.get("ONLY", "top,wood,metal,vines").split(",")
        if "top" in which: tex_top(texdir)
        if "wood" in which: tex_wood(texdir)
        if "metal" in which: tex_metal(texdir)
        if "vines" in which: tex_vines(texdir)
    mb, col = build(ASSET, texdir)
    pl.finish(ASSET, mb, mats(texdir), col, desc=DESC, lod_ratios=(0.38, 0.12), details=("T_Detail_WoodGrain_N",), sharp_deg=38)
