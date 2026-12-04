"""Five scroll piles.  usage: python scrolls.py A [B C D E]"""
import sys, os, math, random
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl, pagekit as pk
import bpy
from mathutils import Vector, Matrix

TEX = os.environ.get("NOTEX") != "1"
PAGES, BACKS, MISC, GLOW, TOMES = 0, 1, 2, 3, 4
PW, PH = 1365, 2048          # page panel (3 x 2 panels in a 4096 atlas)
NAMES = {"A": "GamblersStudy", "B": "ScratchedAncients", "C": "BurntWardScrolls", "D": "NovicesHeap", "E": "Animalia"}
DESC = {
    "A": "Ten dark-academia scrolls of odds, wheels, cards and four-faced dice, studied by a gambling mage. Each tied scroll carries a glowing green tetrahedron seal.",
    "B": "Ten ancient scrolls, worn and frayed, written in a scratched invented script.",
    "C": "Eight burnt scrolls of dark red papyrus on ward geometry and force lattices, studied by a forcefield mage. Charred, ragged ends.",
    "D": "A novice's heap: eighteen mismatched scrolls of first lessons, plus three introductory tomes.",
    "E": "Eleven naturalist scrolls on animalia of sea, land and air, with ink-wash plates.",
}


def panel_rect(i):
    c, r = i % 3, i // 3
    return (c * PW, r * PH, (c + 1) * PW, (r + 1) * PH)


def panel_uv(i, s, t, pad=0.012):
    """(s,t) in 0..1 across the panel (t=0 top of page) -> atlas uv."""
    x0, y0, x1, y1 = panel_rect(i)
    s = pad + (1 - 2 * pad) * s
    t = pad + (1 - 2 * pad) * t
    return ((x0 + (x1 - x0) * s) / 4096, 1 - (y0 + (y1 - y0) * t) / 4096)


def quad_uv(qi, s, t, pad=0.02):
    """Backs atlas: 2x2 quadrants."""
    c, r = qi % 2, qi // 2
    s = pad + (1 - 2 * pad) * s
    t = pad + (1 - 2 * pad) * t
    return ((c + s) / 2, 1 - (r + t) / 2)


def cell_uv(ci, s, t, pad=0.06):
    """Misc atlas: 4x4 cells."""
    c, r = ci % 4, ci // 4
    s = pad + (1 - 2 * pad) * s
    t = pad + (1 - 2 * pad) * t
    return ((c + s) / 4, 1 - (r + t) / 4)


# ====================================================================== geometry
def add_quad(mb, P, uv, mat, want):
    """P: 4 Vectors; flips winding so the normal agrees with `want`."""
    n = (P[1] - P[0]).cross(P[3] - P[0])
    if n.length < 1e-12:
        n = (P[2] - P[1]).cross(P[0] - P[1])
    if n.dot(want) < 0:
        P = [P[0], P[3], P[2], P[1]]
        uv = [uv[0], uv[3], uv[2], uv[1]]
    mb.add(P, [(0, 1, 2, 3)], [uv], mat)


def ragged_profile(n, amp, rng):
    """Torn-edge offsets: a few low-frequency waves plus fine jitter (no saw-tooth)."""
    if not amp:
        return [0.0] * n
    ph = [rng.uniform(0, math.tau) for _ in range(4)]
    fr = [rng.uniform(1.5, 3.5), rng.uniform(4, 8), rng.uniform(9, 15), rng.uniform(18, 30)]
    am = [0.55, 0.3, 0.18, 0.1]
    out = []
    for i in range(n):
        t = i / max(n - 1, 1)
        v = sum(a * math.sin(f * math.tau * t + p_) for a, f, p_ in zip(am, fr, ph))
        out.append(amp * (v + rng.uniform(-0.12, 0.12)))
    return out


def rolled_scroll(L, r_out, gap=0.0022, thick=0.0010, core=0.38, quad=0, page=0, cone=0.0, ragged=0.0, rng=None, spt=16, stations=3):
    """Rolled scroll along local X, centred at origin. Returns MB."""
    rng = rng or random.Random(0)
    mb = mk.MB()
    turns = max(1.5, r_out * (1 - core) / gap)
    n = int(turns * spt)
    th = [math.tau * turns * i / n for i in range(n + 1)]
    ro = [r_out - gap * t / math.tau for t in th]
    arc = [0.0]
    for i in range(1, n + 1):
        arc.append(arc[-1] + ro[i] * (th[i] - th[i - 1]))
    # per-end offsets along X for each spiral vertex (telescoping + ragged)
    def endx(sign):
        rg = ragged_profile(n + 1, ragged, rng)
        out = []
        for i in range(n + 1):
            t = i / n
            out.append(sign * (L / 2 + cone * t * (1 if sign > 0 else -0.35)) + rg[i])
        return out
    xl, xr = endx(-1), endx(1)
    xs = []
    for j in range(stations):
        f = j / (stations - 1)
        xs.append([xl[i] + (xr[i] - xl[i]) * f for i in range(n + 1)])
    bulge = [1.0 + (0.0 if stations < 3 else 0.012 * math.sin(math.pi * j / (stations - 1))) for j in range(stations)]

    def pt(j, i, inner):
        r = (ro[i] - (thick if inner else 0)) * bulge[j]
        return Vector((xs[j][i], r * math.cos(th[i]), r * math.sin(th[i])))
    for j in range(stations - 1):
        f0, f1 = j / (stations - 1), (j + 1) / (stations - 1)
        for i in range(n):
            rad = Vector((0, math.cos((th[i] + th[i + 1]) / 2), math.sin((th[i] + th[i + 1]) / 2)))
            P = [pt(j, i, False), pt(j + 1, i, False), pt(j + 1, i + 1, False), pt(j, i + 1, False)]
            uv = [quad_uv(quad, f0, arc[i] / arc[-1]), quad_uv(quad, f1, arc[i] / arc[-1]), quad_uv(quad, f1, arc[i + 1] / arc[-1]), quad_uv(quad, f0, arc[i + 1] / arc[-1])]
            add_quad(mb, P, uv, BACKS, rad)
            P = [pt(j, i, True), pt(j + 1, i, True), pt(j + 1, i + 1, True), pt(j, i + 1, True)]
            uv = [panel_uv(page, f0, arc[i] / arc[-1]), panel_uv(page, f1, arc[i] / arc[-1]), panel_uv(page, f1, arc[i + 1] / arc[-1]), panel_uv(page, f0, arc[i + 1] / arc[-1])]
            add_quad(mb, P, uv, PAGES, -rad)
    # end caps (the visible spiral edge of the paper)
    for j, sign in ((0, -1), (stations - 1, 1)):
        for i in range(n):
            P = [pt(j, i, False), pt(j, i + 1, False), pt(j, i + 1, True), pt(j, i, True)]
            uv = [cell_uv(2, i / n, 0.1), cell_uv(2, (i + 1) / n, 0.1), cell_uv(2, (i + 1) / n, 0.9), cell_uv(2, i / n, 0.9)]
            add_quad(mb, P, uv, MISC, Vector((sign, 0, 0)))
    # the outer free edge of the sheet and the innermost edge
    for i, tang in ((0, -1), (n, 1)):
        t = Vector((0, -math.sin(th[i]), math.cos(th[i]))) * tang
        for j in range(stations - 1):
            P = [pt(j, i, False), pt(j + 1, i, False), pt(j + 1, i, True), pt(j, i, True)]
            uv = [cell_uv(2, 0.1, 0.1), cell_uv(2, 0.9, 0.1), cell_uv(2, 0.9, 0.9), cell_uv(2, 0.1, 0.9)]
            add_quad(mb, P, uv, MISC, t)
    return mb, ro[-1] - thick


