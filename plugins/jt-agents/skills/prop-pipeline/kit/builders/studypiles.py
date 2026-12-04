"""Seven scattered study piles.  usage: python studypiles.py 1 [2 ... 7]"""
import sys, os, math, random
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl, pagekit as pk
import bpy
from mathutils import Vector, Matrix

TEX = os.environ.get("NOTEX") != "1"
PAPERS, BOOKS, PROPS, SCREENS, FLAME = 0, 1, 2, 3, 4
PW, PH = 682, 1024           # paper panel: 6 x 2 in a 4096x2048 atlas
NAMES = {1: "ScribesCorner", 2: "NightShift", 3: "HerbalistsDesk", 4: "SignalAndVellum", 5: "PaintersNotes", 6: "ArchivistsPile", 7: "LateStudyGroup"}
DESC = {
    1: "Candles, quill and inkwell, loose notes and a short stack of books.",
    2: "Two glowing cyberpunk screens, a media player with its cable, notes, a candle and one odd plant.",
    3: "Three potted plants in unnatural colours, paint-splotched papers, quills and a book stack.",
    4: "A boxy retro-future monitor, a media player, data cartridges, a book stack and a candle cluster.",
    5: "Paint-splattered sheets everywhere, feathers, a jar plant and guttering candles.",
    6: "Three book stacks, annotated papers, a quill, a candle and a small screen left running.",
    7: "A whole group's leavings: book stacks, plants, a screen, a media player, candles, papers and quills.",
}
# cells of the 8x8 props atlas
WAX0, WAX1, WAX2, WAX3, BRASS, IRON, STEEL, COPPER, TERRA, GLAZE0, GLAZE1, SOIL = range(12)
LEAF0 = 12
FEATH0 = 18
PLASTIC, PLASTIC2, RUBBER, GRILLE, INK, WICK, BUTTONS, STICKER, WOODC, CORK, GLASS = range(21, 32)


def cu(ci, s, t, pad=0.07):
    c, r = ci % 8, ci // 8
    s = pad + (1 - 2 * pad) * min(1, max(0, s))
    t = pad + (1 - 2 * pad) * min(1, max(0, t))
    return ((c + s) / 8, 1 - (r + t) / 8)


def to_cell(sub, ci, mat=PROPS, norm=True):
    """Remap a sub-mesh's uvs into one atlas cell (uvs wrapped into 0..1 first)."""
    us = [u for f in sub.uvs for (u, v) in f]
    vs = [v for f in sub.uvs for (u, v) in f]
    u0, u1 = (min(us), max(us)) if us else (0, 1)
    v0, v1 = (min(vs), max(vs)) if vs else (0, 1)
    du, dv = (u1 - u0) or 1, (v1 - v0) or 1
    sub.uvs = [[cu(ci, (u - u0) / du, (v - v0) / dv) for (u, v) in f] for f in sub.uvs]
    sub.mats = [mat] * len(sub.mats)
    return sub


def paper_uv(i, s, t, pad=0.01):
    c, r = i % 6, i // 6
    s = pad + (1 - 2 * pad) * s
    t = pad + (1 - 2 * pad) * t
    return ((c + s) / 6, 1 - (r + t) / 2)


def book_uv(i, s, t, a, b):
    c, r = i % 6, i // 6
    s = a + (b - a) * (0.02 + 0.96 * s)
    t = 0.015 + 0.97 * t
    return ((c + s) / 6, 1 - (r + t) / 2)


def screen_uv(i, s, t, pad=0.004):
    c, r = i % 2, i // 2
    s = pad + (1 - 2 * pad) * s
    t = pad + (1 - 2 * pad) * t
    return ((c + s) / 2, 1 - (r + t) / 2)


def add_quad(mb, P, uv, mat, want):
    n = (P[1] - P[0]).cross(P[3] - P[0])
    if n.dot(want) < 0:
        P = [P[0], P[3], P[2], P[1]]
        uv = [uv[0], uv[3], uv[2], uv[1]]
    mb.add(P, [(0, 1, 2, 3)], [uv], mat)


def two_sided_grid(pts, uv_top, uv_bot, mat_top, mat_bot=None, thick=0.0004):
    """pts[i][j] grid of Vectors (i along, j across). Makes a thin two-sided sheet."""
    mb = mk.MB()
    ni, nj = len(pts), len(pts[0])
    for i in range(ni - 1):
        for j in range(nj - 1):
            P = [pts[i][j], pts[i][j + 1], pts[i + 1][j + 1], pts[i + 1][j]]
            n = (P[1] - P[0]).cross(P[3] - P[0])
            if n.length < 1e-12:
                continue
            n.normalize()
            mb.add(P, [(0, 1, 2, 3)], [[uv_top(i, j), uv_top(i, j + 1), uv_top(i + 1, j + 1), uv_top(i + 1, j)]], mat_top)
            Q = [p - n * thick for p in P]
            mb.add([Q[0], Q[3], Q[2], Q[1]], [(0, 1, 2, 3)], [[uv_bot(i, j), uv_bot(i + 1, j), uv_bot(i + 1, j + 1), uv_bot(i, j + 1)]], mat_bot if mat_bot is not None else mat_top)
    return mb


# ====================================================================== items (each returns MB in local space, base at z=0)
def paper_sheet(w, h, page, rng, curl=0.012):
    n = 6
    cx, cy = rng.choice([-1, 1]), rng.choice([-1, 1])
    amt = rng.uniform(0.2, 1.0) * curl
    pts = []
    for i in range(n + 1):
        row = []
        for j in range(n + 1):
            x, y = -w / 2 + w * j / n, -h / 2 + h * i / n
            d = max(0.0, (x * cx / (w / 2) + y * cy / (h / 2)) - 0.9)
            z = amt * d * d * 4 + 0.0006 * math.sin(x * 40 + y * 31)
            row.append(Vector((x, y, z + 0.0005)))
        pts.append(row)
    # page top (t=0) at +y so that text reads from -y
    return two_sided_grid(pts, lambda i, j: paper_uv(page, j / n, 1 - i / n), lambda i, j: paper_uv(page, 0.02 + 0.03 * j / n, 0.02 + 0.03 * i / n), PAPERS)


def crumpled_ball(r, page, rng):
    mb = mk.MB()
    sub = mk.MB()
    mk.uvsphere(sub, r, (0, 0, r * 0.9), PAPERS, segs=10, rings=7)
    for i, v in enumerate(sub.verts):
        d = (v - Vector((0, 0, r * 0.9)))
        k = 1 + rng.uniform(-0.22, 0.22)
        sub.verts[i] = Vector((0, 0, r * 0.9)) + d * k
    sub.uvs = [[paper_uv(page, 0.2 + 0.6 * (u % 1), 0.2 + 0.6 * min(1, abs(v) / (math.pi * r))) for (u, v) in f] for f in sub.uvs]
    mb.merge(sub)
    return mb


def candle(h, r, wax, holder, lit, rng):
    mb = mk.MB()
    z0 = 0.0
    if holder == "dish":
        sub = mk.MB()
        R = r * 3.2
        prof = [(0.0, 0.0), (R * 0.7, 0.0), (R * 0.95, 0.004), (R, 0.012), (R * 0.97, 0.014), (R * 0.9, 0.008), (r * 1.5, 0.006), (r * 1.4, 0.03), (r * 1.15, 0.032), (r * 1.1, 0.012), (0.0, 0.012)]
        mk.lathe(sub, prof, PROPS, segments=24, cap=False)
        mb.merge(to_cell(sub, BRASS))
        sub = mk.MB()
        mk.torus(sub, 0.014, 0.0028, (R + 0.008, 0, 0.012), PROPS, segs=16, rsegs=6, rot=mk.rotx(90))
        mb.merge(to_cell(sub, BRASS))
        z0 = 0.012
    elif holder == "stick":
        sub = mk.MB()
        prof = [(0.0, 0.0), (r * 2.6, 0.0), (r * 2.7, 0.006), (r * 1.6, 0.014), (r * 0.9, 0.03), (r * 0.7, 0.07), (r * 1.2, 0.09), (r * 0.8, 0.11), (r * 1.9, 0.135), (r * 2.0, 0.142), (r * 1.2, 0.145), (0.0, 0.14)]
        mk.lathe(sub, prof, PROPS, segments=20, cap=False)
        mb.merge(to_cell(sub, IRON if rng.random() < 0.5 else BRASS))
        z0 = 0.14
    else:   # wax puddle
        sub = mk.MB()
        prof = [(0.0, 0.0), (r * 2.2, 0.0), (r * 2.0, 0.003), (r * 1.2, 0.005), (0.0, 0.005)]
        mk.lathe(sub, prof, PROPS, segments=16, cap=False, rmod=lambda a, j, rr: rr * (1 + 0.18 * math.sin(a * 3 + 1) + 0.1 * math.sin(a * 5)))
        mb.merge(to_cell(sub, wax))
    sub = mk.MB()
    ph = rng.uniform(0, 6)
    prof = [(0.0, z0), (r, z0), (r, z0 + h * 0.5), (r * 0.99, z0 + h - 0.004), (r * 0.9, z0 + h), (r * 0.55, z0 + h - 0.004), (0.0, z0 + h - 0.006)]
    mk.lathe(sub, prof, PROPS, segments=16, cap=False, rmod=lambda a, j, rr: rr * (1 + (0.08 * math.sin(a * 2 + ph) if j in (3, 4) else 0.0)))
    mb.merge(to_cell(sub, wax))
    for k in range(rng.randint(2, 5)):   # drips
        a = rng.uniform(0, math.tau)
        L = rng.uniform(0.15, 0.6) * h
        sub = mk.MB()
        p0 = Vector((math.cos(a) * r, math.sin(a) * r, z0 + h - 0.003))
        mk.capsule(sub, p0, p0 - Vector((0, 0, L)), r * 0.16, r * 0.24, PROPS, segs=6, rings=3)
        mb.merge(to_cell(sub, wax))
    sub = mk.MB()
    mk.tube(sub, [Vector((0, 0, z0 + h - 0.006)), Vector((0.0006, 0, z0 + h + 0.004)), Vector((0.002, 0.0005, z0 + h + 0.009))], 0.0009, PROPS, segs=5)
    mb.merge(to_cell(sub, WICK))
    if lit:
        fl = mk.MB()
        fh = rng.uniform(0.022, 0.032)
        prof = [(0.0, 0.0), (0.0035, 0.002), (0.0052, 0.007), (0.0042, 0.013), (0.0018, fh * 0.75), (0.0, fh)]
        mk.lathe(fl, prof, FLAME, segments=8, center=(0.0015, 0, z0 + h + 0.006), cap=False)
        mb.merge(fl)
    return mb


