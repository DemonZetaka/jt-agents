"""Five black/white marble tables with filigree inlay.  usage: python tables_marble.py A [B ...]"""
import sys, os, math
import numpy as np
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl
import tables_common as tc
import bpy
from mathutils import Vector

WHITE = dict(base=(0.93, 0.925, 0.91), vein=(0.17, 0.17, 0.19), cloud=(0.78, 0.78, 0.80))
BLACK = dict(base=(0.022, 0.022, 0.026), vein=(0.93, 0.93, 0.91), cloud=(0.07, 0.07, 0.08))
TOP, MW, MB_, BAND = 0, 1, 2, 3
TEX = os.environ.get("NOTEX") != "1"
UVS = 1.6   # body marble: 1 uv = 0.625 m

NAMES = {"A": "NoirRondo", "B": "BlancConsole", "C": "Octave", "D": "LongAltar", "E": "LowSalon"}
DESC = {
    "A": "Round pedestal dining table. Black marble top with a white filigree medallion, white fluted pedestal, black plinth.",
    "B": "Console table. White marble top with a black rinceau border, black filigree apron, black turned legs, white shelf.",
    "C": "Octagonal side table. Top split into eight alternating black/white wedges with counter-coloured filigree.",
    "D": "Long hall table. White top with black border and central medallion, black filigree apron, six fluted columns.",
    "E": "Low salon table. Black top covered in white filigree, white cabriole legs and apron.",
}


def polish(c, seed, vm, base_r=0.05):
    sm = tk.fbm((c.h, c.w), 3, 1.6, seed + 91)
    scr = tk.fbm((c.h, c.w), 90, 0.3, seed + 92, aniso=(1.0, 14.0))
    c.r[:] = base_r + 0.045 * sm + 0.03 * tk.smoothstep(0.75, 0.95, scr) + 0.03 * vm
    c.ht += 0.04 * (tk.fbm((c.h, c.w), 6, 2.0, seed + 93) - 0.5)


def inlay(c, mask, pal, seed, groove=True):
    """Inlay the opposite marble where mask=1, with a fine joint line."""
    mask = tk.aa(mask, 0.8)
    alb, _ = tk.marble((c.h, c.w), seed + 500, vein_amount=0.35, **pal)
    c.paint(mask, color=alb, rough=0.075)
    if groove:
        b = tk.blur(mask, 1.6, wrap=False)
        edge = np.clip(4 * b * (1 - b), 0, 1) ** 2
        c.paint(edge * 0.55, color=(0.25, 0.25, 0.25), rough=0.35)
        c.ht -= edge * 0.5


def marble_canvas(shape, seed, pal, **kw):
    h, w = shape
    c = tk.Canvas(w, h)
    alb, vm = tk.marble(shape, seed, **pal, **kw)
    c.a[:] = alb
    polish(c, seed, vm)
    return c, vm


def body_tex(texdir, asset, seed):
    for tag, pal, sd in (("White", WHITE, seed + 1), ("Black", BLACK, seed + 2)):
        c, vm = marble_canvas((2048, 2048), sd, pal, scale=1.0, direction=1)
        c.save(texdir, f"{asset}_{tag}", nstrength=1.5, ao_strength=0)


def band_tex(texdir, asset, seed, ground, cells=10):
    pal, opp = (WHITE, BLACK) if ground == "white" else (BLACK, WHITE)
    c, vm = marble_canvas((512, 4096), seed + 5, pal, scale=2.0, vein_amount=0.6)
    m = tk.filigree_strip(4096, 512, seed + 6, cells=cells)
    inlay(c, m, opp, seed + 7)
    c.save(texdir, f"{asset}_Band", nstrength=2.5, ao_strength=0.3)


def mats(asset, texdir):
    det = ""
    return [
        mk.make_mat(f"M_{asset}_Top", texdir, f"{asset}_Top", roughness=0.06),
        mk.make_mat(f"M_{asset}_White", texdir, f"{asset}_White", roughness=0.06),
        mk.make_mat(f"M_{asset}_Black", texdir, f"{asset}_Black", roughness=0.06),
        mk.make_mat(f"M_{asset}_Band", texdir, f"{asset}_Band", roughness=0.06),
    ]