def open_scroll(W, flat, r_roll, page, quad, gap=0.0024, thick=0.0010, rng=None, ragged=0.0, wave=0.004, rolls=(1.0, 1.0)):
    """Partly unrolled scroll. Axis (page width) along local X, sheet runs along +Y, rolls curl upward at both ends."""
    rng = rng or random.Random(0)
    mb = mk.MB()
    pts = []
    spt = 16

    def roll(cy, r_out, out):
        turns = max(1.2, r_out * 0.55 / gap)
        n = int(turns * spt)
        res = []
        for i in range(n + 1):
            k = (n - i) if out else i            # k = steps away from the tangent point at the bottom
            a = -math.pi / 2 - (math.tau * turns * k / n) if out else -math.pi / 2 + (math.tau * turns * k / n)
            r = r_out - gap * turns * k / n
            res.append((cy + r * math.cos(a), r_out + r * math.sin(a)))
        return res
    rl, rr = r_roll * rolls[0], r_roll * rolls[1]
    left = roll(-flat / 2, rl, True)
    right = roll(flat / 2, rr, False)
    nf = 28
    ph = rng.uniform(0, 6)
    mid = [(-flat / 2 + flat * i / nf, wave * math.sin(i / nf * math.pi) * (0.5 + 0.5 * math.sin(i / nf * 9 + ph))) for i in range(1, nf)]
    C = left + mid + right
    m = len(C)
    S = [0.0]
    for i in range(1, m):
        S.append(S[-1] + math.hypot(C[i][0] - C[i - 1][0], C[i][1] - C[i - 1][1]))
    N = []
    for i in range(m):
        a, b = C[max(0, i - 1)], C[min(m - 1, i + 1)]
        ty, tz = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ty, tz) or 1
        N.append((-tz / l, ty / l))
    xl = [-W / 2 + v for v in ragged_profile(m, ragged, rng)]
    xr = [W / 2 + v for v in ragged_profile(m, ragged, rng)]

    def pt(i, side, top):
        x = xl[i] if side == 0 else xr[i]
        o = thick / 2 * (1 if top else -1)
        return Vector((x, C[i][0] + N[i][0] * o, C[i][1] + N[i][1] * o + thick / 2))
    for i in range(m - 1):
        nrm = Vector((0, (N[i][0] + N[i + 1][0]) / 2, (N[i][1] + N[i + 1][1]) / 2))
        t0, t1 = S[i] / S[-1], S[i + 1] / S[-1]
        P = [pt(i, 0, True), pt(i, 1, True), pt(i + 1, 1, True), pt(i + 1, 0, True)]
        # page top (t=0) is at the far roll (+Y); text reads left->right along +X when viewed from -Y
        uv = [panel_uv(page, 0, 1 - t0), panel_uv(page, 1, 1 - t0), panel_uv(page, 1, 1 - t1), panel_uv(page, 0, 1 - t1)]
        add_quad(mb, P, uv, PAGES, nrm)
        P = [pt(i, 0, False), pt(i, 1, False), pt(i + 1, 1, False), pt(i + 1, 0, False)]
        uv = [quad_uv(quad, 0, t0), quad_uv(quad, 1, t0), quad_uv(quad, 1, t1), quad_uv(quad, 0, t1)]
        add_quad(mb, P, uv, BACKS, -nrm)
        for side, sign in ((0, -1), (1, 1)):
            P = [pt(i, side, True), pt(i + 1, side, True), pt(i + 1, side, False), pt(i, side, False)]
            uv = [cell_uv(2, t0, 0.1), cell_uv(2, t1, 0.1), cell_uv(2, t1, 0.9), cell_uv(2, t0, 0.9)]
            add_quad(mb, P, uv, MISC, Vector((sign, 0, 0)))
    return mb, (-flat / 2, rl), (flat / 2, rr)


def rod(mb, L, r, M, knob=1.9, cell=0):
    """Wooden roller with turned finials along local X, transformed by M."""
    sub = mk.MB()
    k = r * knob
    prof = [(0.0, -L / 2 - k * 2.4), (k * 0.5, -L / 2 - k * 2.3), (k, -L / 2 - k * 1.5), (k * 0.9, -L / 2 - k * 0.8), (r * 1.1, -L / 2 - k * 0.5), (k * 0.8, -L / 2 - k * 0.2), (r, -L / 2),
            (r, L / 2), (k * 0.8, L / 2 + k * 0.2), (r * 1.1, L / 2 + k * 0.5), (k * 0.9, L / 2 + k * 0.8), (k, L / 2 + k * 1.5), (k * 0.5, L / 2 + k * 2.3), (0.0, L / 2 + k * 2.4)]
    mk.lathe(sub, prof, MISC, segments=12, cap=False)
    lo, hi = sub.bounds()
    sub.uvs = [[cell_uv(cell, (u % 1.0), min(1.0, v / (L + k * 6))) for (u, v) in f] for f in sub.uvs]
    mb.merge(sub, M @ mk.roty(90))


def ribbon(mb, r, x, M, width=0.012, cell=4, seal=None, rng=None, glow_size=0.032):
    """Band tied round a rolled scroll at local x; optional seal: 'wax' (cell idx) or 'tetra'."""
    rng = rng or random.Random(0)
    sub = mk.MB()
    rr = r + 0.0009
    prof = [(rr - 0.0008, -width / 2), (rr, -width / 2 + 0.001), (rr, width / 2 - 0.001), (rr - 0.0008, width / 2)]
    mk.lathe(sub, prof, MISC, segments=20, cap=False)
    sub.uvs = [[cell_uv(cell, (u * 3) % 1.0 if u < 1 else 0.999, 0.5 + (v - width / 2) / width * 0.8) for (u, v) in f] for f in sub.uvs]
    a = rng.uniform(0.6, 2.4)     # seal sits on the upper side
    R = Matrix.Translation((x, 0, 0)) @ mk.roty(90)
    mb.merge(sub, M @ R)
    c = Vector((x, math.cos(a) * rr, math.sin(a) * rr))
    out = Vector((0, math.cos(a), math.sin(a)))
    # knot + tails
    kn = mk.MB()
    mk.cbox(kn, (width * 0.9, 0.006, 0.004), (0, 0, 0), MISC, chamfer=0.001, uvfn=lambda co, n: cell_uv(cell, 0.5, 0.5))
    for sgn in (-1, 1):
        mk.cbox(kn, (width * 0.6, 0.004, 0.03), (sgn * width * 0.5, -0.004, -0.014), MISC, chamfer=0.0008, rot=mk.euler(20, sgn * 22, 0),
                uvfn=lambda co, n: cell_uv(cell, 0.5 + co.x * 8, 0.5 + co.z * 8))
    q = out.to_track_quat("Z", "X").to_matrix().to_4x4()
    mb.merge(kn, M @ Matrix.Translation(c + out * 0.002) @ q)
    if seal == "tetra":
        s = glow_size
        tet = mk.MB()
        V4 = [Vector((0, 0, s * 0.82)), Vector((s * 0.58, 0, 0)), Vector((-s * 0.29, s * 0.5, 0)), Vector((-s * 0.29, -s * 0.5, 0))]
        for f in ((0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2)):
            P = [V4[i] for i in f]
            cen = sum(V4, Vector()) / 4
            nn = (P[1] - P[0]).cross(P[2] - P[0])
            if nn.dot(sum(P, Vector()) / 3 - cen) < 0:
                P = P[::-1]
            tet.add(P, [(0, 1, 2)], [[(0.5, 0.9), (0.1, 0.1), (0.9, 0.1)]], GLOW)
        for i in range(4):
            for j in range(i + 1, 4):
                mk.tube(tet, [V4[i], V4[j]], s * 0.035, MISC, segs=5, caps=True, uvscale=(0.01, 0.01))
        k0 = len(tet.uvs)
        # frame tubes use the dark metal cell
        tet.uvs = [uv if m == GLOW else [cell_uv(3, 0.5, 0.5)] * len(uv) for uv, m in zip(tet.uvs, tet.mats)]
        tq = mk.euler(rng.uniform(-12, 12), rng.uniform(-12, 12), rng.uniform(0, 360))
        mb.merge(tet, M @ Matrix.Translation(c + out * 0.004) @ q @ tq)
    elif seal is not None:
        w = mk.MB()
        rs = rng.uniform(0.011, 0.014)
        prof = [(0.0, 0.0), (rs, 0.0), (rs * 1.05, 0.0015), (rs * 0.92, 0.003), (rs * 0.8, 0.0026), (0.0, 0.0026)]
        mk.lathe(w, prof, MISC, segments=14, cap=False, rmod=lambda a_, j, r_: r_ * (1 + 0.07 * math.sin(a_ * 3 + j) + 0.05 * math.sin(a_ * 5)))
        w.uvs = [[cell_uv(seal, 0.5 + v_.x / (rs * 2.3), 0.5 + v_.y / (rs * 2.3)) for v_ in (w.verts[i] for i in f)] for f in w.faces]
        mb.merge(w, M @ Matrix.Translation(c + out * 0.003) @ q)