def inkwell(rng):
    mb = mk.MB()
    sub = mk.MB()
    prof = [(0.0, 0.0), (0.026, 0.0), (0.03, 0.004), (0.031, 0.022), (0.024, 0.034), (0.013, 0.038), (0.012, 0.046), (0.015, 0.048), (0.015, 0.051), (0.0095, 0.051), (0.0095, 0.04), (0.0, 0.04)]
    mk.lathe(sub, prof, PROPS, segments=20, cap=False)
    mb.merge(to_cell(sub, INK))
    sub = mk.MB()
    mk.lathe(sub, [(0.0094, 0.0405), (0.0, 0.0405)], PROPS, segments=12, cap=False)
    mb.merge(to_cell(sub, WICK))
    return mb


def feather(L, cell, rng, quill_cell=None):
    """Feather lying roughly flat along +X with the vane rising slightly."""
    n = 18
    curve = rng.uniform(-0.25, 0.25)
    lift = rng.uniform(0.004, 0.012)
    sp = []
    for i in range(n + 1):
        t = i / n
        x = L * t
        y = curve * L * t * t
        z = 0.002 + lift * math.sin(t * math.pi * 0.9)
        sp.append(Vector((x, y, z)))
    q0 = 0.22
    gaps = sorted(rng.sample(range(int(n * q0) + 2, n - 2), 3))
    pts = []
    for i in range(n + 1):
        t = i / n
        if t < q0:
            wl = wr = 0.0
        else:
            u = (t - q0) / (1 - q0)
            env = math.sin(u * math.pi) ** 0.55 * (1 - 0.35 * u)
            wl = L * 0.085 * env
            wr = L * 0.06 * env
            if i in gaps:
                wl *= rng.uniform(0.3, 0.7)
        tang = (sp[min(n, i + 1)] - sp[max(0, i - 1)]).normalized()
        side = Vector((-tang.y, tang.x, 0)).normalized()
        sweepb = tang * (L * 0.03)
        pts.append([sp[i] + side * wl + sweepb * (1 if wl else 0) + Vector((0, 0, wl * 0.18)), sp[i], sp[i] - side * wr + sweepb * (1 if wr else 0) + Vector((0, 0, wr * 0.18))])
    mb = two_sided_grid(pts, lambda i, j: cu(cell, j / 2, 1 - i / n, 0.04), lambda i, j: cu(cell, j / 2, 1 - i / n, 0.04), PROPS, thick=0.0003)
    sub = mk.MB()
    mk.tube(sub, sp, 0.0016, PROPS, segs=6, caps=True, scale_fn=lambda t: (max(0.15, 1 - 0.85 * t), max(0.15, 1 - 0.85 * t)))
    mb.merge(to_cell(sub, quill_cell if quill_cell is not None else WAX0))
    return mb


def leaf(l, w, cell, droop=0.3, fold=0.25, n=6, tip=0.0):
    pts = []
    for i in range(n + 1):
        t = i / n
        env = math.sin(t * math.pi) ** 0.7 * (1 - 0.25 * t) if t > 0 else 0.0
        if i == 0:
            env = 0.12
        ww = w / 2 * env
        y = l * t * math.cos(droop * t)
        z = l * 0.22 * math.sin(t * math.pi * 0.5) - l * droop * t * t * 0.55
        zz = ww * fold
        pts.append([Vector((-ww, y, z + zz)), Vector((0, y, z)), Vector((ww, y, z + zz))])
    return two_sided_grid(pts, lambda i, j: cu(cell, j / 2, 1 - i / n, 0.05), lambda i, j: cu(cell, j / 2, 1 - i / n, 0.05), PROPS, thick=0.0005)


def pot(mb, R, H, cell, rng, style=0):
    sub = mk.MB()
    if style == 0:
        prof = [(0.0, 0.0), (R * 0.68, 0.0), (R * 0.7, 0.004), (R * 0.95, H * 0.86), (R * 1.06, H * 0.87), (R * 1.08, H), (R * 0.96, H), (R * 0.93, H * 0.9), (0.0, H * 0.9)]
    elif style == 1:
        prof = [(0.0, 0.0), (R * 0.6, 0.0), (R * 0.85, H * 0.15), (R * 1.05, H * 0.5), (R * 0.92, H * 0.85), (R * 0.8, H * 0.95), (R * 0.86, H), (R * 0.76, H), (R * 0.72, H * 0.92), (0.0, H * 0.92)]
    else:   # jar
        prof = [(0.0, 0.0), (R * 0.9, 0.0), (R, H * 0.05), (R, H * 0.8), (R * 0.82, H * 0.92), (R * 0.82, H), (R * 0.74, H), (R * 0.74, H * 0.9), (0.0, H * 0.9)]
    mk.lathe(sub, prof, PROPS, segments=24, cap=False)
    mb.merge(to_cell(sub, cell))
    sub = mk.MB()
    top = prof[-2][0]
    mk.lathe(sub, [(0.0, H * 0.88), (top * 0.6, H * 0.885), (top + 0.001, H * 0.86)][::-1], PROPS, segments=16, cap=False)
    mb.merge(to_cell(sub, SOIL))
    if style != 2 and rng.random() < 0.7:   # saucer
        sub = mk.MB()
        mk.lathe(sub, [(0.0, -0.0), (R * 0.9, 0.0), (R * 1.05, 0.012), (R * 1.0, 0.012), (R * 0.85, 0.005), (0.0, 0.005)], PROPS, segments=20, cap=False)
        mb.merge(to_cell(sub, cell))
    return H * 0.88


def plant(kind, rng, pot_cell, leaves):
    """leaves: list of leaf cell indices."""
    mb = mk.MB()
    R = rng.uniform(0.05, 0.085)
    H = R * rng.uniform(1.3, 1.9)
    z = pot(mb, R, H, pot_cell, rng, style=rng.choice([0, 1, 2]) if kind != "jar" else 2)
    if kind == "rosette":
        k = 0
        for layer in range(4):
            cnt = 5 + layer * 2
            for i in range(cnt):
                a = math.tau * i / cnt + layer * 0.6
                l = R * (0.7 + 0.45 * layer) * rng.uniform(0.9, 1.1)
                lm = leaf(l, l * 0.42, leaves[layer % len(leaves)], droop=0.25 + 0.3 * layer, fold=0.35, n=5)
                tilt = 70 - layer * 20
                mb.merge(lm, Matrix.Translation((0, 0, z)) @ mk.rotz(math.degrees(a)) @ mk.rotx(tilt))
    elif kind == "broad":
        for i in range(rng.randint(5, 8)):
            a = rng.uniform(0, math.tau)
            hh = rng.uniform(0.12, 0.3)
            out = rng.uniform(0.04, 0.14)
            p0 = Vector((math.cos(a) * R * 0.2, math.sin(a) * R * 0.2, z))
            p3 = Vector((math.cos(a) * out, math.sin(a) * out, z + hh))
            path = mk.bezier(p0, p0 + Vector((0, 0, hh * 0.5)), p3 - Vector((math.cos(a) * out * 0.6, math.sin(a) * out * 0.6, -hh * 0.1)), p3, 8)
            sub = mk.MB()
            mk.tube(sub, path, 0.0028, PROPS, segs=6, caps=False)
            mb.merge(to_cell(sub, leaves[-1]))
            l = rng.uniform(0.09, 0.16)
            lm = leaf(l, l * rng.uniform(0.55, 0.8), leaves[i % len(leaves)], droop=rng.uniform(0.5, 1.1), fold=0.18, n=7)
            mb.merge(lm, Matrix.Translation(p3) @ mk.rotz(math.degrees(a) - 90) @ mk.rotx(rng.uniform(5, 35)))
    elif kind == "spike":
        for i in range(rng.randint(14, 22)):
            a = rng.uniform(0, math.tau)
            l = rng.uniform(0.15, 0.36)
            lm = leaf(l, l * 0.09, leaves[i % len(leaves)], droop=rng.uniform(0.2, 0.9), fold=0.5, n=6)
            mb.merge(lm, Matrix.Translation((math.cos(a) * R * 0.3, math.sin(a) * R * 0.3, z)) @ mk.rotz(math.degrees(a) - 90) @ mk.rotx(rng.uniform(55, 85)))
    else:   # bulbs on stalks ("jar" / "orb")
        for i in range(rng.randint(3, 6)):
            a = rng.uniform(0, math.tau)
            hh = rng.uniform(0.1, 0.26)
            out = rng.uniform(0.01, 0.08)
            p0 = Vector((math.cos(a) * R * 0.2, math.sin(a) * R * 0.2, z))
            p3 = Vector((math.cos(a) * out, math.sin(a) * out, z + hh))
            path = mk.bezier(p0, p0 + Vector((0, 0, hh * 0.6)), p3 + Vector((0, 0, -hh * 0.2)), p3, 8)
            sub = mk.MB()
            mk.tube(sub, path, 0.0022, PROPS, segs=6, caps=False)
            mb.merge(to_cell(sub, leaves[-1]))
            sub = mk.MB()
            rr = rng.uniform(0.012, 0.022)
            mk.uvsphere(sub, rr, p3 + Vector((0, 0, rr * 0.7)), PROPS, segs=10, rings=7, scale=(1, 1, 1.25))
            mb.merge(to_cell(sub, leaves[i % len(leaves)]))
            for j in range(2):
                lm = leaf(0.07, 0.03, leaves[(i + 1) % len(leaves)], droop=0.6, fold=0.3, n=4)
                mb.merge(lm, Matrix.Translation(path[3 + j * 2]) @ mk.rotz(math.degrees(a) + 90 + 180 * j) @ mk.rotx(40))
    return mb, R * 1.15