def edge_profile(z_top, t, ogee=0.012):
    zb = z_top - t
    return [(0.022, zb), (0.006, zb + 0.002), (0.0, zb + t * 0.25), (0.0, z_top - t * 0.35), (0.003, z_top - t * 0.18), (ogee * 0.6, z_top - 0.002), (ogee, z_top)]


# ---------------------------------------------------------------- A
def build_A(asset, texdir, seed):
    R, H, T = 0.66, 0.76, 0.04
    S = 4096
    if TEX:
        c, vm = marble_canvas((S, S), seed, BLACK, scale=1.0, vein_amount=0.8)
        m = tk.filigree_medallion(S, seed + 3, n=12, r_in=0.06, r_out=0.455, rings=2)
        inlay(c, m, WHITE, seed)
        c.save(texdir, f"{asset}_Top", nstrength=2.5, ao_strength=0.3, wrap=False)
        body_tex(texdir, asset, seed)
        band_tex(texdir, asset, seed, "white", cells=12)
    mb = mk.MB()
    tc.profile_solid(mb, tc.loop_circle(R, 96), edge_profile(H, T), MB_, UVS, top_uv=lambda x, y: (0.5 + x / (2 * R), 0.5 + y / (2 * R)), top_mat=TOP)
    # drum apron with filigree band
    Rd = 0.50
    tc.profile_solid(mb, tc.loop_circle(Rd, 96), [(0.03, H - T - 0.085), (0.0, H - T - 0.08), (0.0, H - T - 0.008), (0.012, H - T)], MW, UVS,
                     cap_top=False, band=(1, BAND, 2))
    mk.lathe(mb, [(Rd - 0.03, H - T - 0.085), (Rd + 0.008, H - T - 0.088), (Rd + 0.012, H - T - 0.096), (Rd - 0.004, H - T - 0.104), (0.14, H - T - 0.16), (0.0, H - T - 0.16)][::-1],
             MB_, segments=96, uvscale=(4, UVS), cap=False)
    # pedestal
    tc.fluted_column(mb, 0, 0, 0.13, H - T - 0.15, 0.085, MW, MB_, flutes=20, uvs=UVS, taper=0.82)
    mk.torus(mb, 0.105, 0.016, (0, 0, 0.36), MB_, segs=48, rsegs=10, uvscale=(1, 4))
    # plinth
    tc.profile_solid(mb, tc.loop_circle(0.36, 96), [(0.01, 0.0), (0.0, 0.006), (0.0, 0.05), (0.012, 0.062), (0.05, 0.07), (0.07, 0.075), (0.07, 0.105), (0.085, 0.118), (0.2, 0.13)], MB_, UVS)
    mk.lathe(mb, [(0.0, 0.118), (0.17, 0.118), (0.17, 0.13), (0.13, 0.14), (0.0, 0.14)], MW, segments=64, uvscale=(2, UVS), cap=False)
    col = [((-R, -R, H - T), (R, R, H)), ((-0.36, -0.36, 0), (0.36, 0.36, 0.13)), ((-0.11, -0.11, 0.13), (0.11, 0.11, H - T))]
    return mb, col