def book(mb, w, d, h, tome_i, M):
    """Closed book lying flat: w (spine length, X) x d (Y) x h thick. Tomes atlas: 3 rows; each row: front | spine | pages."""
    r0, r1 = tome_i / 3, (tome_i + 1) / 3

    def tu(s, t, a, b):
        return (a + (b - a) * (0.02 + 0.96 * s), 1 - (r0 + (r1 - r0) * (0.03 + 0.94 * t)))
    sub = mk.MB()
    ct = 0.004
    # page block
    def page_uv(co, n):
        return tu(0.5 + co.x / w * 0.9, 0.5 + co.z / h * 0.9, 0.80, 1.0)
    mk.cbox(sub, (w - 0.008, d - 0.008, h - 2 * ct), (0, 0.002, 0), TOMES, chamfer=0.0008, uvfn=page_uv)
    def cover_uv(co, n):
        if abs(n.z) > 0.5:
            return tu(0.5 + co.x / w, 0.5 - co.y / d if n.z > 0 else 0.5 + co.y / d, 0.0, 0.62)
        return tu(0.5 + co.x / w, 0.5, 0.62, 0.80)
    mk.cbox(sub, (w, d, ct), (0, 0, h / 2 - ct / 2), TOMES, chamfer=0.0012, uvfn=cover_uv)
    mk.cbox(sub, (w, d, ct), (0, 0, -h / 2 + ct / 2), TOMES, chamfer=0.0012, uvfn=cover_uv)
    def spine_uv(co, n):
        return tu(0.5 + co.x / w, 0.5 + co.z / h, 0.62, 0.80)
    sp = mk.MB()
    xs = [(-(h / 2) * math.sin(math.pi * i / 8), (h / 2) * math.cos(math.pi * i / 8)) for i in range(9)]   # (y offset, z)
    for i in range(8):
        y0, z0 = xs[i]; y1, z1 = xs[i + 1]
        P = [Vector((-w / 2, -d / 2 + y0 * 0.35, z0)), Vector((w / 2, -d / 2 + y0 * 0.35, z0)), Vector((w / 2, -d / 2 + y1 * 0.35, z1)), Vector((-w / 2, -d / 2 + y1 * 0.35, z1))]
        uv = [tu(0, i / 8, 0.62, 0.80), tu(1, i / 8, 0.62, 0.80), tu(1, (i + 1) / 8, 0.62, 0.80), tu(0, (i + 1) / 8, 0.62, 0.80)]
        add_quad(sp, P, uv, TOMES, Vector((0, -1, 0)))
    sub.merge(sp)
    mb.merge(sub, M)


def stack_positions(radii, rng):
    """Pyramid-stack circles (y,z) for the given radii, resting on the floor and on each other."""
    n = len(radii)
    base = max(2, int(math.ceil((math.sqrt(8 * n + 1) - 1) / 2)))
    while base * (base + 1) // 2 < n:
        base += 1
    # trim: use the widest base that still needs at least 2 rows
    rows = []
    idx = 0
    cnt = base
    while idx < n and cnt > 0:
        take = min(cnt, n - idx)
        rows.append(list(range(idx, idx + take)))
        idx += take
        cnt -= 1
    pos = {}
    y = 0.0
    prev = None
    for i in rows[0]:
        r = radii[i]
        y += r if prev is None else radii[prev] + r + rng.uniform(0.0, 0.004)
        pos[i] = (y, r)
        prev = i
    for ri in range(1, len(rows)):
        below = rows[ri - 1]
        for k, i in enumerate(rows[ri]):
            a, b = below[k], below[min(k + 1, len(below) - 1)]
            r = radii[i]
            if a == b:
                pos[i] = (pos[a][0], pos[a][1] + radii[a] + r)
                continue
            (y1, z1), (y2, z2) = pos[a], pos[b]
            R1, R2 = radii[a] + r, radii[b] + r
            dd = math.hypot(y2 - y1, z2 - z1)
            if dd >= R1 + R2:
                pos[i] = ((y1 + y2) / 2, max(z1, z2) + r)
                continue
            aa = (R1 * R1 - R2 * R2 + dd * dd) / (2 * dd)
            hh = math.sqrt(max(0.0, R1 * R1 - aa * aa))
            mx, mz = y1 + aa * (y2 - y1) / dd, z1 + aa * (z2 - z1) / dd
            # upper intersection
            px, pz = mx - hh * (z2 - z1) / dd, mz + hh * (y2 - y1) / dd
            if pz < mz:
                px, pz = mx + hh * (z2 - z1) / dd, mz - hh * (y2 - y1) / dd
            pos[i] = (px, pz)
    cy = sum(p[0] for p in pos.values()) / n
    return {i: (p[0] - cy, p[1]) for i, p in pos.items()}, rows


# ====================================================================== textures
def paper(shape, seed, spec, ragged_dark=True, variant=0):
    """Paper base for this set. Returns Canvas."""
    h, w = shape
    c = tk.Canvas(w, h)
    base = np.array(spec["paper"][variant % len(spec["paper"])], np.float32)
    a, ht = tk.parchment(shape, seed, base=tuple(base), stain=tuple(base * np.array(spec.get("stain", (0.62, 0.52, 0.4)))), fibre=spec.get("fibre", 1.0))
    c.a[:] = a
    c.ht[:] = ht * 0.6
    c.r[:] = spec.get("rough", 0.82) + 0.1 * (tk.fbm(shape, 8, 1.5, seed + 9) - 0.5)
    if spec.get("papyrus"):
        fx = tk.fbm(shape, 90, 0.2, seed + 20, aniso=(1, 40))
        fy = tk.fbm(shape, 90, 0.2, seed + 21, aniso=(40, 1))
        wv = 0.5 * fx + 0.5 * fy
        c.a *= (0.82 + 0.36 * wv[..., None])
        c.ht += (wv - 0.5) * 1.2
    return c


def edge_wear(c, seed, amount=0.5, char=None, margin=0.06):
    """Darken / char toward the panel edges with a ragged noise front."""
    h, w = c.h, c.w
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.minimum(np.minimum(xx, w - 1 - xx) / w, np.minimum(yy, h - 1 - yy) / h)
    n = tk.fbm((h, w), 10, 1.4, seed + 31)
    front = d - margin * (0.4 + 1.2 * n)
    m = 1 - tk.smoothstep(-0.02, 0.03, front)
    if char:
        ch = 1 - tk.smoothstep(-0.035, 0.0, front - 0.012)
        ember = np.clip(1 - np.abs(front - 0.012) / 0.012, 0, 1) * 0.0
        c.paint(m * 0.85, color=char[0], rough=0.95)
        c.paint(ch, color=char[1], rough=1.0)
        c.ht -= ch * 0.8
        # soot bloom further in
        soot = (1 - tk.smoothstep(0.0, 0.16, front)) * (0.4 + 0.6 * n)
        c.a *= (1 - 0.45 * soot)[..., None]
    else:
        c.a *= (1 - amount * m * 0.6)[..., None]
    return m


def burn_holes(c, seed, n=5, char=((0.10, 0.03, 0.02), (0.015, 0.012, 0.01))):
    h, w = c.h, c.w
    rng = random.Random(seed)
    im = tk.new_mask(w, h)
    d = ImageDraw.Draw(im)
    for _ in range(n):
        cx, cy = rng.uniform(0.1, 0.9) * w, rng.uniform(0.1, 0.9) * h
        r = rng.uniform(0.015, 0.05) * w
        d.ellipse((cx - r, cy - r * rng.uniform(0.6, 1.3), cx + r, cy + r * rng.uniform(0.6, 1.3)), fill=255)
    m = tk.blur(tk.mask_arr(im), w * 0.012, wrap=False) + (tk.fbm((h, w), 14, 1.3, seed + 5) - 0.5) * 0.5
    core = tk.smoothstep(0.45, 0.6, m)
    halo = tk.smoothstep(0.15, 0.5, m)
    c.paint(halo * 0.8, color=char[0], rough=0.95)
    c.paint(core, color=char[1], rough=1.0)
    c.ht -= core * 0.8


def abrade(c, ink_total, seed, amount=0.5):
    """Scuffs and scratches that lift ink and lighten the surface."""
    h, w = c.h, c.w
    n = tk.fbm((h, w), 5, 1.6, seed + 51)
    patch = tk.smoothstep(0.55, 0.8, n) * amount
    rng = random.Random(seed + 52)
    im = tk.new_mask(w, h)
    d = ImageDraw.Draw(im)
    for _ in range(int(140 * amount)):
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        a = rng.gauss(0.3, 0.5)
        L = rng.uniform(0.03, 0.25) * w
        d.line((x, y, x + math.cos(a) * L, y + math.sin(a) * L), fill=rng.randint(90, 255), width=rng.choice([1, 1, 2, 3]))
    sc = tk.mask_arr(im)
    return np.clip(patch + sc * 0.8, 0, 1)