def screen_flat(w, h, si, rng, tilt=None):
    """Thin panel monitor on a kick-stand. Faces -Y."""
    mb = mk.MB()
    t = 0.018
    tilt = rng.uniform(8, 18) if tilt is None else tilt
    body = mk.MB()
    sub = mk.MB()
    mk.cbox(sub, (w + 0.024, t, h + 0.024), (0, 0, 0), PROPS, chamfer=0.004, segments=2)
    body.merge(to_cell(sub, PLASTIC))
    P = [Vector((-w / 2, -t / 2 - 0.0006, -h / 2)), Vector((w / 2, -t / 2 - 0.0006, -h / 2)), Vector((w / 2, -t / 2 - 0.0006, h / 2)), Vector((-w / 2, -t / 2 - 0.0006, h / 2))]
    add_quad(body, P, [screen_uv(si, 0, 1), screen_uv(si, 1, 1), screen_uv(si, 1, 0), screen_uv(si, 0, 0)], SCREENS, Vector((0, -1, 0)))
    # rear housing, vents, antenna, side buttons
    sub = mk.MB()
    mk.cbox(sub, (w * 0.5, 0.03, h * 0.5), (0, t / 2 + 0.012, 0), PROPS, chamfer=0.006)
    body.merge(to_cell(sub, PLASTIC2))
    sub = mk.MB()
    for i in range(5):
        mk.cbox(sub, (w * 0.4, 0.004, 0.006), (0, t / 2 + 0.028, -h * 0.18 + i * h * 0.09), PROPS, chamfer=0.001)
    body.merge(to_cell(sub, GRILLE))
    sub = mk.MB()
    for i in range(4):
        mk.cbox(sub, (0.006, 0.01, 0.014), (w / 2 + 0.013, 0, h * 0.3 - i * 0.026), PROPS, chamfer=0.0015)
    body.merge(to_cell(sub, BUTTONS))
    sub = mk.MB()
    mk.tube(sub, [Vector((w * 0.38, t / 2 + 0.01, h / 2)), Vector((w * 0.42, t / 2 + 0.02, h / 2 + 0.16))], 0.002, PROPS, segs=6)
    mk.uvsphere(sub, 0.005, (w * 0.42, t / 2 + 0.02, h / 2 + 0.16), PROPS, segs=8, rings=6)
    body.merge(to_cell(sub, STEEL))
    zc = (h + 0.024) / 2 * math.cos(math.radians(tilt)) + 0.004
    M = Matrix.Translation((0, 0, zc)) @ mk.rotx(-tilt)
    mb.merge(body, M)
    # kick-stand
    sub = mk.MB()
    top = M @ Vector((0, t / 2 + 0.02, h * 0.1))
    for sx in (-1, 1):
        mk.tube(sub, [top + Vector((sx * w * 0.12, 0, 0)), Vector((sx * w * 0.2, top.y + 0.16, 0.004))], 0.005, PROPS, segs=8)
    mk.tube(sub, [Vector((-w * 0.2, top.y + 0.16, 0.004)), Vector((w * 0.2, top.y + 0.16, 0.004))], 0.005, PROPS, segs=8)
    mb.merge(to_cell(sub, STEEL))
    return mb


def screen_crt(s, si, rng):
    """Chunky retro-future monitor cube. Faces -Y."""
    mb = mk.MB()
    w, h, d = s, s * 0.78, s * 0.8
    sub = mk.MB()
    mk.cbox(sub, (w, d, h), (0, 0, h / 2 + 0.012), PROPS, chamfer=0.016, segments=3)
    mb.merge(to_cell(sub, PLASTIC2))
    sub = mk.MB()
    mk.cbox(sub, (w * 0.9, 0.02, h * 0.82), (0, -d / 2 - 0.004, h / 2 + 0.03), PROPS, chamfer=0.008, segments=2)
    mb.merge(to_cell(sub, PLASTIC))
    sw, sh = w * 0.78, h * 0.62
    zc = h / 2 + 0.05
    n = 6
    y0 = -d / 2 - 0.0146
    for i in range(n):
        for j in range(n):
            def P(a, b):
                x = -sw / 2 + sw * a / n
                z = zc - sh / 2 + sh * b / n
                bulge = 0.006 * (1 - (2 * a / n - 1) ** 2) * (1 - (2 * b / n - 1) ** 2)
                return Vector((x, y0 - bulge, z))
            add_quad(mb, [P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)],
                     [screen_uv(si, i / n, 1 - j / n), screen_uv(si, (i + 1) / n, 1 - j / n), screen_uv(si, (i + 1) / n, 1 - (j + 1) / n), screen_uv(si, i / n, 1 - (j + 1) / n)],
                     SCREENS, Vector((0, -1, 0)))
    sub = mk.MB()
    for i in range(3):
        mk.lathe(sub, [(0.0, 0.0), (0.011, 0.0), (0.011, 0.008), (0.008, 0.012), (0.0, 0.012)], PROPS, segments=12, center=(w * 0.3 - i * 0.034, -d / 2 - 0.014, 0.05),
                 axis_rot=mk.rotx(90), cap=False)
    mb.merge(to_cell(sub, STEEL))
    sub = mk.MB()
    for i in range(7):
        mk.cbox(sub, (0.006, d * 0.5, 0.008), (w / 2 + 0.001, 0, h * 0.3 + i * 0.022), PROPS, chamfer=0.001)
        mk.cbox(sub, (0.006, d * 0.5, 0.008), (-w / 2 - 0.001, 0, h * 0.3 + i * 0.022), PROPS, chamfer=0.001)
    mb.merge(to_cell(sub, GRILLE))
    sub = mk.MB()
    for sx in (-1, 1):
        for sy in (-1, 1):
            mk.lathe(sub, [(0.0, 0.0), (0.016, 0.0), (0.018, 0.006), (0.014, 0.012), (0.0, 0.012)], PROPS, segments=10, center=(sx * w * 0.36, sy * d * 0.34, 0), cap=False)
    mb.merge(to_cell(sub, RUBBER))
    sub = mk.MB()
    mk.tube(sub, [Vector((-w * 0.3, d / 2, h + 0.01)), Vector((-w * 0.5, d / 2 + 0.03, h + 0.22))], 0.002, PROPS, segs=6)
    mk.tube(sub, [Vector((-w * 0.2, d / 2, h + 0.01)), Vector((-w * 0.02, d / 2 + 0.03, h + 0.25))], 0.002, PROPS, segs=6)
    mb.merge(to_cell(sub, STEEL))
    sub = mk.MB()
    mk.cbox(sub, (0.07, 0.001, 0.035), (-w * 0.28, -d / 2 - 0.0146, 0.05), PROPS, chamfer=0.0)
    mb.merge(to_cell(sub, STICKER))
    return mb


def cable(mb, p0, p1, rng, r=0.0028, sag=0.0):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    side = Vector((-d.y, d.x, 0)).normalized() * d.length * rng.uniform(-0.35, 0.35)
    path = mk.bezier(p0, p0 + d * 0.3 + side + Vector((0, 0, -p0.z * 0.9)), p0 + d * 0.7 - side * 0.6 + Vector((0, 0, -p0.z)), p1, 20)
    path = [Vector((p.x, p.y, max(r, p.z))) for p in path]
    sub = mk.MB()
    mk.tube(sub, path, r, PROPS, segs=6, caps=True)
    mb.merge(to_cell(sub, RUBBER))


def media_player(si, rng):
    """Handheld deck lying flat (display faces up). ~0.16 x 0.10 x 0.03."""
    mb = mk.MB()
    w, d, h = 0.165, 0.105, 0.03
    sub = mk.MB()
    mk.cbox(sub, (w, d, h), (0, 0, h / 2), PROPS, chamfer=0.006, segments=3)
    mb.merge(to_cell(sub, PLASTIC))
    sub = mk.MB()
    mk.cbox(sub, (w * 0.94, d * 0.5, 0.002), (0, d * 0.19, h + 0.0006), PROPS, chamfer=0.0008)
    mb.merge(to_cell(sub, PLASTIC2))
    dw, dd = w * 0.5, d * 0.36
    cx, cy = -w * 0.18, d * 0.19
    P = [Vector((cx - dw / 2, cy - dd / 2, h + 0.0018)), Vector((cx + dw / 2, cy - dd / 2, h + 0.0018)), Vector((cx + dw / 2, cy + dd / 2, h + 0.0018)), Vector((cx - dw / 2, cy + dd / 2, h + 0.0018))]
    add_quad(mb, P, [screen_uv(si, 0, 1), screen_uv(si, 1, 1), screen_uv(si, 1, 0), screen_uv(si, 0, 0)], SCREENS, Vector((0, 0, 1)))
    sub = mk.MB()
    mk.lathe(sub, [(0.0, 0.0), (0.02, 0.0), (0.02, 0.006), (0.017, 0.008), (0.006, 0.008), (0.005, 0.006), (0.0, 0.006)], PROPS, segments=20, center=(w * 0.3, d * 0.19, h + 0.001), cap=False)
    mb.merge(to_cell(sub, STEEL))
    sub = mk.MB()
    for i in range(5):
        mk.cbox(sub, (0.02, 0.014, 0.005), (-w * 0.36 + i * 0.03, -d * 0.28, h + 0.002), PROPS, chamfer=0.002, segments=2)
    mb.merge(to_cell(sub, BUTTONS))
    sub = mk.MB()
    mk.cbox(sub, (w * 0.3, d * 0.3, 0.001), (w * 0.3, -d * 0.24, h + 0.0005), PROPS, chamfer=0.0)
    mb.merge(to_cell(sub, GRILLE))
    sub = mk.MB()
    mk.lathe(sub, [(0.0, 0.0), (0.004, 0.0), (0.004, 0.008), (0.0, 0.008)], PROPS, segments=8, center=(w / 2, d * 0.3, h * 0.5), axis_rot=mk.roty(90), cap=False)
    mb.merge(to_cell(sub, BRASS))
    return mb, Vector((w / 2 + 0.008, d * 0.3, h * 0.5))