# ---------------------------------------------------------------- B
def build_B(asset, texdir, seed):
    W, D, H, T = 1.6, 0.4, 0.86, 0.035
    if TEX:
        c, vm = marble_canvas((1024, 4096), seed, WHITE, scale=1.0, vein_amount=1.0)
        m = tk.filigree_border(4096, 1024, seed + 3, margin=0.035, band=0.2)
        # small central cartouche
        med = tk.filigree_medallion(640, seed + 4, n=8, r_in=0.09, r_out=0.44, rings=1)
        m[192:832, 1728:2368] = np.maximum(m[192:832, 1728:2368], med)
        inlay(c, m, BLACK, seed)
        c.save(texdir, f"{asset}_Top", nstrength=2.5, ao_strength=0.3, wrap=False)
        body_tex(texdir, asset, seed)
        band_tex(texdir, asset, seed, "black", cells=10)
    mb = mk.MB()
    tc.profile_solid(mb, tc.loop_rect(W, D, 0.012), edge_profile(H, T), MW, UVS, top_uv=lambda x, y: (0.5 + x / W, 0.5 + y / D), top_mat=TOP)
    aw, ad, ah = W - 0.12, D - 0.08, 0.10
    z1 = H - T
    tc.profile_solid(mb, tc.loop_rect(aw, ad, 0.004, 1), [(0.012, z1 - ah - 0.012), (0.0, z1 - ah), (0.0, z1 - 0.006), (0.006, z1)], MB_, UVS, cap_top=False, band=(1, BAND, 2))
    lx, ly = aw / 2 - 0.035, ad / 2 - 0.035
    for sx in (-1, 1):
        for sy in (-1, 1):
            tc.turned_leg(mb, sx * lx, sy * ly, 0.0, z1 - ah, 0.046, MB_, style=1, uvs=UVS, segs=32)
            mk.torus(mb, 0.034, 0.008, (sx * lx, sy * ly, (z1 - ah) * 0.135), MW, segs=24, rsegs=8)
            mk.torus(mb, 0.034, 0.008, (sx * lx, sy * ly, (z1 - ah) * 0.855), MW, segs=24, rsegs=8)
    # shelf
    tc.profile_solid(mb, tc.loop_rect(aw - 0.02, ad - 0.02, 0.01), [(0.008, 0.11), (0.0, 0.114), (0.0, 0.132), (0.006, 0.136)], MW, UVS)
    col = [((-W / 2, -D / 2, z1), (W / 2, D / 2, H)), ((-aw / 2, -ad / 2, z1 - ah), (aw / 2, ad / 2, z1)), ((-aw / 2, -ad / 2, 0.11), (aw / 2, ad / 2, 0.136))]
    for sx in (-1, 1):
        for sy in (-1, 1):
            col.append(((sx * lx - 0.036, sy * ly - 0.036, 0), (sx * lx + 0.036, sy * ly + 0.036, z1 - ah)))
    return mb, col


# ---------------------------------------------------------------- C
def build_C(asset, texdir, seed):
    R, H, T = 0.38, 0.60, 0.035
    S = 4096
    if TEX:
        cw, _ = marble_canvas((S, S), seed, WHITE, vein_amount=0.9)
        cb, _ = marble_canvas((S, S), seed + 20, BLACK, vein_amount=0.8)
        yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
        cc = (S - 1) / 2
        th = np.arctan2(yy - cc, xx - cc)
        wedge = (np.floor((th + math.pi) / (math.tau / 8) + 0.5).astype(int) % 2).astype(np.float32)   # 1 = black ground
        wedge = tk.aa(wedge, 1.0)
        m = tk.aa(tk.filigree_medallion(S, seed + 3, n=8, r_in=0.07, r_out=0.44, rings=2), 0.8)
        c = tk.Canvas(S, S)
        ground = tk.lerp(cw.a, cb.a, wedge[..., None])
        inl_w, _ = tk.marble((S, S), seed + 600, vein_amount=0.3, **WHITE)
        inl_b, _ = tk.marble((S, S), seed + 601, vein_amount=0.3, **BLACK)
        inl = tk.lerp(inl_b, inl_w, wedge[..., None])   # counter-colour
        c.a[:] = tk.lerp(ground, inl, m[..., None])
        c.r[:] = tk.lerp(tk.lerp(cw.r, cb.r, wedge), 0.075, m)
        # joints: wedge seams + inlay outlines
        seam = np.clip(4 * wedge * (1 - wedge), 0, 1)
        b = tk.blur(m, 1.6, wrap=False)
        edge = np.maximum(np.clip(4 * b * (1 - b), 0, 1) ** 2, seam)
        c.paint(edge * 0.5, color=(0.3, 0.3, 0.3), rough=0.35)
        c.ht -= edge * 0.5
        c.save(texdir, f"{asset}_Top", nstrength=2.5, ao_strength=0.3, wrap=False)
        body_tex(texdir, asset, seed)
        band_tex(texdir, asset, seed, "black", cells=8)
    mb = mk.MB()
    Rc = R / math.cos(math.pi / 8)   # circumradius so flats sit at R
    ext = Rc
    tc.profile_solid(mb, tc.loop_ngon(Rc, 8, phase=math.pi / 8), edge_profile(H, T), MW, UVS, top_uv=lambda x, y: (0.5 + x / (2 * ext), 0.5 + y / (2 * ext)), top_mat=TOP)
    z1 = H - T
    tc.profile_solid(mb, tc.loop_ngon(Rc * 0.62, 8, phase=math.pi / 8), [(0.06, z1 - 0.11), (0.0, z1 - 0.085), (0.0, z1 - 0.008), (0.008, z1)], MB_, UVS, cap_top=False, band=(1, BAND, 4))
    tc.fluted_column(mb, 0, 0, 0.10, z1 - 0.10, 0.07, MW, MB_, flutes=16, uvs=UVS, taper=0.88)
    tc.profile_solid(mb, tc.loop_ngon(0.30, 8, phase=math.pi / 8), [(0.008, 0.0), (0.0, 0.005), (0.0, 0.04), (0.01, 0.048), (0.04, 0.052)], MB_, UVS)
    tc.profile_solid(mb, tc.loop_ngon(0.24, 8, phase=math.pi / 8), [(0.0, 0.05), (0.0, 0.085), (0.01, 0.094), (0.06, 0.10)], MW, UVS)
    col = [((-R, -R, z1), (R, R, H)), ((-0.28, -0.28, 0), (0.28, 0.28, 0.10)), ((-0.1, -0.1, 0.10), (0.1, 0.1, z1))]
    return mb, col


