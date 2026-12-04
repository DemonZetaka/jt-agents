"""Shared table construction helpers."""
import math
from mathutils import Vector, Matrix
from mathutils.geometry import tessellate_polygon
from lib import meshkit as mk

TAU = math.tau


def loop_rect(w, d, r=0.01, n=4):
    def fn(inset):
        return mk.rounded_rect(w - 2 * inset, d - 2 * inset, max(r - inset, 0.0015), n)
    return fn


def loop_ngon(R, sides, phase=None):
    ph = math.pi / sides if phase is None else phase

    def fn(inset):
        rr = R - inset / math.cos(math.pi / sides)
        return [(rr * math.cos(ph + TAU * i / sides), rr * math.sin(ph + TAU * i / sides)) for i in range(sides)]
    return fn


def loop_circle(R, n=64):
    def fn(inset):
        return mk.circle(R - inset, n)
    return fn


def profile_solid(mb, loop_fn, prof, mat, uvs=1.6, top_uv=None, top_mat=None, cap_top=True, cap_bottom=True, center=(0, 0, 0),
                  band=None):
    """Stack of polygon loops. prof: [(inset, z)] bottom -> top.
    band: (row_index, mat, repeats) -> the side strip between prof[row] and prof[row+1] gets u 0..repeats, v 0..1."""
    loops = [loop_fn(i) for i, _ in prof]
    m = len(loops[0])
    per = [0.0]
    for i in range(m):
        a, b = loops[0][i], loops[0][(i + 1) % m]
        per.append(per[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    vv = [0.0]
    for j in range(1, len(prof)):
        vv.append(vv[-1] + math.hypot(prof[j][0] - prof[j - 1][0], prof[j][1] - prof[j - 1][1]))
    verts, faces, uvl, mats = [], [], [], []
    ids = []
    for L, (_, z) in zip(loops, prof):
        ids.append(list(range(len(verts), len(verts) + m)))
        verts.extend(Vector((x, y, z)) for x, y in L)
    c = Vector(center)
    verts = [v + c for v in verts]
    sub_main, sub_band, sub_top = mk.MB(), mk.MB(), mk.MB()
    for j in range(len(prof) - 1):
        isband = band is not None and band[0] == j
        fl, ul = [], []
        for i in range(m):
            i2 = (i + 1) % m
            fl.append((ids[j][i], ids[j][i2], ids[j + 1][i2], ids[j + 1][i]))
            if isband:
                u0, u1 = per[i] / per[-1] * band[2], per[i + 1] / per[-1] * band[2]
                ul.append([(u0, 0), (u1, 0), (u1, 1), (u0, 1)])
            else:
                ul.append([(per[i] * uvs, vv[j] * uvs), (per[i + 1] * uvs, vv[j] * uvs), (per[i + 1] * uvs, vv[j + 1] * uvs), (per[i] * uvs, vv[j + 1] * uvs)])
        mb.add(verts, fl, ul, band[1] if isband else mat)
    for which, on in (("top", cap_top), ("bot", cap_bottom)):
        if not on:
            continue
        j = len(prof) - 1 if which == "top" else 0
        L = loops[j]
        tris = tessellate_polygon([[Vector((x, y, 0)) for x, y in L]])
        fl, ul = [], []
        for tri in tris:
            tri = mk.ccw_tri(L, tri)
            if which == "bot":
                tri = tri[::-1]
            fl.append(tuple(ids[j][k] for k in tri))
            if which == "top" and top_uv:
                ul.append([top_uv(L[k][0], L[k][1]) for k in tri])
            else:
                ul.append([(L[k][0] * uvs, L[k][1] * uvs) for k in tri])
        mb.add(verts, fl, ul, (top_mat if (which == "top" and top_mat is not None) else mat))


def turned_leg(mb, x, y, z0, z1, r, mat, mat_ring=None, segs=24, style=0, uvs=1.6):
    """Baluster leg between z0 and z1 with max radius r."""
    h = z1 - z0
    if style == 0:
        P = [(0.0, 0.0), (0.75, 0.0), (0.8, 0.02), (0.55, 0.05), (0.6, 0.07), (0.95, 0.12), (1.0, 0.16), (0.85, 0.22), (0.5, 0.34), (0.38, 0.5),
             (0.42, 0.62), (0.62, 0.72), (0.7, 0.76), (0.5, 0.80), (0.55, 0.83), (0.9, 0.86), (0.9, 1.0), (0.0, 1.0)]
    elif style == 1:
        P = [(0.0, 0.0), (0.9, 0.0), (1.0, 0.03), (0.6, 0.07), (0.55, 0.12), (0.7, 0.16), (0.66, 0.5), (0.6, 0.84), (0.75, 0.87), (0.6, 0.9), (1.0, 0.94), (1.0, 1.0), (0.0, 1.0)]
    else:
        P = [(0.0, 0.0), (0.6, 0.0), (0.7, 0.03), (0.45, 0.06), (0.5, 0.1), (0.8, 0.2), (1.0, 0.35), (0.9, 0.5), (0.55, 0.7), (0.5, 0.85), (0.8, 0.9), (0.85, 1.0), (0.0, 1.0)]
    prof = [(p[0] * r, z0 + p[1] * h) for p in P]
    ur = max(1, round(TAU * r * 0.7 * uvs))
    mk.lathe(mb, prof, mat, segments=segs, center=(x, y, 0), uvscale=(ur, uvs), cap=False)


def fluted_column(mb, x, y, z0, z1, r, mat, mat_cap, flutes=16, uvs=1.6, taper=0.86):
    """Classical column: base torus mouldings, fluted shaft with entasis, capital."""
    h = z1 - z0
    bz = h * 0.09
    cz = h * 0.09
    base = [(0.0, 0.0), (1.45, 0.0), (1.45, 0.25), (1.3, 0.3), (1.38, 0.45), (1.38, 0.55), (1.2, 0.7), (1.12, 0.85), (1.12, 1.0), (0.0, 1.0)]
    mk.lathe(mb, [(p[0] * r, z0 + p[1] * bz) for p in base], mat_cap, segments=32, center=(x, y, 0), uvscale=(2, uvs), cap=False)
    cap = [(0.0, 0.0), (taper * 1.08, 0.0), (taper * 1.08, 0.15), (taper * 1.25, 0.35), (1.35, 0.55), (1.5, 0.7), (1.5, 1.0), (0.0, 1.0)]
    mk.lathe(mb, [(p[0] * r, z1 - cz + p[1] * cz) for p in cap], mat_cap, segments=32, center=(x, y, 0), uvscale=(2, uvs), cap=False)
    n = 14
    prof = []
    for i in range(n + 1):
        t = i / n
        rr = r * (1 - (1 - taper) * t ** 1.6)
        prof.append((rr, z0 + bz + (h - bz - cz) * t))

    def rmod(a, j, rr):
        edge = min(j, n - j) / 1.5
        d = 0.085 * min(1.0, edge)
        return rr * (1 - d * abs(math.cos(flutes * a / 2)) ** 1.4)
    ur = max(1, round(TAU * r * uvs))
    mk.lathe(mb, prof, mat, segments=flutes * 6, center=(x, y, 0), uvscale=(ur, uvs), cap=False, rmod=rmod)


def cabriole_leg(mb, x, y, z0, z1, r, mat, outward, uvs=1.6):
    """S-curved leg sweeping outward at the knee and in at the ankle, ending in a pad foot."""
    o = Vector((outward[0], outward[1], 0)).normalized()
    h = z1 - z0
    p0 = Vector((x, y, z1))
    path = mk.bezier(p0, p0 + o * (r * 3.2) + Vector((0, 0, -h * 0.22)), p0 - o * (r * 2.6) + Vector((0, 0, -h * 0.75)),
                     p0 + o * (r * 1.2) + Vector((0, 0, -h + r * 0.5)), 22)

    def sc(t):
        s = 1.25 - 0.75 * math.sin(min(1.0, t * 1.15) * math.pi / 2) + (0.5 * max(0, t - 0.86) / 0.14)
        return (s, s)
    mk.sweep(mb, mk.rounded_rect(r * 2, r * 2, r * 0.7, 3), path, mat, caps=True, uvscale=(max(1, round(8 * r * uvs)), uvs), scale_fn=sc, up_hint=o)
    foot = [(0.0, 0.0), (1.3, 0.0), (1.55, 0.3), (1.3, 0.8), (0.7, 1.0), (0.0, 1.0)]
    f = path[-1]
    mk.lathe(mb, [(p[0] * r, z0 + p[1] * r * 0.9) for p in foot], mat, segments=20, center=(f.x, f.y, 0), uvscale=(1, uvs), cap=False)