def cartridge(rng):
    mb = mk.MB()
    sub = mk.MB()
    mk.cbox(sub, (0.07, 0.045, 0.01), (0, 0, 0.005), PROPS, chamfer=0.002, segments=2)
    mb.merge(to_cell(sub, rng.choice([PLASTIC, PLASTIC2])))
    sub = mk.MB()
    mk.cbox(sub, (0.05, 0.02, 0.0006), (0, 0.006, 0.0102), PROPS, chamfer=0.0)
    mb.merge(to_cell(sub, STICKER))
    sub = mk.MB()
    mk.cbox(sub, (0.04, 0.004, 0.006), (0, -0.0215, 0.005), PROPS, chamfer=0.0005)
    mb.merge(to_cell(sub, BRASS))
    return mb


def book(w, d, h, bi):
    """Closed book lying flat, spine along X at -Y."""
    sub = mk.MB()
    ct = 0.0035

    def page_uv(co, n):
        return book_uv(bi, 0.5 + co.x / w * 0.9, 0.5 + co.z / h * 0.9, 0.80, 1.0)
    mk.cbox(sub, (w - 0.008, d - 0.008, h - 2 * ct), (0, 0.002, h / 2), BOOKS, chamfer=0.0008, uvfn=page_uv)

    def cover_uv(co, n):
        if abs(n.z) > 0.5:
            return book_uv(bi, 0.5 + co.x / w, (0.5 - co.y / d) if n.z > 0 else (0.5 + co.y / d), 0.0, 0.62)
        return book_uv(bi, 0.5 + co.x / w, 0.5, 0.62, 0.80)
    mk.cbox(sub, (w, d, ct), (0, 0, h - ct / 2), BOOKS, chamfer=0.0012, uvfn=cover_uv)
    mk.cbox(sub, (w, d, ct), (0, 0, ct / 2), BOOKS, chamfer=0.0012, uvfn=cover_uv)
    for i in range(8):
        a0, a1 = math.pi * i / 8, math.pi * (i + 1) / 8
        y0, z0 = -(h / 2) * math.sin(a0) * 0.35, (h / 2) * math.cos(a0)
        y1, z1 = -(h / 2) * math.sin(a1) * 0.35, (h / 2) * math.cos(a1)
        P = [Vector((-w / 2, -d / 2 + y0, h / 2 + z0)), Vector((w / 2, -d / 2 + y0, h / 2 + z0)), Vector((w / 2, -d / 2 + y1, h / 2 + z1)), Vector((-w / 2, -d / 2 + y1, h / 2 + z1))]
        uv = [book_uv(bi, 0, i / 8, 0.62, 0.80), book_uv(bi, 1, i / 8, 0.62, 0.80), book_uv(bi, 1, (i + 1) / 8, 0.62, 0.80), book_uv(bi, 0, (i + 1) / 8, 0.62, 0.80)]
        add_quad(sub, P, uv, BOOKS, Vector((0, -1, 0)))
    return sub


def book_stack(n, rng, books):
    """books: list of atlas indices to use. Returns MB and height."""
    mb = mk.MB()
    z = 0.0
    w0, d0 = rng.uniform(0.22, 0.28), rng.uniform(0.16, 0.2)
    for i in range(n):
        k = 1 - 0.06 * i * rng.uniform(0.3, 1.2)
        w, d, h = w0 * k * rng.uniform(0.9, 1.05), d0 * k * rng.uniform(0.9, 1.05), rng.uniform(0.022, 0.05)
        M = Matrix.Translation((rng.uniform(-0.012, 0.012), rng.uniform(-0.012, 0.012), z)) @ mk.rotz(rng.uniform(-14, 14) + (180 if rng.random() < 0.3 else 0))
        mb.merge(book(w, d, h, books[i % len(books)]), M)
        z += h
    return mb, z, max(w0, d0) * 0.62


# ====================================================================== textures
THEMES = {
    1: dict(leaves=[(0.1, 0.5, 0.45), (0.5, 0.1, 0.4)], glaze=[(0.1, 0.2, 0.4), (0.4, 0.1, 0.1)], neon=[(0.1, 0.9, 1.0), (1.0, 0.2, 0.6)], paint=[(0.1, 0.3, 0.6), (0.6, 0.1, 0.1)]),
    2: dict(leaves=[(0.9, 0.1, 0.55), (0.3, 0.1, 0.7)], glaze=[(0.05, 0.05, 0.06), (0.1, 0.5, 0.5)], neon=[(0.1, 0.95, 1.0), (1.0, 0.1, 0.55)], paint=[(0.9, 0.1, 0.5), (0.1, 0.8, 0.9)]),
    3: dict(leaves=[(0.05, 0.65, 0.7), (0.75, 0.1, 0.6), (0.4, 0.2, 0.85), (0.95, 0.75, 0.2)], glaze=[(0.85, 0.82, 0.7), (0.2, 0.3, 0.6)], neon=[(0.2, 1.0, 0.4), (1.0, 0.7, 0.1)],
            paint=[(0.05, 0.6, 0.65), (0.8, 0.15, 0.55), (0.95, 0.75, 0.1)]),
    4: dict(leaves=[(0.2, 0.3, 0.9), (0.1, 0.8, 0.8)], glaze=[(0.3, 0.3, 0.32), (0.6, 0.2, 0.1)], neon=[(1.0, 0.65, 0.1), (0.2, 1.0, 0.5)], paint=[(0.9, 0.5, 0.1), (0.1, 0.5, 0.3)]),
    5: dict(leaves=[(0.95, 0.4, 0.1), (0.6, 0.05, 0.3)], glaze=[(0.9, 0.9, 0.85), (0.1, 0.4, 0.3)], neon=[(1.0, 0.2, 0.6), (0.1, 0.9, 1.0)],
            paint=[(0.85, 0.1, 0.15), (0.1, 0.35, 0.8), (0.95, 0.8, 0.1), (0.1, 0.6, 0.35), (0.6, 0.15, 0.7)]),
    6: dict(leaves=[(0.6, 0.6, 0.9), (0.2, 0.1, 0.5)], glaze=[(0.25, 0.1, 0.1), (0.1, 0.15, 0.3)], neon=[(0.2, 1.0, 0.45), (0.1, 0.9, 1.0)], paint=[(0.3, 0.1, 0.1), (0.1, 0.2, 0.4)]),
    7: dict(leaves=[(0.05, 0.7, 0.6), (0.85, 0.15, 0.45), (0.5, 0.25, 0.9), (0.95, 0.9, 0.95)], glaze=[(0.1, 0.4, 0.45), (0.8, 0.5, 0.15)], neon=[(0.1, 0.95, 1.0), (1.0, 0.15, 0.6)],
            paint=[(0.1, 0.6, 0.7), (0.9, 0.2, 0.4), (0.95, 0.75, 0.15)]),
}
HANDNOTES = ["read ch. 4 again", "ask the archivist", "who moved my candle", "the clock is WRONG", "back by third bell", "do not touch - drying", "seven, not nine",
             "see shelf U, top row", "it hums at night", "copy this out", "check the index", "borrowed: return it", "wards hold til dawn", "more ink!!", "why is it warm?"]