# ---------------------------------------------------------------- D
def build_D(asset, texdir, seed):
    W, D, H, T = 2.4, 1.2, 0.78, 0.045
    if TEX:
        c, vm = marble_canvas((2048, 4096), seed, WHITE, scale=1.0, vein_amount=1.1)
        m = tk.filigree_border(4096, 2048, seed + 3, margin=0.03, band=0.13)
        med = tk.filigree_medallion(1500, seed + 4, n=10, r_in=0.07, r_out=0.46, rings=2)
        y0, x0 = (2048 - 1500) // 2, (4096 - 1500) // 2
        m[y0:y0 + 1500, x0:x0 + 1500] = np.maximum(m[y0:y0 + 1500, x0:x0 + 1500], med)
        for cx in (760, 4096 - 760):
            sm = tk.filigree_medallion(620, seed + 5, n=8, r_in=0.09, r_out=0.45, rings=1)
            m[1024 - 310:1024 + 310, cx - 310:cx + 310] = np.maximum(m[1024 - 310:1024 + 310, cx - 310:cx + 310], sm)
        inlay(c, m, BLACK, seed)
        c.save(texdir, f"{asset}_Top", nstrength=2.5, ao_strength=0.3, wrap=False)
        body_tex(texdir, asset, seed)
        band_tex(texdir, asset, seed, "black", cells=12)
    mb = mk.MB()
    tc.profile_solid(mb, tc.loop_rect(W, D, 0.015), edge_profile(H, T, 0.016), MW, UVS, top_uv=lambda x, y: (0.5 + x / W, 0.5 + y / D), top_mat=TOP)
    z1 = H - T
    aw, ad, ah = W - 0.22, D - 0.22, 0.11
    tc.profile_solid(mb, tc.loop_rect(aw, ad, 0.004, 1), [(0.014, z1 - ah - 0.014), (0.0, z1 - ah), (0.0, z1 - 0.006), (0.006, z1)], MB_, UVS, cap_top=False, band=(1, BAND, 4))
    lx, ly = aw / 2 - 0.06, ad / 2 - 0.06
    pos = [(sx * lx, sy * ly) for sx in (-1, 0, 1) for sy in (-1, 1)]
    for x, y in pos:
        tc.fluted_column(mb, x, y, 0.07, z1 - ah, 0.052, MW, MB_, flutes=16, uvs=UVS, taper=0.86)
        tc.profile_solid(mb, tc.loop_rect(0.17, 0.17, 0.006, 2), [(0.006, 0.0), (0.0, 0.005), (0.0, 0.06), (0.008, 0.07)], MB_, UVS, center=(x, y, 0))
    # H stretcher
    for sy in (-1, 1):
        mk.cbox(mb, (2 * lx, 0.05, 0.04), (0, sy * ly, 0.12), MB_, chamfer=0.006, uvscale=UVS)
    mk.cbox(mb, (0.05, 2 * ly, 0.04), (0, 0, 0.12), MB_, chamfer=0.006, uvscale=UVS)
    col = [((-W / 2, -D / 2, z1), (W / 2, D / 2, H)), ((-aw / 2, -ad / 2, z1 - ah), (aw / 2, ad / 2, z1))]
    for x, y in pos:
        col.append(((x - 0.085, y - 0.085, 0), (x + 0.085, y + 0.085, z1 - ah)))
    return mb, col