SCRIPT_B = tk.Script(77, "scratch", 30)
SCRIPT_C = tk.Script(303, "runic", 26)
SCRIPT_D = tk.Script(404, "cursive", 24)


# ---------- page drawers: fn(p: Page) ----------
M_ = 105


def pagesA():
    def odds(p):
        p.text((PW / 2, 150), "TABLES OF FORTUNE", "cardo_b", 76, anchor="mm")
        p.rule(M_, 215, PW - M_, 215, 4); p.rule(M_ + 60, 232, PW - M_ - 60, 232, 2)
        p.table((M_, 290, PW - M_, 880), 9, 5, 34, header=["Cast", "Ways", "Odds", "Pays", "Edge"],
                fn=lambda r, c, g: [str(r + 1), str(g.randint(1, 6)), f"{g.randint(1, 35)}:{g.randint(1, 6)}", f"{g.randint(1, 30)}", f"{g.uniform(0.5, 9):.1f}%"][c])
        for i in range(6):
            p.die(M_ + 40 + i * 185, 960, 140, i + 1)
        y = p.para((M_, 1170, PW - M_, 1760), "cardo", 37)
        p.hand((PW * 0.66, 1880), "the seventh cast never lies", 50, "green", -4)
        p.tetra(PW * 0.2, 1870, 120, "green", 4, label="IV")

    def wheel(p):
        p.text((PW / 2, 140), "Rota Fortunae", "cardo_i", 84, anchor="mm")
        p.wheel(PW / 2, 720, 480, 18)
        p.arrow(PW / 2, 120 + 90, PW / 2, 228, "red", 6)
        p.para((M_, 1290, PW - M_, 1800), "cardo", 37)
        p.hand((PW * 0.3, 1900), "house keeps 1 in 37", 50, "red", 3)
        p.hand((PW * 0.78, 1250), "weighted?", 46, "green", -12)

    def cards(p):
        p.text((PW / 2, 140), "OF THE FOUR SUITS", "cardo_b", 72, anchor="mm")
        p.rule(M_, 200, PW - M_, 200, 4)
        for i, (k, r) in enumerate((("spade", "A"), ("heart", "K"), ("diamond", "Q"), ("club", "J"))):
            p.card(M_ + 10 + i * 290, 270, 250, 370, k, r)
        p.para((M_, 720, PW - M_, 1220), "cardo", 37)
        p.table((M_ + 80, 1290, PW - M_ - 80, 1700), 6, 4, 32, header=["Hand", "In 52", "Draws", "Ward"])
        p.hand((PW / 2, 1830), "count the aces - then count again", 50, "red", 2)
        for i, k in enumerate(("spade", "heart", "diamond", "club")):
            p.suit(M_ + 120 + i * 300, 1940, 80, k, "red" if k in ("heart", "diamond") else "black")

    def tetras(p):
        p.text((PW / 2, 140), "On the Four-Faced Die", "cardo_i", 78, anchor="mm")
        p.tetra(PW * 0.5, 520, 330, "green", 6, label="I")
        p.tetra(PW * 0.22, 960, 170, "green", 4, label="II")
        p.tetra(PW * 0.78, 960, 170, "green", 4, label="III")
        d = p.ink("black")
        for (x0, y0, x1, y1) in ((PW * 0.5, 800, PW * 0.22, 860), (PW * 0.5, 800, PW * 0.78, 860)):
            d.line((x0, y0, x1, y1), fill=255, width=3)
        p.para((M_, 1180, PW - M_, 1700), "cardo", 37)
        p.hand((PW * 0.5, 1800), "each face a quarter - unless it glows", 48, "green", -3)
        p.table((M_ + 200, 1860, PW - M_ - 200, 1990), 2, 4, 30, header=["I", "II", "III", "IV"], fn=lambda r, c, g: "1/4")

    def prose(p):
        p.initial(M_, 130, 230, "W", "red")
        p.para((M_ + 260, 140, PW - M_, 380), "cardo", 38)
        mid = PW / 2
        p.para((M_, 420, mid - 30, 1930), "cardo", 34)
        p.para((mid + 30, 420, PW - M_, 1500), "cardo", 34)
        p.rule(mid, 420, mid, 1930, 2)
        p.circle_magic(mid + (PW - M_ - mid) / 2 + 15, 1730, 190, "green", n=4, w=4)
        p.hand((PW * 0.75, 1960), "ward vs. loaded dice", 42, "green", 4)

    def ledger(p):
        p.text((PW / 2, 130), "Ledger of Wagers", "cardo_i", 78, anchor="mm")
        p.rule(M_, 195, PW - M_, 195, 4)
        d = p.ink("black")
        f = tk.font("cardo", 38)
        y = 250
        tot = 0
        while y < 1700:
            nm = pk.word(p.rng, 2, 3).capitalize() + " " + pk.word(p.rng, 1, 2)
            v = p.rng.randint(3, 420)
            d.text((M_ + 10, y), nm, fill=255, font=f)
            d.text((PW - M_ - 10, y), f"{v} cr.", fill=255, font=f, anchor="ra")
            for x in range(int(M_ + 20 + d.textlength(nm, font=f)), PW - M_ - 190, 22):
                d.ellipse((x, y + 30, x + 3, y + 33), fill=255)
            if p.rng.random() < 0.25:
                p.rule(M_, y + 24, PW - M_, y + 26 + p.rng.randint(-6, 6), 3, "red")
            y += 62
        p.rule(M_, 1730, PW - M_, 1730, 4)
        d.text((PW - M_ - 10, 1760), "owed: everything", fill=255, font=tk.font("cardo_b", 44), anchor="ra")
        for i in range(14):
            x = M_ + 20 + i * 26 + (i // 5) * 30
            d.line((x, 1880, x, 1960), fill=255, width=4)
        p.hand((PW * 0.72, 1920), "double or nothing", 50, "green", -6)
    return [odds, wheel, cards, tetras, prose, ledger]


def pagesB():
    def cols(ncol, pict):
        def fn(p):
            cw = (PW - 2 * M_) / ncol
            for i in range(ncol):
                top = 150
                if pict and i == pict - 1:
                    p.circle_magic(M_ + cw * (i + 0.5), 420, cw * 0.42, "black", SCRIPT_B, w=5)
                    top = 740
                p.script((M_ + cw * i + 14, top, M_ + cw * (i + 1) - 14, PH - 150), SCRIPT_B, size=p.rng.choice([44, 50, 58]), gap=1.5, width=4)
                if i:
                    p.rule(M_ + cw * i, 150, M_ + cw * i, PH - 150, 2)
            d = p.ink("red")
            for k in range(3):
                SCRIPT_B.draw_glyph(d, p.rng.randrange(30), p.rng.uniform(M_, PW - M_ - 80), p.rng.uniform(200, PH - 300), 70, 110, 7)
        return fn

    def big(p):
        p.script((M_, 150, PW - M_, 560), SCRIPT_B, size=96, gap=1.5, width=8)
        d = p.ink("black")
        # sun / eye / hand pictographs
        cx, cy, r = PW * 0.28, 900, 170
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=7)
        for i in range(12):
            a = math.tau * i / 12
            d.line((cx + math.cos(a) * r * 1.15, cy + math.sin(a) * r * 1.15, cx + math.cos(a) * r * 1.5, cy + math.sin(a) * r * 1.5), fill=255, width=6)
        cx = PW * 0.72
        d.arc((cx - 220, cy - 150, cx + 220, cy + 150), 200, 340, fill=255, width=7)
        d.arc((cx - 220, cy - 150, cx + 220, cy + 150), 20, 160, fill=255, width=7)
        d.ellipse((cx - 60, cy - 60, cx + 60, cy + 60), outline=255, width=7)
        d.ellipse((cx - 18, cy - 18, cx + 18, cy + 18), fill=255)
        p.script((M_, 1180, PW - M_, PH - 150), SCRIPT_B, size=52, gap=1.5, width=4)
    return [cols(2, 0), cols(3, 2), big, cols(1, 0), cols(2, 1), cols(3, 0)]