def emblem(d, cx, cy, s, kind, w=None):
    w = w or max(2, int(s / 14))
    if kind == "hourglass":
        d.line((cx - s * 0.3, cy - s * 0.45, cx + s * 0.3, cy - s * 0.45, cx - s * 0.3, cy + s * 0.45, cx + s * 0.3, cy + s * 0.45, cx - s * 0.3, cy - s * 0.45), fill=255, width=w, joint="curve")
        d.polygon([(cx - s * 0.18, cy + s * 0.42), (cx + s * 0.18, cy + s * 0.42), (cx, cy + s * 0.12)], fill=255)
    elif kind == "clock":
        d.ellipse((cx - s * 0.45, cy - s * 0.45, cx + s * 0.45, cy + s * 0.45), outline=255, width=w)
        for i in range(12):
            a = math.tau * i / 12
            d.line((cx + math.cos(a) * s * 0.36, cy + math.sin(a) * s * 0.36, cx + math.cos(a) * s * 0.43, cy + math.sin(a) * s * 0.43), fill=255, width=max(1, w // 2))
        d.line((cx, cy, cx, cy - s * 0.3), fill=255, width=w)
        d.line((cx, cy, cx + s * 0.2, cy + s * 0.08), fill=255, width=w)
    elif kind == "crescent":
        d.ellipse((cx - s * 0.4, cy - s * 0.4, cx + s * 0.4, cy + s * 0.4), fill=255)
        d.ellipse((cx - s * 0.2, cy - s * 0.42, cx + s * 0.5, cy + s * 0.3), fill=0)
    elif kind == "eye":
        d.arc((cx - s * 0.5, cy - s * 0.42, cx + s * 0.5, cy + s * 0.42), 200, 340, fill=255, width=w)
        d.arc((cx - s * 0.5, cy - s * 0.42, cx + s * 0.5, cy + s * 0.42), 20, 160, fill=255, width=w)
        d.ellipse((cx - s * 0.14, cy - s * 0.14, cx + s * 0.14, cy + s * 0.14), fill=255)
    elif kind == "sun":
        d.ellipse((cx - s * 0.22, cy - s * 0.22, cx + s * 0.22, cy + s * 0.22), outline=255, width=w)
        for i in range(12):
            a = math.tau * i / 12
            d.line((cx + math.cos(a) * s * 0.3, cy + math.sin(a) * s * 0.3, cx + math.cos(a) * s * (0.48 if i % 2 == 0 else 0.4), cy + math.sin(a) * s * (0.48 if i % 2 == 0 else 0.4)), fill=255, width=w)
    elif kind == "star":
        pts = [(cx + math.cos(-math.pi / 2 + math.tau * i * 3 / 7) * s * 0.45, cy + math.sin(-math.pi / 2 + math.tau * i * 3 / 7) * s * 0.45) for i in range(8)]
        d.line(pts, fill=255, width=w, joint="curve")
    elif kind == "key":
        d.ellipse((cx - s * 0.16, cy - s * 0.46, cx + s * 0.16, cy - s * 0.14), outline=255, width=w)
        d.line((cx, cy - s * 0.14, cx, cy + s * 0.46), fill=255, width=w)
        d.line((cx, cy + s * 0.46, cx + s * 0.16, cy + s * 0.46), fill=255, width=w)
        d.line((cx, cy + s * 0.3, cx + s * 0.12, cy + s * 0.3), fill=255, width=w)
    elif kind == "flame":
        pts = [(cx, cy - s * 0.48), (cx + s * 0.26, cy - s * 0.05), (cx + s * 0.2, cy + s * 0.3), (cx, cy + s * 0.46), (cx - s * 0.2, cy + s * 0.3), (cx - s * 0.26, cy - s * 0.05)]
        d.line(pts + pts[:1], fill=255, width=w, joint="curve")
        d.ellipse((cx - s * 0.08, cy + s * 0.08, cx + s * 0.08, cy + s * 0.3), fill=255)
    elif kind == "wave":
        for k in range(3):
            pts = [(cx - s * 0.45 + s * 0.9 * t, cy - s * 0.2 + k * s * 0.2 + s * 0.08 * math.sin(t * math.tau * 2)) for t in np.linspace(0, 1, 30)]
            d.line(pts, fill=255, width=w, joint="curve")
    elif kind == "tetra":
        A = (cx, cy - s * 0.45); B = (cx - s * 0.42, cy + s * 0.32); C = (cx + s * 0.42, cy + s * 0.32); D = (cx + s * 0.08, cy + s * 0.05)
        for p, q in ((A, B), (B, C), (C, A), (A, D), (B, D), (C, D)):
            d.line((*p, *q), fill=255, width=w)
    else:   # crest <+>
        m = tk.crest_symbol(int(s), 0.085)
        im = Image.fromarray((m * 255).astype(np.uint8))
        d._image.paste(Image.fromarray(np.maximum(np.asarray(d._image.crop((int(cx - s / 2), int(cy - s / 2), int(cx - s / 2) + int(s), int(cy - s / 2) + int(s)))), np.asarray(im))),
                       (int(cx - s / 2), int(cy - s / 2)))


EMBLEMS = ["hourglass", "clock", "crescent", "eye", "sun", "star", "key", "flame", "wave", "tetra", "crest", "hourglass"]
LEATHERS = [(0.30, 0.07, 0.05), (0.07, 0.14, 0.26), (0.08, 0.2, 0.12), (0.16, 0.1, 0.06), (0.05, 0.05, 0.06), (0.32, 0.2, 0.08), (0.22, 0.06, 0.18), (0.42, 0.36, 0.26),
            (0.1, 0.22, 0.24), (0.36, 0.12, 0.04), (0.14, 0.14, 0.18), (0.25, 0.25, 0.1)]


def tex_books(texdir, asset, seed):
    rng = random.Random(seed)
    T = tk.Canvas(4096, 2048, base=(0.3, 0.3, 0.3), rough=0.6)
    CW, CH = 682, 1024
    order = list(range(12))
    rng.shuffle(order)
    for i in range(12):
        x0, y0 = (i % 6) * CW, (i // 6) * CH
        colr = np.array(LEATHERS[order[i]], np.float32) * rng.uniform(0.8, 1.2)
        gold = rng.random() < 0.75
        foil = (0.83, 0.66, 0.28) if gold else (0.75, 0.76, 0.78)
        kind = EMBLEMS[(order[i] + seed) % len(EMBLEMS)]
        cw = int(CW * 0.62)
        c = tk.Canvas(cw, CH, base=tuple(colr), rough=0.58)
        g = tk.fbm((CH, cw), 40, 0.6, seed + 500 + i)
        c.a *= (0.72 + 0.56 * g[..., None])
        c.ht[:] = g * 1.4
        m = tk.filigree_border(cw, CH, seed + 510 + i, margin=0.05, band=0.12) if rng.random() < 0.7 else tk.mask_arr(tk.new_mask(cw, CH))
        im = tk.new_mask(cw, CH)
        d = ImageDraw.Draw(im)
        emblem(d, cw / 2, CH * 0.5, cw * 0.42, kind)
        if rng.random() < 0.6:
            d.rectangle((cw * 0.12, CH * 0.1, cw * 0.88, CH * 0.9), outline=255, width=4)
        m = tk.aa(np.maximum(m, tk.mask_arr(im)), 0.8)
        c.paint(m, color=foil, rough=0.3, metal=1.0)
        c.ht -= m * 1.5
        wear = tk.smoothstep(0.55, 0.85, tk.fbm((CH, cw), 5, 1.5, seed + 520 + i))
        yy, xx = np.mgrid[0:CH, 0:cw].astype(np.float32)
        edge = 1 - tk.smoothstep(0.0, 0.06, np.minimum(np.minimum(xx, cw - xx) / cw, np.minimum(yy, CH - yy) / CH))
        wear = np.clip(wear * 0.5 + edge * 0.6, 0, 1)
        c.a[:] = tk.lerp(c.a, c.a * 0.55 + 0.14, (wear * 0.6)[..., None])
        c.r += wear * 0.2
        T.stamp(c, x0, y0)
        sw = int(CW * 0.18)
        c = tk.Canvas(sw, CH, base=tuple(colr * 0.85), rough=0.58)
        g = tk.fbm((CH, sw), 30, 0.6, seed + 530 + i)
        c.a *= (0.72 + 0.56 * g[..., None])
        im = tk.new_mask(sw, CH)
        d = ImageDraw.Draw(im)
        for yy_ in (CH * 0.08, CH * 0.12, CH * 0.36, CH * 0.64, CH * 0.88, CH * 0.92):
            d.line((0, yy_, sw, yy_), fill=255, width=6)
        emblem(d, sw / 2, CH * 0.5, sw * 0.7, kind, 4)
        emblem(d, sw / 2, CH * 0.24, sw * 0.4, "star", 3)
        emblem(d, sw / 2, CH * 0.76, sw * 0.4, "crest", 3)
        fm = tk.aa(tk.mask_arr(im), 0.8)
        c.paint(fm, color=foil, rough=0.3, metal=1.0)
        c.ht -= fm * 1.5
        ridge = np.zeros((CH, sw), np.float32)
        for yy_ in (CH * 0.1, CH * 0.36, CH * 0.64, CH * 0.9):
            ridge += np.exp(-((np.arange(CH)[:, None] - yy_) / 9.0) ** 2)
        c.ht += ridge * 3
        T.stamp(c, x0 + cw, y0)
        pw_ = CW - cw - sw
        c = tk.Canvas(pw_, CH, base=(0.82, 0.76, 0.62) if rng.random() < 0.7 else (0.6, 0.5, 0.36), rough=0.85)
        ln = tk.fbm((CH, pw_), 90, 0.2, seed + 540 + i, aniso=(40, 1))
        c.a *= (0.7 + 0.5 * ln[..., None])
        c.ht[:] = ln * 2
        T.stamp(c, x0 + cw + sw, y0)
    T.save(texdir, f"{asset}_Books", nstrength=3.0, ao_strength=0.5, wrap=False, ao_sigma=3)


def tex_papers(texdir, asset, seed, theme, paint_heavy=False):
    rng = random.Random(seed)
    C = tk.Canvas(4096, 2048)
    script = tk.Script(seed, rng.choice(["runic", "cursive"]), 26)
    inks = {"black": ((0.07, 0.06, 0.07), 0.92), "red": ((0.6, 0.08, 0.06), 0.9), "blue": ((0.08, 0.15, 0.5), 0.9), "wash": ((0.35, 0.28, 0.2), 0.3)}
    kinds = ["notes", "diagram", "list", "sketch", "letter", "paint", "map", "notes", "script", "paint", "diagram", "letter"]
    if paint_heavy:
        kinds = ["paint", "paint", "sketch", "paint", "notes", "paint", "paint", "map", "paint", "sketch", "paint", "paint"]
    rng.shuffle(kinds)
    M = 54
    for i, kind in enumerate(kinds):
        base = rng.choice([(0.88, 0.85, 0.76), (0.84, 0.80, 0.68), (0.80, 0.82, 0.84), (0.86, 0.78, 0.60), (0.90, 0.88, 0.82)])
        a, ht = tk.parchment((PH, PW), seed + 10 * i, base=base, stain=tuple(np.array(base) * 0.72), fibre=0.7)
        c = tk.Canvas(PW, PH)
        c.a[:] = a; c.ht[:] = ht * 0.5; c.r[:] = 0.78
        p = pk.Page(PW, PH, seed + i)
        if kind == "notes":
            y = 80
            for k in range(rng.randint(7, 11)):
                p.text((M + rng.uniform(0, 30), y), rng.choice(HANDNOTES), "hand", rng.choice([30, 34, 40]), rng.choice(["black", "black", "blue"]))
                if rng.random() < 0.3:
                    p.rule(M, y + 50, PW - M - rng.uniform(0, 200), y + 52, 2, "red")
                y += rng.uniform(70, 96)
            p.arrow(PW * 0.7, PH * 0.3, PW * 0.5, PH * 0.42, "red", 3)
        elif kind == "diagram":
            p.circle_magic(PW / 2, 330, 230, "black", script, w=3)
            p.para((M, 620, PW - M, 900), "cardo", 22)
            p.hand((PW * 0.6, 950), rng.choice(HANDNOTES), 30, "red")
        elif kind == "list":
            p.text((M, 70), "To do -", "hand", 46, "blue")
            d = p.ink("black")
            for k in range(9):
                y = 170 + k * 88
                d.rectangle((M, y, M + 34, y + 34), outline=255, width=3)
                if rng.random() < 0.6:
                    p.ink("red").line((M + 4, y + 16, M + 14, y + 30, M + 38, y - 6), fill=255, width=4)
                p.text((M + 56, y - 6), rng.choice(HANDNOTES), "hand", 32, "black")
        elif kind == "sketch":
            ch = rng.choice(["moth", "fish", "tetra", "jelly", "bird"])
            if ch == "moth":
                p.moth(PW / 2, 330, 430)
            elif ch == "fish":
                p.fish(PW / 2, 330, 520, kind=rng.choice([0, 1]))
            elif ch == "jelly":
                p.jelly(PW / 2, 300, 440)
            elif ch == "bird":
                p.bird(PW / 2, 360, 480)
            else:
                p.tetra(PW / 2, 330, 250, "black", 4)
            p.hand((PW / 2, 640), "fig. " + rng.choice(["i", "ii", "iv", "ix"]), 30, "red")
            p.para((M, 700, PW - M, 940), "cardo", 22)
        elif kind == "letter":
            p.text((M, 70), rng.choice(["Dear Archivist,", "To the Keeper,", "Master -", "Friend,"]), "cardo_i", 36)
            p.para((M, 150, PW - M, 800), "cardo", 23)
            p.text((PW - M, 860), pk.word(rng, 2, 3).capitalize(), "hand", 48, "blue", anchor="ra")
        elif kind == "map":
            d = p.ink("black")
            for k in range(7):
                pts = []
                r0 = 60 + k * 36
                for t in np.linspace(0, math.tau, 60):
                    rr = r0 * (1 + 0.18 * math.sin(3 * t + k) + 0.1 * math.sin(5 * t + 2 * k))
                    pts.append((PW * 0.48 + math.cos(t) * rr * 1.1, PH * 0.42 + math.sin(t) * rr * 1.25))
                d.line(pts, fill=255, width=2)
            dr = p.ink("red")
            x, y = PW * 0.6, PH * 0.36
            dr.line((x - 16, y - 16, x + 16, y + 16), fill=255, width=5)
            dr.line((x - 16, y + 16, x + 16, y - 16), fill=255, width=5)
            p.hand((PW * 0.66, PH * 0.3), "here", 34, "red")
            p.frame((M - 14, 60, PW - M + 14, PH - 190), 3, "black", False)
            p.para((M, PH - 160, PW - M, PH - 60), "cardo_i", 22)
        elif kind == "script":
            p.script((M, 80, PW - M, PH - 80), script, 30, "black", 1.6, 3)
        a, tot = p.compose(c.a, inks, seed + i, 0.15)
        c.a[:] = a
        if kind == "paint" or rng.random() < 0.35:
            npaint = rng.randint(3, 6) if kind == "paint" else 1
            for k in range(npaint):
                colr = rng.choice(theme["paint"])
                b = pk.blots((PH, PW), seed + 70 + i * 7 + k, n=rng.randint(1, 3), size=rng.uniform(0.06, 0.16) if kind == "paint" else 0.05)
                c.paint(b * 0.95, color=colr, rough=0.3)
                c.ht += b * 2.5
            if kind == "paint":   # brush strokes
                im = tk.new_mask(PW, PH)
                d = ImageDraw.Draw(im)
                for k in range(rng.randint(2, 4)):
                    x, y = rng.uniform(80, PW - 80), rng.uniform(80, PH - 80)
                    pts, _ = tk.clothoid(x, y, rng.uniform(0, 6), rng.uniform(200, 500), rng.uniform(-0.004, 0.004), rng.uniform(-0.01, 0.01), 3)
                    d.line(pts, fill=255, width=rng.randint(18, 44), joint="curve")
                bm = tk.mask_arr(im) * (0.55 + 0.45 * tk.fbm((PH, PW), 80, 0.3, seed + i, aniso=(1, 14)))
                c.paint(tk.blur(bm, 1.2, wrap=False) * 0.9, color=rng.choice(theme["paint"]), rough=0.35)
                p2 = pk.Page(PW, PH, seed + i)
                p2.hand((PW * 0.5, PH * 0.9), rng.choice(["too much blue", "study no. 4", "wet!", "undertone?", "again, lighter"]), 34, "black")
                a2, _ = p2.compose(c.a, inks, seed, 0.1)
                c.a[:] = a2
        if rng.random() < 0.4:   # cup ring
            im = tk.new_mask(PW, PH)
            d = ImageDraw.Draw(im)
            x, y, r = rng.uniform(150, PW - 150), rng.uniform(150, PH - 150), rng.uniform(70, 100)
            d.ellipse((x - r, y - r, x + r, y + r), outline=255, width=8)
            ring = tk.blur(tk.mask_arr(im), 2.5, wrap=False) * (0.4 + 0.6 * tk.fbm((PH, PW), 9, 1.5, seed + i + 99))
            c.a *= (1 - 0.45 * ring[..., None] * np.array([0.6, 0.8, 1.0], np.float32))
        C.stamp(c, (i % 6) * PW, (i // 6) * PH)
    C.save(texdir, f"{asset}_Papers", nstrength=2.0, ao_strength=0.3, wrap=False, ao_sigma=3)


def tex_props(texdir, asset, seed, theme):
    rng = random.Random(seed)
    P = tk.Canvas(2048, 2048, base=(0.3, 0.3, 0.3), rough=0.6)
    S = 256

    def put(ci, c):
        P.stamp(c, (ci % 8) * S, (ci // 8) * S)

    def flat(colr, rough, metal=0.0, noise=0.25, fr=20, an=(1, 1), bump=1.0, sd=0):
        c = tk.Canvas(S, S, base=colr, rough=rough, metal=metal)
        n = tk.fbm((S, S), fr, 1.0, seed + sd, aniso=an)
        c.a *= (1 - noise / 2 + noise * n[..., None])
        c.ht[:] = n * bump
        c.r += (n - 0.5) * 0.12
        return c
    for i, wc in enumerate(((0.86, 0.80, 0.66), (0.5, 0.06, 0.05), (0.06, 0.055, 0.06), (0.25, 0.4, 0.22))):
        put(WAX0 + i, flat(wc, 0.42, noise=0.14, fr=6, sd=i))
    put(BRASS, flat((0.80, 0.60, 0.26), 0.32, 1.0, 0.2, 30, bump=0.15, sd=10))
    put(IRON, flat((0.10, 0.10, 0.11), 0.55, 1.0, 0.4, 40, bump=0.3, sd=11))
    put(STEEL, flat((0.62, 0.63, 0.66), 0.3, 1.0, 0.2, 60, (1, 20), bump=0.15, sd=12))
    put(COPPER, flat((0.72, 0.38, 0.22), 0.35, 1.0, 0.2, 30, bump=0.15, sd=13))
    put(TERRA, flat((0.58, 0.28, 0.16), 0.85, 0.0, 0.3, 50, sd=14))
    for i in range(2):
        c = flat(theme["glaze"][i], 0.12, 0.0, 0.2, 8, bump=0.2, sd=15 + i)
        put(GLAZE0 + i, c)
    c = flat((0.10, 0.07, 0.05), 0.95, 0.0, 0.8, 70, bump=4.0, sd=17)
    put(SOIL, c)
    lv = theme["leaves"]
    for i in range(6):
        colr = np.array(lv[i % len(lv)], np.float32) * (1.0 if i < len(lv) else 0.6)
        c = tk.Canvas(S, S, base=tuple(colr), rough=0.45)
        xx = np.linspace(-1, 1, S, dtype=np.float32)[None, :] * np.ones((S, 1), np.float32)
        yy = np.linspace(0, 1, S, dtype=np.float32)[:, None] * np.ones((1, S), np.float32)
        mid = np.exp(-(xx / 0.035) ** 2)
        veins = np.clip(np.cos((np.abs(xx) * 1.3 + yy) * 34) - 0.9, 0, 1) * 10
        veins = np.clip(veins, 0, 1) * (1 - mid)
        n = tk.fbm((S, S), 12, 1.4, seed + 30 + i)
        c.a *= (0.75 + 0.5 * n[..., None])
        c.a[:] = tk.lerp(c.a, np.clip(c.a * 1.6 + 0.1, 0, 1), (np.maximum(mid, veins * 0.6))[..., None] * 0.7)
        edge = tk.smoothstep(0.75, 1.0, np.abs(xx))
        c.a *= (1 - 0.35 * edge[..., None])
        c.ht[:] = -veins * 1.5 - mid * 2
        put(LEAF0 + i, c)
    for i, fc in enumerate(((0.88, 0.86, 0.80), (0.16, 0.13, 0.12), tuple(np.array(theme["leaves"][0]) * 0.8 + 0.1))):
        c = tk.Canvas(S, S, base=fc, rough=0.6)
        xx = np.linspace(-1, 1, S, dtype=np.float32)[None, :] * np.ones((S, 1), np.float32)
        yy = np.linspace(0, 1, S, dtype=np.float32)[:, None] * np.ones((1, S), np.float32)
        barbs = 0.5 + 0.5 * np.cos((np.abs(xx) * 0.9 + yy) * 150)
        band = 0.5 + 0.5 * np.sin(yy * 24 + tk.fbm((S, S), 4, 2.0, seed + 40 + i) * 5)
        c.a *= (0.72 + 0.3 * barbs[..., None]) * (0.85 + 0.25 * band[..., None])
        mid = np.exp(-(xx / 0.03) ** 2)
        c.a[:] = tk.lerp(c.a, tk.col((0.9, 0.86, 0.75)), mid[..., None] * 0.8)
        c.ht[:] = barbs * 1.2
        put(FEATH0 + i, c)
    put(PLASTIC, flat((0.05, 0.05, 0.055), 0.4, 0.0, 0.3, 90, bump=0.6, sd=50))
    put(PLASTIC2, flat((0.36, 0.35, 0.32), 0.5, 0.0, 0.25, 90, bump=0.6, sd=51))
    put(RUBBER, flat((0.03, 0.03, 0.03), 0.75, 0.0, 0.3, 40, sd=52))
    c = tk.Canvas(S, S, base=(0.08, 0.08, 0.085), rough=0.5, metal=0.6)
    yy, xx = np.mgrid[0:S, 0:S]
    holes = (((xx % 16 - 8) ** 2 + (yy % 16 - 8) ** 2) < 20).astype(np.float32)
    holes = tk.blur(holes, 0.8)
    c.paint(holes, color=(0.01, 0.01, 0.01), rough=0.9, metal=0.0)
    c.ht[:] = -holes * 3
    put(GRILLE, c)
    put(INK, flat((0.02, 0.025, 0.05), 0.08, 0.0, 0.2, 6, sd=53))
    put(WICK, flat((0.02, 0.018, 0.015), 0.9, 0.0, 0.4, 60, sd=54))
    c = tk.Canvas(S, S, base=(0.2, 0.2, 0.2), rough=0.4)
    cols = [theme["neon"][0], theme["neon"][1], (0.9, 0.9, 0.9), (0.9, 0.6, 0.1)]
    for k in range(4):
        c.a[:, k * 64:(k + 1) * 64] = np.array(cols[k], np.float32) * 0.6
    put(BUTTONS, c)
    c = tk.Canvas(S, S, base=(0.85, 0.75, 0.2), rough=0.5)
    im = tk.new_mask(S, S)
    d = ImageDraw.Draw(im)
    for k in range(-S, S, 40):
        d.polygon([(k, 0), (k + 20, 0), (k + 20 + 60, 60), (k + 60, 60)], fill=255)
    d.text((S / 2, S * 0.62), "NODE-" + str(rng.randint(2, 97)).zfill(2), fill=255, font=tk.font("tektur", 40), anchor="mm")
    d.text((S / 2, S * 0.84), "ARCHIVE PROPERTY", fill=255, font=tk.font("mono", 18), anchor="mm")
    c.paint(tk.mask_arr(im), color=(0.04, 0.04, 0.04))
    put(STICKER, c)
    a, ht, pm = tk.wood((S, S), seed + 60, rings=3)
    c = tk.Canvas(S, S); c.a[:] = a; c.ht[:] = ht; c.r[:] = 0.4
    put(WOODC, c)
    put(CORK, flat((0.55, 0.4, 0.25), 0.9, 0.0, 0.5, 60, bump=2.0, sd=61))
    put(GLASS, flat((0.6, 0.7, 0.68), 0.08, 0.0, 0.1, 6, sd=62))
    P.save(texdir, f"{asset}_Props", nstrength=2.5, ao_strength=0.4, wrap=False, ao_sigma=2)


def tex_screens(texdir, asset, seed, theme):
    """2048x2048: 2x2 screens of 1024x1024 each (drawn for a 16:10-ish panel, non-square texel is fine)."""
    rng = random.Random(seed)
    W = H = 1024
    out = Image.new("RGB", (2048, 2048), (0, 0, 0))
    heads = ["ARCHIVE // NODE-07", "SIGIL TRACE", "CHRONO INDEX", "SCROLL SCAN", "WARD MONITOR", "INDEX 9,816 VOL"]
    for i in range(4):
        c1 = tuple(int(255 * x) for x in theme["neon"][i % 2])
        c2 = tuple(int(255 * x) for x in theme["neon"][(i + 1) % 2])
        dim = tuple(int(x * 0.35) for x in c1)
        im = Image.new("RGB", (W, H), (3, 6, 10))
        d = ImageDraw.Draw(im)
        if i == 3:   # media player display
            d.rectangle((16, 16, W - 16, H - 16), outline=c1, width=8)
            d.polygon([(64, 84), (64, 196), (150, 140)], fill=c1)
            d.text((190, 70), "TRACK " + str(rng.randint(1, 12)).zfill(2), fill=c1, font=tk.font("tektur", 120))
            d.text((60, 250), rng.choice(["LO-FI FOR LONG NIGHTS", "RAIN ON THE STACKS", "SLOW CLOCKS", "INK & STATIC"]), fill=c2, font=tk.font("jura", 74))
            d.text((60, 400), f"0{rng.randint(1, 4)}:{rng.randint(10, 59)} / 05:12", fill=c1, font=tk.font("mono", 70))
            d.rectangle((60, 540, W - 60, 570), outline=c1, width=4)
            d.rectangle((60, 540, 60 + (W - 120) * rng.uniform(0.2, 0.8), 570), fill=c1)
            for k in range(40):
                hh = rng.uniform(20, 300)
                d.rectangle((60 + k * 22.6, 940 - hh, 60 + k * 22.6 + 14, 940), fill=c2 if k % 5 else c1)
        else:
            for x in range(0, W, 64):
                d.line((x, 0, x, H), fill=(8, 18, 24), width=1)
            for y in range(0, H, 64):
                d.line((0, y, W, y), fill=(8, 18, 24), width=1)
            d.rectangle((0, 0, W, 86), fill=dim)
            d.text((24, 12), heads[(seed + i) % len(heads)], fill=c1, font=tk.font("tektur", 56))
            d.text((W - 24, 20), f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}:{rng.randint(0, 59):02d}", fill=c2, font=tk.font("mono", 44), anchor="ra")
            # left: radar / sigil
            cx, cy, r = 250, 380, 200
            for rr in (r, r * 0.66, r * 0.33):
                d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=c1, width=3)
            d.line((cx - r, cy, cx + r, cy), fill=dim, width=2)
            d.line((cx, cy - r, cx, cy + r), fill=dim, width=2)
            n = rng.choice([5, 6, 7])
            pts = [(cx + math.cos(-math.pi / 2 + math.tau * k * 2 / n) * r * 0.66, cy + math.sin(-math.pi / 2 + math.tau * k * 2 / n) * r * 0.66) for k in range(n + 1)]
            d.line(pts, fill=c2, width=4)
            a = rng.uniform(0, math.tau)
            d.line((cx, cy, cx + math.cos(a) * r, cy + math.sin(a) * r), fill=c2, width=5)
            # right: waveform + bars
            pts = [(520 + k * 4.8, 250 + 70 * math.sin(k * 0.21 + i) * math.sin(k * 0.043) + rng.uniform(-10, 10)) for k in range(100)]
            d.line(pts, fill=c2, width=4)
            d.rectangle((510, 150, W - 24, 350), outline=dim, width=3)
            for k in range(12):
                hh = rng.uniform(20, 180)
                d.rectangle((520 + k * 40, 580 - hh, 520 + k * 40 + 26, 580), fill=c1 if k % 3 else c2)
            d.rectangle((510, 380, W - 24, 590), outline=dim, width=3)
            # bottom: hex dump / log
            f = tk.font("mono", 30)
            for k in range(9):
                s = " ".join(f"{rng.randint(0, 255):02X}" for _ in range(12))
                d.text((24, 640 + k * 40), f"{k * 16:04X}  {s}", fill=c1 if rng.random() < 0.85 else c2, font=f)
            cjk = next((q for q in ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "C:/Windows/Fonts/YuGothB.ttc", "/System/Library/Fonts/Hiragino Sans GB.ttc") if os.path.exists(q)), None)
            if cjk:   # katakana "archive" tag, only when the machine has a CJK font
                d.text((W - 24, 650), "アーカイブ", fill=c2, font=tk.font(cjk, 54), anchor="ra")
            pct = rng.randint(12, 97)
            d.text((W - 24, 740), f"{pct}%", fill=c1, font=tk.font("tektur", 110), anchor="ra")
            d.rectangle((640, 880, W - 24, 910), outline=c1, width=3)
            d.rectangle((640, 880, 640 + (W - 664) * pct / 100, 910), fill=c1)
            for k in range(rng.randint(2, 5)):   # glitch blocks
                gy = rng.randint(100, H - 60)
                gx = rng.randint(0, W - 300)
                d.rectangle((gx, gy, gx + rng.randint(60, 420), gy + rng.randint(4, 14)), fill=c2)
        arr = np.asarray(im, np.float32) / 255
        glow = tk.blur(arr, 6, wrap=False)
        arr = np.clip(arr + glow * 0.6, 0, 1)
        scan = (0.78 + 0.22 * (np.arange(H) % 4 < 2))[:, None, None]
        arr = arr * scan
        out.paste(Image.fromarray((arr * 255).astype(np.uint8)), ((i % 2) * W, (i // 2) * H))
    E = np.asarray(out, np.float32) / 255
    c = tk.Canvas(2048, 2048)
    c.a[:] = np.clip(E * 0.25 + 0.01, 0, 1)
    c.r[:] = 0.12
    c.e = E
    c.save(texdir, f"{asset}_Screens", nstrength=0.5, ao_strength=0, wrap=False)


# ====================================================================== piles
class Pile:
    def __init__(self, n, seed):
        self.rng = random.Random(seed)
        self.mb = mk.MB()
        self.col = []
        self.taken = []    # (x, y, r)
        self.page = 0
        self.book = 0
        self.theme = THEMES[n]

    def spot(self, r, rad=0.45, tries=200, bias=None):
        rng = self.rng
        best = None
        for _ in range(tries):
            a, d = rng.uniform(0, math.tau), rad * math.sqrt(rng.random())
            x, y = math.cos(a) * d * 1.25, math.sin(a) * d * 0.85
            if bias:
                x, y = x * 0.5 + bias[0], y * 0.5 + bias[1]
            if all(math.hypot(x - tx, y - ty) > r + tr for tx, ty, tr in self.taken):
                best = (x, y)
                break
        if best is None:
            best = (rng.uniform(-rad, rad) * 1.3, rng.uniform(-rad, rad))
        self.taken.append((best[0], best[1], r))
        return best

    def put(self, sub, x, y, yaw, z=0.0, collide=False):
        M = Matrix.Translation((x, y, z)) @ mk.rotz(yaw)
        tmp = mk.MB()
        tmp.merge(sub, M)
        if collide:
            self.col.append(tmp.bounds())
        self.mb.merge(tmp)

    def papers(self, n, rad=0.5, center=None):
        rng = self.rng
        z = 0.0
        for i in range(n):
            w, h = 0.21, 0.297
            a, d = rng.uniform(0, math.tau), rad * rng.random() ** 0.7
            x, y = math.cos(a) * d * 1.2, math.sin(a) * d * 0.8
            if center:
                x, y = center[0] + x * 0.5, center[1] + y * 0.5
            self.put(paper_sheet(w, h, self.page % 12, rng), x, y, rng.uniform(-40, 40) + rng.choice([0, 0, 90, 180]), z)
            self.page += 1
            z += 0.0011

    def balls(self, n):
        for i in range(n):
            x, y = self.spot(0.035, 0.55)
            self.put(crumpled_ball(self.rng.uniform(0.025, 0.035), self.rng.randrange(12), self.rng), x, y, self.rng.uniform(0, 360))

    def candles(self, n, cluster=False, lit=0.8):
        rng = self.rng
        cx, cy = self.spot(0.09 if cluster else 0.04)
        for i in range(n):
            r = rng.uniform(0.011, 0.02)
            if cluster:
                a = math.tau * i / n + rng.uniform(-0.3, 0.3)
                x, y = cx + math.cos(a) * 0.05 * (i > 0), cy + math.sin(a) * 0.05 * (i > 0)
            else:
                x, y = (cx, cy) if i == 0 else self.spot(0.04)
            self.put(candle(rng.uniform(0.05, 0.19), r, rng.choice([WAX0, WAX0, WAX1, WAX2, WAX3]), rng.choice(["dish", "stick", "puddle", "puddle"]) if not cluster else "puddle",
                            rng.random() < lit, rng), x, y, rng.uniform(0, 360))
        self.col.append((Vector((cx - 0.08, cy - 0.08, 0)), Vector((cx + 0.08, cy + 0.08, 0.15))))

    def quills(self, n, inkwell_=True):
        rng = self.rng
        x, y = self.spot(0.06)
        if inkwell_:
            self.put(inkwell(rng), x, y, 0)
            q = feather(rng.uniform(0.22, 0.3), FEATH0 + rng.randrange(3), rng)
            # one quill standing in the well
            M = Matrix.Translation((x, y, 0.035)) @ mk.rotz(rng.uniform(0, 360)) @ mk.roty(-rng.uniform(55, 70))
            tmp = mk.MB(); tmp.merge(q, M); self.mb.merge(tmp)
            n -= 1
        for i in range(n):
            x2, y2 = self.spot(0.05, bias=(x, y))
            self.put(feather(rng.uniform(0.18, 0.32), FEATH0 + rng.randrange(3), rng), x2, y2, rng.uniform(0, 360), 0.002)

    def plants(self, kinds):
        rng = self.rng
        for k in kinds:
            pm, r = plant(k, rng, rng.choice([TERRA, GLAZE0, GLAZE1]) if k != "jar" else GLASS, [LEAF0 + j for j in rng.sample(range(6), 3)])
            x, y = self.spot(r + 0.03)
            self.put(pm, x, y, rng.uniform(0, 360))
            self.col.append((Vector((x - r, y - r, 0)), Vector((x + r, y + r, 0.18))))

    def stacks(self, sizes):
        rng = self.rng
        for n in sizes:
            sm, h, r = book_stack(n, rng, [(self.book + j) % 12 for j in range(n)])
            self.book += n
            x, y = self.spot(r)
            self.put(sm, x, y, rng.uniform(0, 360), collide=True)
            if rng.random() < 0.5:
                self.put(paper_sheet(0.21, 0.297, self.page % 12, rng, 0.02), x, y, rng.uniform(0, 360), h + 0.001)
                self.page += 1

    def screen(self, kind, si, size=None):
        rng = self.rng
        if kind == "flat":
            w = size or rng.uniform(0.42, 0.56)
            sm = screen_flat(w, w * 0.6, si, rng)
            r = w * 0.42
        elif kind == "lying":
            w = size or 0.36
            sm = screen_flat(w, w * 0.6, si, rng, tilt=84)
            r = w * 0.55
        else:
            s = size or rng.uniform(0.3, 0.38)
            sm = screen_crt(s, si, rng)
            r = s * 0.6
        x, y = self.spot(r, 0.4)
        yaw = rng.uniform(-30, 30)
        self.put(sm, x, y, yaw, collide=True)
        return (x, y, yaw)

    def player(self, link=None):
        rng = self.rng
        pm, jack = media_player(3, rng)
        x, y = self.spot(0.1)
        yaw = rng.uniform(0, 360)
        self.put(pm, x, y, yaw)
        j = Matrix.Translation((x, y, 0)) @ mk.rotz(yaw) @ jack
        end = Vector((link[0], link[1] + 0.12, 0.004)) if link else Vector((x + rng.uniform(-0.3, 0.3), y + rng.uniform(-0.3, 0.3), 0.003))
        cable(self.mb, j, end, rng)

    def carts(self, n):
        for i in range(n):
            x, y = self.spot(0.045)
            self.put(cartridge(self.rng), x, y, self.rng.uniform(0, 360))


def build(n, asset, texdir, seed):
    theme = THEMES[n]
    P = Pile(n, seed)
    has_books = n in (1, 3, 4, 6, 7)
    has_screens = n in (2, 4, 6, 7)
    if n == 1:
        P.papers(6, 0.4); P.stacks([3]); P.candles(3, cluster=True); P.candles(1); P.quills(3); P.balls(2)
    elif n == 2:
        P.papers(5, 0.5); a = P.screen("flat", 0); P.screen("lying", 1); P.player(link=a); P.candles(1); P.plants(["spike"]); P.carts(2); P.balls(1)
    elif n == 3:
        P.papers(7, 0.5); P.plants(["rosette", "broad", "orb"]); P.stacks([4]); P.quills(3); P.candles(1)
    elif n == 4:
        P.papers(3, 0.45); a = P.screen("crt", 0); P.player(link=a); P.carts(4); P.stacks([5]); P.candles(4, cluster=True)
    elif n == 5:
        P.papers(11, 0.6); P.quills(4, inkwell_=True); P.plants(["jar"]); P.candles(3); P.balls(3); P.quills(2, inkwell_=False)
    elif n == 6:
        P.papers(6, 0.5); P.stacks([5, 3, 4]); P.quills(2); P.candles(2); P.screen("flat", 2, size=0.3)
    else:
        P.papers(9, 0.65); P.stacks([4, 3]); P.plants(["broad", "rosette"]); a = P.screen("crt", 1); P.player(link=a); P.candles(3, cluster=True); P.candles(1); P.quills(3); P.carts(2); P.balls(2)
    if TEX:
        tex_papers(texdir, asset, seed + 1, theme, paint_heavy=(n == 5))
        tex_props(texdir, asset, seed + 2, theme)
        if has_books:
            tex_books(texdir, asset, seed + 3)
        if has_screens:
            tex_screens(texdir, asset, seed + 4, theme)
    return P.mb, P.col


def mats(asset, texdir):
    det = "T_Detail_Paper_N|8|0.4"
    return [mk.make_mat(f"M_{asset}_Papers", texdir, f"{asset}_Papers", roughness=0.8, detail=det),
            mk.make_mat(f"M_{asset}_Books", texdir, f"{asset}_Books", roughness=0.6),
            mk.make_mat(f"M_{asset}_Props", texdir, f"{asset}_Props", roughness=0.5),
            mk.make_mat(f"M_{asset}_Screens", texdir, f"{asset}_Screens", roughness=0.12, emissive=True, emission_strength=2.0),
            mk.make_mat(f"M_{asset}_Flame", None, None, roughness=0.5, color=(1.0, 0.55, 0.12, 1), emissive=True, emission_strength=8.0)]


if __name__ == "__main__":
    for k in sys.argv[1:]:
        n = int(k)
        asset = f"SM_StudyPile_{n}_{NAMES[n]}"
        d = pl.asset_dir(asset)
        texdir = os.path.join(d, "textures")
        mk.clear_scene()
        mb, col = build(n, asset, texdir, 4000 + 59 * n)
        M = mats(asset, texdir)
        used = sorted(set(mb.mats))
        remap = {old: new for new, old in enumerate(used)}
        mb.mats = [remap[m] for m in mb.mats]
        for i, m in enumerate(M):
            if i not in used:
                bpy.data.materials.remove(m)
        M = [M[i] for i in used]
        pl.finish(asset, mb, M, col or None, desc=DESC[n], lod_ratios=(0.5, 0.2), details=("T_Detail_Paper_N",), sharp_deg=40)