# ---------------------------------------------------------------- E
def build_E(asset, texdir, seed):
    W, H, T = 1.1, 0.42, 0.035
    S = 4096
    if TEX:
        c, vm = marble_canvas((S, S), seed, BLACK, vein_amount=0.7)
        m = tk.filigree_border(S, S, seed + 3, margin=0.03, band=0.11)
        med = tk.filigree_medallion(2300, seed + 4, n=16, r_in=0.05, r_out=0.47, rings=2)
        o = (S - 2300) // 2
        m[o:o + 2300, o:o + 2300] = np.maximum(m[o:o + 2300, o:o + 2300], med)
        cbk = tk.corner_block(520, seed + 8)
        for (y, x) in ((560, 560), (560, S - 560 - 520), (S - 560 - 520, 560), (S - 560 - 520, S - 560 - 520)):
            m[y:y + 520, x:x + 520] = np.maximum(m[y:y + 520, x:x + 520], cbk)
        inlay(c, m, WHITE, seed)
        c.save(texdir, f"{asset}_Top", nstrength=2.5, ao_strength=0.3, wrap=False)
        body_tex(texdir, asset, seed)
        band_tex(texdir, asset, seed, "white", cells=10)
    mb = mk.MB()
    tc.profile_solid(mb, tc.loop_rect(W, W, 0.03, 5), edge_profile(H, T), MB_, UVS, top_uv=lambda x, y: (0.5 + x / W, 0.5 + y / W), top_mat=TOP)
    z1 = H - T
    aw, ah = W - 0.14, 0.085
    tc.profile_solid(mb, tc.loop_rect(aw, aw, 0.02, 3), [(0.014, z1 - ah - 0.012), (0.0, z1 - ah), (0.0, z1 - 0.006), (0.006, z1)], MW, UVS, cap_top=False, band=(1, BAND, 4))
    l = aw / 2 - 0.03
    for sx in (-1, 1):
        for sy in (-1, 1):
            tc.cabriole_leg(mb, sx * l, sy * l, 0.0, z1 - ah + 0.02, 0.032, MW, (sx, sy), uvs=UVS)
            mk.uvsphere(mb, 0.03, (sx * (l + 0.035), sy * (l + 0.035), z1 - ah - 0.005), MB_, segs=16, rings=10, scale=(1, 1, 0.8))
    col = [((-W / 2, -W / 2, z1 - ah), (W / 2, W / 2, H))]
    for sx in (-1, 1):
        for sy in (-1, 1):
            col.append(((sx * l - 0.07, sy * l - 0.07, 0), (sx * l + 0.07, sy * l + 0.07, z1 - ah)))
    return mb, col


BUILD = {"A": build_A, "B": build_B, "C": build_C, "D": build_D, "E": build_E}

if __name__ == "__main__":
    for i, k in enumerate(sys.argv[1:]):
        asset = f"SM_MarbleTable_{k}_{NAMES[k]}"
        d = pl.asset_dir(asset)
        texdir = os.path.join(d, "textures")
        mk.clear_scene()
        mb, col = BUILD[k](asset, texdir, 1000 + 37 * (ord(k) - 65))
        pl.finish(asset, mb, mats(asset, texdir), col, desc=DESC[k], lod_ratios=(0.45, 0.15))