def pagesC():
    def ward(p):
        p.text((PW / 2, 140), "WARD GEOMETRY", "cardo_b", 78, "gold", anchor="mm")
        p.rule(M_, 205, PW - M_, 205, 4, "gold")
        p.dome(PW / 2, 900, 430, "gold", 3, 6)
        p.hand((PW * 0.2, 330), "holds vs. flame", 46, "white", 8)
        p.para((M_, 1010, PW - M_, 1560), "cardo", 37, "white")
        p.wave_rings(PW * 0.27, 1790, 180, 6, "gold", 3)
        p.circle_magic(PW * 0.72, 1790, 185, "black", SCRIPT_C, n=6, w=4)

    def lattice(p):
        p.text((PW / 2, 140), "On the Lattice", "cardo_i", 84, "gold", anchor="mm")
        p.hexgrid((M_, 230, PW - M_, 980), 62, "gold", 4)
        p.frame((M_, 230, PW - M_, 980), 5, "black", False)
        for i in range(5):
            x = M_ + 140 + i * 240
            p.arrow(x, 1140, x, 1000, "white", 5)
        p.para((M_, 1190, PW - M_, 1700), "cardo", 37, "white")
        p.script((M_, 1760, PW - M_, 1960), SCRIPT_C, 46, "gold", 1.5, 4)

    def sphere(p):
        p.text((PW / 2, 140), "The Closed Aegis", "cardo_i", 80, "gold", anchor="mm")
        d = p.ink("gold")
        cx, cy, r = PW / 2, 700, 430
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=255, width=7)
        for k in range(1, 5):
            rr = r * k / 5
            d.ellipse((cx - rr, cy - r, cx + rr, cy + r), outline=255, width=2)
            d.ellipse((cx - r, cy - rr, cx + r, cy + rr), outline=255, width=2)
        p.circle_magic(cx, cy, 150, "black", SCRIPT_C, n=5, w=4)
        for i in range(8):
            a = math.tau * i / 8
            p.arrow(cx + math.cos(a) * r * 1.32, cy + math.sin(a) * r * 1.32, cx + math.cos(a) * r * 1.05, cy + math.sin(a) * r * 1.05, "white", 5)
        p.para((M_, 1290, PW - M_, 1820), "cardo", 37, "white")
        p.hand((PW / 2, 1920), "it cracked at the ninth strike", 48, "white", -3)

    def prose(p):
        p.initial(M_, 130, 230, "A", "gold")
        p.para((M_ + 260, 140, PW - M_, 380), "cardo", 38, "white")
        p.para((M_, 420, PW - M_, 1250), "cardo", 37, "white")
        p.table((M_ + 60, 1320, PW - M_ - 60, 1750), 6, 4, 32, "gold", header=["Layer", "Span", "Load", "Decay"])
        p.script((M_, 1810, PW - M_, 1960), SCRIPT_C, 44, "black", 1.5, 4)

    def vectors(p):
        p.text((PW / 2, 140), "REPULSION", "cardo_b", 78, "gold", anchor="mm")
        d = p.ink("gold")
        d.line((PW / 2, 260, PW / 2, 1060), fill=255, width=8)
        for i in range(9):
            y = 300 + i * 90
            p.arrow(M_ + 40, y, PW / 2 - 30, y, "white", 4)
            dd = p.ink("white")
            dd.arc((PW / 2 - 30, y - 60, PW / 2 + 200, y + 60), 290, 70, fill=255, width=3)
        p.dome(PW * 0.75, 1050, 210, "gold", 2, 4)
        p.para((M_, 1140, PW - M_, 1700), "cardo", 37, "white")
        p.circle_magic(PW / 2, 1850, 130, "gold", None, n=8, w=3)
    return [ward, lattice, sphere, prose, vectors, ward]


def pagesD():
    def lesson(title, n):
        def fn(p):
            p.text((PW / 2, 130), f"LESSON {n}", "cardo_b", 60, "blue", anchor="mm")
            p.text((PW / 2, 220), title, "cardo_i", 82, anchor="mm")
            p.rule(M_, 285, PW - M_, 285, 4)
            p.circle_magic(PW / 2, 650, 300, "black", None, n=p.rng.choice([3, 5, 6]), w=6)
            for i, s in enumerate(("1.", "2.", "3.", "4.")):
                y = 1040 + i * 190
                p.text((M_, y), s, "cardo_b", 64, "blue")
                p.para((M_ + 100, y + 6, PW - M_, y + 150), "cardo", 40, real=None)
            p.hand((PW * 0.72, 1870), p.rng.choice(["practice!!", "NOT indoors", "ask Master first", "again tomorrow"]), 62, "red", p.rng.uniform(-10, 10))
            d = p.ink("red")
            d.ellipse((PW * 0.72 - 260, 1805, PW * 0.72 + 260, 1940), outline=255, width=4)
        return fn

    def runes(p):
        p.text((PW / 2, 140), "A FIRST ALPHABET", "cardo_b", 70, anchor="mm")
        p.rule(M_, 200, PW - M_, 200, 4)
        d = p.ink("black")
        db = p.ink("blue")
        f = tk.font("cardo", 44)
        for i in range(24):
            cx = M_ + 110 + (i % 4) * 285
            cy = 320 + (i // 4) * 255
            SCRIPT_D.draw_glyph(d, i, cx - 45, cy - 70, 90, 140, 8)
            db.text((cx + 90, cy + 40), "abcdefghiklmnopqrstuvwxy"[i], fill=255, font=f, anchor="mm")
        p.hand((PW / 2, 1900), "copy each one x20", 58, "red", -3)

    def notes(p):
        p.text((M_, 110), "Notes -", "hand", 80, "blue")
        y = 240
        lines = ["wand hand = LEFT (not right!)", "say it slowly", "candle first, then kettle", "do not look at the flame", "Master says: breathe", "why does it smell of toast?",
                 "week 2: light a wick", "week 3: put it OUT", "ask about the cat", "", "remember chalk", "circle must CLOSE"]
        for s in lines:
            p.text((M_ + p.rng.uniform(0, 40), y), s, "hand", 58, "black", angle=0)
            y += 122
        d = p.ink("black")
        # doodles: star, spiral, little cat
        cx, cy = PW * 0.78, 1700
        pts = [(cx + math.cos(-math.pi / 2 + math.tau * i * 2 / 5) * 110, cy + math.sin(-math.pi / 2 + math.tau * i * 2 / 5) * 110) for i in range(6)]
        d.line(pts, fill=255, width=5)
        sp, _ = tk.clothoid(PW * 0.25, 1800, 0, 600, 0.002, 0.06)
        d.line(sp, fill=255, width=4)
        kx, ky = PW * 0.55, 1880
        d.ellipse((kx - 70, ky - 55, kx + 70, ky + 55), outline=255, width=5)
        d.polygon([(kx - 62, ky - 30), (kx - 50, ky - 100), (kx - 18, ky - 50)], outline=255)
        d.polygon([(kx + 62, ky - 30), (kx + 50, ky - 100), (kx + 18, ky - 50)], outline=255)
        d.line((kx - 62, ky - 30, kx - 50, ky - 100, kx - 18, ky - 50), fill=255, width=5)
        d.line((kx + 62, ky - 30, kx + 50, ky - 100, kx + 18, ky - 50), fill=255, width=5)
        for ex in (-28, 28):
            d.ellipse((kx + ex - 8, ky - 14, kx + ex + 8, ky + 2), fill=255)
        for sgn in (-1, 1):
            for dy in (-6, 8):
                d.line((kx + sgn * 20, ky + 18, kx + sgn * 110, ky + 18 + dy), fill=255, width=3)

    def table(p):
        p.text((PW / 2, 140), "The Four Elements & Friends", "cardo_i", 66, anchor="mm")
        p.table((M_, 230, PW - M_, 900), 6, 4, 38, header=["Element", "Sign", "Colour", "Mind!"],
                fn=lambda r, c, g: [["Fire", "Water", "Air", "Earth", "Aether"][r - 1], "", ["red", "blue", "white", "green", "?"][r - 1], ["hot", "wet", "loud", "heavy", "don't"][r - 1]][c])
        d = p.ink("blue")
        for r in range(5):
            SCRIPT_D.draw_glyph(d, r + 3, M_ + (PW - 2 * M_) * 0.375 - 30, 230 + (r + 1.15) * 111.7, 60, 80, 6)
        p.para((M_, 980, PW - M_, 1500), "cardo", 40)
        p.circle_magic(PW * 0.3, 1740, 200, "blue", None, n=4, w=5)
        p.hand((PW * 0.72, 1740), "which one is aether??", 54, "red", 7)
    return [lesson("The Candle Cantrip", "I"), runes, notes, table, lesson("Mending a Cup", "II"), lesson("A Small Light", "III")]


def pagesE():
    def plate(title, sub, draw):
        def fn(p):
            p.frame((M_ - 30, 90, PW - M_ + 30, PH - 90), 5, "black", True)
            p.text((PW / 2, 190), title, "cardo_b", 82, anchor="mm")
            p.text((PW / 2, 275), sub, "cardo_i", 48, "red", anchor="mm")
            p.rule(M_ + 150, 320, PW - M_ - 150, 320, 3)
            draw(p)
        return fn

    def label(p, x, y, s, tx, ty):
        d = p.ink("red")
        d.line((x, y, tx, ty), fill=255, width=2)
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=255)
        p.text((tx, ty - 6), s, "cardo_i", 34, "red", anchor="mb")

    def scale(p, x0, x1, y, s):
        d = p.ink("black")
        d.line((x0, y, x1, y), fill=255, width=3)
        for x in (x0, x1):
            d.line((x, y - 14, x, y + 14), fill=255, width=3)
        p.text(((x0 + x1) / 2, y + 16), s, "cardo_i", 32, anchor="ma")

    def fishes(p):
        p.fish(PW / 2, 620, 880, kind=0)
        label(p, PW / 2 + 60, 500, "pinna dorsalis", PW * 0.75, 400)
        label(p, PW / 2 - 330, 590, "oculus", PW * 0.2, 430)
        scale(p, PW / 2 - 440, PW / 2 + 440, 850, "iii palmi")
        p.fish(PW / 2, 1220, 700, kind=1)
        label(p, PW / 2 + 290, 1220, "cauda", PW * 0.83, 1050)
        p.para((M_, 1520, PW - M_, 1900), "cardo", 36)

    def birds(p):
        p.bird(PW / 2 - 30, 820, 900)
        label(p, PW / 2 + 240, 470, "ala", PW * 0.8, 400)
        label(p, PW / 2 - 440, 660, "rostrum", PW * 0.16, 520)
        d = p.ink("black")
        # feather study
        fx, fy = PW * 0.3, 1500
        d.line((fx - 200, fy + 80, fx + 220, fy - 90), fill=255, width=4)
        for k in range(24):
            t = k / 23
            x, y = fx - 170 + 370 * t, fy + 68 - 150 * t
            l = 70 * math.sin(math.pi * t) + 12
            d.line((x, y, x + l * 0.5, y + l), fill=255, width=2)
            d.line((x, y, x - l * 0.9, y - l * 0.3), fill=255, width=2)
        p.text((fx, fy + 190), "fig. ii - penna", "cardo_i", 34, "red", anchor="mm")
        p.para((PW * 0.52, 1330, PW - M_, 1900), "cardo", 34)

    def beasts(p):
        p.beast(PW / 2 + 40, 800, 1000)
        label(p, PW / 2 - 280, 330 + 70, "cornua", PW * 0.2, 400)
        scale(p, PW / 2 - 300, PW / 2 + 380, 1280, "v pedes")
        p.beast(PW * 0.3, 1650, 480, antlers=False)
        p.para((PW * 0.52, 1420, PW - M_, 1900), "cardo", 34)

    def ceph(p):
        p.octopus(PW / 2, 760, 980)
        label(p, PW / 2 + 60, 500, "pallium", PW * 0.8, 420)
        label(p, PW / 2 - 300, 1000, "bracchium", PW * 0.17, 1210)
        p.jelly(PW * 0.27, 1560, 440)
        p.para((PW * 0.5, 1390, PW - M_, 1900), "cardo", 34)

    def serp(p):
        p.serpent(PW / 2, 620, 1040)
        scale(p, PW / 2 - 520, PW / 2 + 520, 800, "vii cubiti")
        p.serpent(PW / 2, 1080, 760)
        label(p, PW / 2 - 360, 1070, "caput", PW * 0.2, 960)
        p.para((M_, 1300, PW - M_, 1900), "cardo", 36)

    def moths(p):
        p.moth(PW / 2, 690, 800)
        label(p, PW / 2 + 255, 500, "ocellus", PW * 0.83, 400)
        p.moth(PW * 0.28, 1330, 400)
        p.moth(PW * 0.72, 1330, 400)
        p.text((PW / 2, 1560), "fig. i - iii", "cardo_i", 36, "red", anchor="mm")
        p.para((M_, 1620, PW - M_, 1900), "cardo", 36)
    return [plate("PISCES", "of the waters", fishes), plate("AVES", "of the air", birds), plate("MAMMALIA", "of the land", beasts),
            plate("MOLLUSCA", "of the deep", ceph), plate("SERPENTES", "of land and sea", serp), plate("LEPIDOPTERA", "of the night air", moths)]


SPEC = {
    "A": dict(n=10, paper=[(0.74, 0.63, 0.44), (0.66, 0.55, 0.38), (0.78, 0.68, 0.50), (0.60, 0.49, 0.33)], stain=(0.62, 0.5, 0.36), rough=0.8,
              inks={"black": ((0.07, 0.05, 0.04), 0.92), "red": ((0.50, 0.07, 0.05), 0.9), "green": ((0.05, 0.42, 0.22), 0.9)},
              pages=pagesA, wear=0.35, fade=0.2, ribbons=[(0.05, 0.16, 0.10), (0.10, 0.09, 0.08), (0.28, 0.05, 0.05)], seal="tetra",
              rods=0.5, wood=(0.12, 0.07, 0.04), labels=["Fortuna III", "Alea", "Rota"], ragged=0.0, r=(0.016, 0.027), L=(0.26, 0.40)),
    "B": dict(n=10, paper=[(0.58, 0.52, 0.42), (0.50, 0.45, 0.37), (0.63, 0.56, 0.44), (0.45, 0.40, 0.33)], stain=(0.6, 0.55, 0.48), rough=0.92,
              inks={"black": ((0.13, 0.10, 0.08), 0.75), "red": ((0.36, 0.12, 0.08), 0.6)},
              pages=pagesB, wear=0.9, fade=0.6, abrade=0.9, ribbons=[(0.30, 0.25, 0.18), (0.22, 0.2, 0.17), (0.35, 0.3, 0.2)], seal=None,
              rods=0.3, wood=(0.22, 0.18, 0.13), labels=[], ragged=0.006, r=(0.014, 0.03), L=(0.22, 0.42), fibre=1.8),
    "C": dict(n=8, paper=[(0.36, 0.07, 0.055), (0.30, 0.055, 0.05), (0.42, 0.09, 0.06), (0.26, 0.05, 0.045)], stain=(0.55, 0.5, 0.5), rough=0.88, papyrus=True,
              inks={"black": ((0.02, 0.015, 0.015), 0.92), "gold": ((0.86, 0.66, 0.26), 0.92), "white": ((0.86, 0.78, 0.66), 0.7)},
              pages=pagesC, wear=0.6, fade=0.25, char=((0.10, 0.03, 0.02), (0.015, 0.012, 0.01)), holes=5,
              ribbons=[(0.03, 0.03, 0.03), (0.5, 0.38, 0.14), (0.12, 0.1, 0.1)], seal="wax", rods=0.35, wood=(0.05, 0.04, 0.035), labels=[], ragged=0.008,
              r=(0.016, 0.028), L=(0.24, 0.38)),
    "D": dict(n=18, paper=[(0.86, 0.80, 0.66), (0.72, 0.76, 0.78), (0.76, 0.80, 0.66), (0.70, 0.56, 0.38)], stain=(0.8, 0.72, 0.6), rough=0.78,
              inks={"black": ((0.06, 0.06, 0.08), 0.92), "blue": ((0.08, 0.16, 0.5), 0.9), "red": ((0.62, 0.08, 0.06), 0.9)},
              pages=pagesD, wear=0.2, fade=0.12, blots=True, ribbons=[(0.55, 0.1, 0.1), (0.1, 0.2, 0.5), (0.75, 0.6, 0.15)], seal="wax",
              rods=0.25, wood=(0.36, 0.22, 0.10), labels=["Lesson IV", "Primer", "Cantrips", "Runes"], ragged=0.0, r=(0.010, 0.034), L=(0.14, 0.46), tomes=True),
    "E": dict(n=11, paper=[(0.82, 0.74, 0.56), (0.76, 0.68, 0.50), (0.85, 0.78, 0.62), (0.70, 0.62, 0.45)], stain=(0.7, 0.6, 0.45), rough=0.8,
              inks={"wash": ((0.45, 0.33, 0.2), 0.32), "black": ((0.14, 0.09, 0.05), 0.92), "red": ((0.48, 0.12, 0.06), 0.88)},
              pages=pagesE, wear=0.3, fade=0.18, ribbons=[(0.12, 0.25, 0.18), (0.35, 0.22, 0.1), (0.1, 0.18, 0.3)], seal="wax",
              rods=0.6, wood=(0.30, 0.17, 0.08), labels=["Pisces", "Aves", "Mammalia", "Serpentes"], ragged=0.0, r=(0.016, 0.028), L=(0.28, 0.42)),
}


def build_textures(k, texdir, asset, seed):
    spec = SPEC[k]
    rng = random.Random(seed)
    # ---- pages atlas
    C = tk.Canvas(4096, 4096)
    drawers = spec["pages"]()
    for i, fn in enumerate(drawers):
        x0, y0, x1, y1 = panel_rect(i)
        c = paper((PH, PW), seed + 10 * i, spec, variant=i)
        p = pk.Page(PW, PH, seed + i)
        fn(p)
        a, tot = p.compose(c.a, spec["inks"], seed + i, spec["fade"])
        if spec.get("abrade"):
            ab = abrade(c, tot, seed + i, spec["abrade"])
            a = tk.lerp(a, c.a * 1.06, (ab * 0.85)[..., None])
            c.ht += ab * 0.3
        c.a[:] = np.clip(a, 0, 1)
        c.ht += tot * 0.25
        c.r -= tot * 0.12
        if spec.get("blots"):
            b = pk.blots((PH, PW), seed + 70 + i, n=rng.randint(1, 4), size=0.035)
            c.paint(b * 0.9, color=spec["inks"]["black"][0] if rng.random() < 0.6 else spec["inks"]["blue"][0], rough=0.5)
        if spec.get("holes"):
            burn_holes(c, seed + 80 + i, spec["holes"], spec["char"])
        edge_wear(c, seed + 90 + i, spec["wear"], spec.get("char"))
        C.stamp(c, x0, y0)
    C.save(texdir, f"{asset}_Pages", nstrength=2.0, ao_strength=0.4, wrap=False, ao_sigma=4)
    del C
    # ---- backs atlas (4 quadrants)
    B = tk.Canvas(2048, 2048)
    for q in range(4):
        c = paper((1024, 1024), seed + 200 + q, spec, variant=q)
        c.a *= 0.9
        if spec["labels"] and q < len(spec["labels"]):
            p = pk.Page(1024, 1024, seed + 300 + q)
            p.text((512, 70), spec["labels"][q], "cardo_i", 54, "black", anchor="mm")
            p.rule(380, 112, 644, 112, 3)
            a, tot = p.compose(c.a, {"black": spec["inks"]["black"]}, seed, 0.3)
            c.a[:] = a
        if spec.get("abrade"):
            ab = abrade(c, None, seed + 210 + q, spec["abrade"] * 0.6)
            c.a[:] = np.clip(tk.lerp(c.a, c.a * 1.1, (ab * 0.6)[..., None]), 0, 1)
        # handling grime bands near the ends (u = along the scroll axis)
        xx = np.linspace(0, 1, 1024, dtype=np.float32)[None, :]
        ends = 1 - tk.smoothstep(0.0, 0.14, np.minimum(xx, 1 - xx)) * np.ones((1024, 1))
        c.a *= (1 - 0.25 * ends * (0.5 + 0.5 * tk.fbm((1024, 1024), 6, 1.5, seed + 220 + q)))[..., None]
        if spec.get("char"):
            edge_wear(c, seed + 230 + q, spec["wear"], spec["char"], margin=0.09)
        else:
            edge_wear(c, seed + 230 + q, spec["wear"], None, margin=0.05)
        B.stamp(c, (q % 2) * 1024, (q // 2) * 1024)
    B.save(texdir, f"{asset}_Backs", nstrength=2.0, ao_strength=0.3, wrap=False, ao_sigma=4)
    # ---- misc atlas 4x4 cells of 256
    Mi = tk.Canvas(1024, 1024, base=(0.2, 0.2, 0.2), rough=0.6)

    def cell(ci, canvas):
        Mi.stamp(canvas, (ci % 4) * 256, (ci // 4) * 256)
    wd = np.array(spec["wood"], np.float32)
    for ci, mul in ((0, 1.0), (1, 0.6)):
        c = tk.Canvas(256, 256)
        a, ht, pm = tk.wood((256, 256), seed + 400 + ci, dark=tuple(wd * 0.5 * mul), light=tuple(np.clip(wd * 1.5 * mul, 0, 1)), rings=3, along="y")
        c.a[:] = a; c.ht[:] = ht; c.r[:] = 0.42 + 0.2 * pm
        cell(ci, c)
    c = tk.Canvas(256, 256)   # paper edge
    eb = np.array(spec["paper"][0], np.float32) * 0.62
    c.a[:] = eb * (0.75 + 0.5 * tk.fbm((256, 256), 30, 0.5, seed + 410, aniso=(1, 12))[..., None])
    if spec.get("char"):
        c.a *= 0.35
    c.r[:] = 0.9
    cell(2, c)
    c = tk.Canvas(256, 256, base=(0.06, 0.06, 0.065), rough=0.42, metal=1.0)   # dark metal
    c.a *= (0.8 + 0.4 * tk.fbm((256, 256), 20, 1.0, seed + 411)[..., None])
    cell(3, c)
    for i, rc in enumerate(spec["ribbons"]):
        c = tk.Canvas(256, 256, base=rc, rough=0.72)
        wv = tk.fbm((256, 256), 60, 0.2, seed + 420 + i, aniso=(1, 20)) * 0.5 + tk.fbm((256, 256), 60, 0.2, seed + 430 + i, aniso=(20, 1)) * 0.5
        c.a *= (0.7 + 0.6 * wv[..., None])
        c.ht[:] = wv * 1.5
        cell(4 + i, c)
    for i, wc in enumerate(((0.45, 0.04, 0.04), (0.08, 0.07, 0.07), (0.5, 0.36, 0.1))):
        c = tk.Canvas(256, 256, base=wc, rough=0.32)
        m = np.zeros((256, 256), np.float32)
        tk_m = tk.crest_symbol(150, 0.09) if i == 0 else tk.filigree_medallion(180, seed + 440 + i, n=6, r_in=0.1, r_out=0.42, rings=0, depth=1)
        o = (256 - tk_m.shape[0]) // 2
        m[o:o + tk_m.shape[0], o:o + tk_m.shape[0]] = tk_m
        im = tk.new_mask(256, 256)
        ImageDraw.Draw(im).ellipse((34, 34, 222, 222), outline=255, width=6)
        m = tk.blur(np.maximum(m, tk.mask_arr(im)), 1.2, wrap=False)
        c.ht[:] = -m * 3 + tk.fbm((256, 256), 6, 2.0, seed + 450 + i) * 1.5
        c.a *= (1 - 0.35 * m)[..., None]
        cell(8 + i, c)
    Mi.save(texdir, f"{asset}_Misc", nstrength=3.0, ao_strength=0.5, wrap=False, ao_sigma=3)
    if spec.get("tomes"):
        T = tk.Canvas(2048, 2048, base=(0.3, 0.3, 0.3), rough=0.6)
        titles = [("Cantrips", "for Beginners", (0.10, 0.20, 0.42)), ("First Principles", "of Magick", (0.42, 0.10, 0.08)), ("A Primer", "of Runes", (0.10, 0.30, 0.16))]
        for i, (t1, t2, colr) in enumerate(titles):
            y0 = i * 682
            H = 682
            # front cover 0..62%, spine 62..80%, pages 80..100%
            cw = int(2048 * 0.62)
            c = tk.Canvas(cw, H, base=colr, rough=0.62)
            g = tk.fbm((H, cw), 50, 0.5, seed + 500 + i)
            c.a *= (0.75 + 0.5 * g[..., None])
            c.ht[:] = g * 1.2
            m = tk.filigree_border(cw, H, seed + 510 + i, margin=0.05, band=0.13)
            f1 = tk.fit_font("cardo_b", t1, cw * 0.62, 150)
            f2 = tk.fit_font("cardo_i", t2, cw * 0.55, 100)
            m = np.maximum(m, tk.text_mask(cw, H, t1, f1, (cw / 2, H * 0.42)))
            m = np.maximum(m, tk.text_mask(cw, H, t2, f2, (cw / 2, H * 0.62)))
            m = tk.aa(m, 0.8)
            c.paint(m, color=(0.83, 0.66, 0.28), rough=0.3, metal=1.0)
            c.ht -= m * 1.5
            wear = tk.smoothstep(0.6, 0.85, tk.fbm((H, cw), 6, 1.5, seed + 520 + i))
            c.a[:] = tk.lerp(c.a, c.a * 0.6 + 0.12, (wear * 0.5)[..., None])
            T.stamp(c, 0, y0)
            sw = int(2048 * 0.18)
            c = tk.Canvas(sw, H, base=tuple(np.array(colr) * 0.8), rough=0.6)
            g = tk.fbm((H, sw), 40, 0.5, seed + 530 + i)
            c.a *= (0.75 + 0.5 * g[..., None])
            fm = tk.text_mask(sw, H, t1, tk.fit_font("cardo_b", t1, sw * 0.9, 90), (sw / 2, H / 2))
            im = tk.new_mask(sw, H)
            dd = ImageDraw.Draw(im)
            for yy in (H * 0.15, H * 0.3, H * 0.7, H * 0.85):
                dd.line((0, yy, sw, yy), fill=255, width=8)
            fm = tk.aa(np.maximum(fm, tk.mask_arr(im)), 0.8)
            c.paint(fm, color=(0.83, 0.66, 0.28), rough=0.3, metal=1.0)
            c.ht -= fm * 1.5
            T.stamp(c, cw, y0)
            pw_ = 2048 - cw - sw
            c = tk.Canvas(pw_, H, base=(0.84, 0.78, 0.64), rough=0.85)
            ln = tk.fbm((H, pw_), 90, 0.2, seed + 540 + i, aniso=(1, 60))
            c.a *= (0.72 + 0.45 * ln[..., None])
            c.ht[:] = ln * 2
            T.stamp(c, cw + sw, y0)
        T.save(texdir, f"{asset}_Tomes", nstrength=3.0, ao_strength=0.5, wrap=False, ao_sigma=3)


def build(k, asset, texdir, seed):
    spec = SPEC[k]
    if TEX:
        build_textures(k, texdir, asset, seed)
    rng = random.Random(seed + 1)
    mb = mk.MB()
    n = spec["n"]
    n_open = 2 if n >= 15 else 1
    n_loose = 3 if n >= 15 else 2
    n_stack = n - n_open - n_loose
    radii = sorted([rng.uniform(*spec["r"]) for _ in range(n_stack)], reverse=True)
    # biggest at the bottom, with a little shuffle
    for i in range(len(radii) - 1):
        if rng.random() < 0.3:
            radii[i], radii[i + 1] = radii[i + 1], radii[i]
    pos, rows = stack_positions(radii, rng)
    maxL = 0
    scroll_i = 0

    def one(r, M, loose=False):
        nonlocal scroll_i, maxL
        L = rng.uniform(*spec["L"])
        maxL = max(maxL, L)
        has_rod = rng.random() < spec["rods"]
        core = rng.uniform(0.3, 0.45)
        sm, rcore = rolled_scroll(L, r, quad=rng.randrange(4), page=rng.randrange(6), cone=rng.choice([0, 0, 0.004, 0.009]) if not has_rod else 0.0,
                                  ragged=spec["ragged"], rng=rng, core=core)
        roll = mk.rotx(rng.uniform(0, 360))
        mb.merge(sm, M @ roll)
        if has_rod:
            rod(mb, L + 0.004, max(0.003, rcore - 0.0005), M @ roll, cell=rng.choice([0, 1]))
        if rng.random() < (0.85 if spec["seal"] == "tetra" else 0.6):
            ribbon(mb, r, rng.uniform(-L * 0.12, L * 0.12), M @ mk.rotx(rng.uniform(-25, 25)), cell=4 + rng.randrange(3),
                   seal=("tetra" if spec["seal"] == "tetra" else (8 + rng.randrange(3) if spec["seal"] else None)), rng=rng)
        scroll_i += 1
    for i, r in enumerate(radii):
        y, z = pos[i]
        M = Matrix.Translation((rng.uniform(-0.035, 0.035), y + 0.10, z)) @ mk.rotz(rng.uniform(-3.5, 3.5))
        one(r, M)
    ys = [pos[i][0] + 0.10 for i in range(len(radii))]
    zs = [pos[i][1] + radii[i] for i in range(len(radii))]
    ymin, ymax, ztop = min(ys) - max(radii), max(ys) + max(radii), max(zs)
    # loose scrolls on the floor in front and beside
    spots = [(-0.02, ymin - 0.07, 24), (0.06, ymax + 0.065, -17), (-0.28, ymin - 0.16, 68)]
    for j in range(n_loose):
        r = rng.uniform(*spec["r"]) * 0.9
        x, y, yaw = spots[j]
        one(r, Matrix.Translation((x, y, r)) @ mk.rotz(yaw + rng.uniform(-6, 6)))
    # open scrolls
    for j in range(n_open):
        W = rng.uniform(0.24, 0.30)
        flat = rng.uniform(0.30, 0.40)
        rr = rng.uniform(0.012, 0.017)
        om, (ly, lr), (ry, rr2) = open_scroll(W, flat, rr, page=(j * 2) % 6 if k != "D" else (0 if j == 0 else 2), quad=rng.randrange(4), rng=rng,
                                              ragged=spec["ragged"], rolls=(rng.uniform(0.8, 1.2), rng.uniform(0.9, 1.5)))
        if j == 0:
            M = Matrix.Translation((0.10, ymin - 0.36, 0)) @ mk.rotz(rng.uniform(-14, -4))
        else:
            M = Matrix.Translation((-0.42, ymin - 0.05, 0)) @ mk.rotz(rng.uniform(60, 80))
        mb.merge(om, M)
    col = [((-maxL / 2 - 0.04, ymin, 0), (maxL / 2 + 0.04, ymax, ztop))]
    if spec.get("tomes"):
        bx, by = 0.42, ymin - 0.12
        z = 0.0
        for i, (w, d, h) in enumerate(((0.24, 0.17, 0.035), (0.21, 0.15, 0.028), (0.19, 0.14, 0.04))):
            M = Matrix.Translation((bx + rng.uniform(-0.01, 0.01), by + rng.uniform(-0.01, 0.01), z + h / 2)) @ mk.rotz(rng.uniform(-18, 18) + 90)
            book(mb, w, d, h, i, M)
            z += h
        col.append(((bx - 0.1, by - 0.13, 0), (bx + 0.1, by + 0.13, z)))
    return mb, col


def mats(k, asset, texdir):
    det = "T_Detail_Paper_N|10|0.5"
    L = [mk.make_mat(f"M_{asset}_Pages", texdir, f"{asset}_Pages", roughness=0.8, detail=det),
         mk.make_mat(f"M_{asset}_Backs", texdir, f"{asset}_Backs", roughness=0.85, detail=det),
         mk.make_mat(f"M_{asset}_Misc", texdir, f"{asset}_Misc", roughness=0.6)]
    L.append(mk.make_mat(f"M_{asset}_SealGlow", None, None, roughness=0.25, color=(0.02, 0.85, 0.28, 1), emissive=True, emission_strength=2.5))
    if SPEC[k].get("tomes"):
        L.append(mk.make_mat(f"M_{asset}_Tomes", texdir, f"{asset}_Tomes", roughness=0.6))
    return L


if __name__ == "__main__":
    for k in sys.argv[1:]:
        asset = f"SM_Scrolls_{k}_{NAMES[k]}"
        d = pl.asset_dir(asset)
        texdir = os.path.join(d, "textures")
        mk.clear_scene()
        mb, col = build(k, asset, texdir, 3000 + 53 * (ord(k) - 65))
        M = mats(k, asset, texdir)
        used = set(mb.mats)
        # drop unused glow material slot by remapping
        if GLOW not in used:
            keep = [i for i in range(len(M)) if i != GLOW]
            remap = {old: new for new, old in enumerate(keep)}
            mb.mats = [remap[m] for m in mb.mats]
            bpy.data.materials.remove(M[GLOW])
            M = [M[i] for i in keep]
        pl.finish(asset, mb, M, col, desc=DESC[k], lod_ratios=(0.5, 0.2), details=("T_Detail_Paper_N",), sharp_deg=40)
