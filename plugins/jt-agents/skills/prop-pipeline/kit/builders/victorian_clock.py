"""VICTORIAN STUDY BRACKET CLOCK - "the clock the Study made for itself".

One hero prop for the dark-academia Victorian Study: a mahogany bracket clock of the kind a room full of
scholars, binders and engravers would build with what is already on their benches.

    * joiner    - mahogany case: moulded plinth, panelled body, framed door with a break-arch opening,
                  cornice and bell ("caddy") top
    * founder   - aged brass: bun feet, flame finials, carrying handle, sight bead, hinges, paterae
    * engraver  - a gilt-brass break-arch dial with a silvered chapter ring, wax-filled Roman numerals,
                  the four emblems hourglass / sun / crescent / eye in the corners, a seven-pointed star in
                  the matted centre and a selector in the arch lettered KEPT / SPENT
    * binder    - the case sides are panelled in the same green morocco as the books on the shelves, with
                  gilt tooling (a key on one side, a flame on the other)
    * all of them - a brass plate on the plinth: NO HOUR IS LOST / THAT IS WRITTEN DOWN, and the maker's
                  mark <+> twice, both times out of the way (foot of the dial, and the plate on the back)

Stages, in the order the file runs them (same as _template.py):
    1. textures   - four sets painted into Canvas objects
                        Mahogany  2048 tiling      French-polished case wood
                        Brass     1024 tiling      aged cast / turned brass
                        Dial      4096 unique      dial plate + motto plate + back plate (all engraved brass)
                        Leather   2048 unique      the two tooled side panels
    2. mesh       - everything in ONE mesh builder, explicit UVs, five material slots
    3. materials  - one Principled material per texture set + constant blued steel for the hands
    4. finish     - LOD0/1/2, UCX boxes, .blend, FBX, manifest, repacked textures

usage:   <python> builders/victorian_clock.py
         NOTEX=1 <python> builders/victorian_clock.py      # geometry only (materials fall back to flat colours)
then:    <python> render.py SM_VictorianStudy_A_BracketClock hero
"""
import sys, os, math, random
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

# Make the kit root importable no matter where this script is launched from. (The builders/ folder itself is
# already on sys.path because this script lives in it, which is how tables_common is found.)
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl
import tables_common as tc

# ---------------------------------------------------------------------------------------------------
# Names, switches, lettering
# ---------------------------------------------------------------------------------------------------
ASSET = "SM_VictorianStudy_A_BracketClock"
SEED = 1887                                   # every random choice hangs off this, so a rebuild is identical
TEX = os.environ.get("NOTEX") != "1"          # NOTEX=1 -> skip texture painting, rebuild the mesh only

# Material slots. Faces are tagged with these while building; the list given to pl.finish() is in this order.
WOOD, BRASS, DIAL, LEATHER, STEEL = 0, 1, 2, 3, 4

# Tiling density. The whole clock is under half a metre and will be looked at from a hand's distance, so the
# tiling sets run at 2048 px per 0.4 m (about 5100 px/m), double the kit's furniture density.
UVS = 2.5

# Every word on the prop. Kept here so the spelling lives in exactly one place.
MOTTO = ("NO HOUR IS LOST", "THAT IS WRITTEN DOWN")       # brass plate on the plinth, two engraved lines
SIGNATURE = "MADE UNDER THE GREEN LAMP"                    # where a maker signs a dial: an arc below the centre
ARCH_WORDS = ("KEPT", "SPENT")                             # the selector in the arch (a real clock says STRIKE / SILENT)
BACK_LINES = ("WIND ON THE EIGHTH DAY", "LET NO HAND TURN IT BACK")   # instruction plate on the back door
ROMAN = ["XII", "I", "II", "III", "IIII", "V", "VI", "VII", "VIII", "IX", "X", "XI"]   # IIII, as clock dials have it

# ---------------------------------------------------------------------------------------------------
# Dimensions (metres). Z up, floor at z = 0, pivot at the centre of the footprint, the dial faces -Y.
# Everything is derived from a short list so that a change of proportion stays consistent.
# ---------------------------------------------------------------------------------------------------
FOOT_H = 0.012                                # brass bun feet
PL_W, PL_D = 0.300, 0.190                     # plinth footprint (the widest part of the clock)
BAND_Z0, BAND_Z1 = 0.026, 0.066               # the flat frieze of the plinth that carries the motto plate
BAND_IN = 0.005                               # how far the frieze sits inside the plinth outline
PL_TOP = 0.084                                # top of the plinth = seat of the case body

BODY_W, BODY_D, BODY_H = 0.256, 0.146, 0.278  # the case body (a plain box; everything else is planted on it)
BODY_Z0, BODY_Z1 = PL_TOP, PL_TOP + BODY_H
YF = -BODY_D / 2                              # y of the body's front face

DOOR_W, DOOR_T = 0.244, 0.015                 # framed front door: overall width and thickness
DOOR_Z0, DOOR_Z1 = BODY_Z0 + 0.004, BODY_Z1 - 0.006
DOOR_YB = YF + 0.001                          # door back sits 1 mm inside the body so no faces are coplanar
DOOR_YF = DOOR_YB - DOOR_T                    # door front

# The dial plate is a 3:4 rectangle so that it maps 1:1 onto a 3072 x 4096 block of the dial texture.
PLATE_W, PLATE_H = 0.180, 0.240
PLATE_Z0 = BODY_Z0 + 0.017                    # world z of the plate's bottom edge
Y_PLATE = YF - 0.002                          # world y of the plate's front surface (12 mm behind the door front)
# Positions ON the plate, measured from its bottom edge / centre line. The texture and the hands both use these.
RING_Z = 0.089                                # centre of the chapter ring
RING_R0, RING_R1 = 0.056, 0.076               # silvered chapter ring, inner / outer radius
ARCH_Z = 0.200                                # centre of the little selector dial in the arch
ARCH_R0, ARCH_R1 = 0.022, 0.031
WIND = ((-0.030, RING_Z - 0.020), (0.030, RING_Z - 0.020))   # the two winding squares

# The break-arch opening cut in the door (world coordinates): a square with a half-round on top of it.
OPEN_HW = 0.085                               # half width of the square part
OPEN_Z0 = PLATE_Z0 + 0.005                    # sill
OPEN_ZS = PLATE_Z0 + 0.178                    # shoulder line = centre of the arch
OPEN_R = 0.056                                # arch radius

SP_W, SP_H = 0.104, 0.208                     # leather side panel (1:2, one 1024 x 2048 texture cell each)
SP_ZC = BODY_Z0 + BODY_H / 2

CN_W, CN_D = 0.290, 0.180                     # cornice outline (the bell top is profiled from the same outline)
CN_Z0 = BODY_Z1
TOP_Z = CN_Z0 + 0.065                         # flat top of the bell, where the handle plate sits

PQ_W, PQ_H = 0.190, 0.036                     # motto plate on the plinth
PQ_Z = (BAND_Z0 + BAND_Z1) / 2
BP_W, BP_H = 0.110, 0.055                     # instruction plate on the back door
BP_Z = BODY_Z0 + BODY_H * 0.62

# ---- dial texture layout (pixels). One 4096 x 4096 sheet of engraved brass:
#   x 0..3072            the dial plate, upright, 17 px per millimetre
#   x 3072.., y 0..3243  the motto plate, drawn landscape then turned a quarter-turn to fit the spare column
#   x 3072.., y 3456..   the back plate, upright, 9 px per millimetre
DT = 4096
PPM = 3072 / PLATE_W                          # dial plate pixels per metre (17067)
PQ_L, PQ_T = int(round(PQ_W * PPM)), int(round(PQ_H * PPM))   # motto plate at the same density: 3243 x 614
BPX, BPY, BPW, BPH = 3072, 3456, 1024, 512    # back plate cell

# ---- colours (sRGB 0..1). For metals the base colour IS the reflection colour.
GILT = (0.74, 0.58, 0.29)                     # lacquered gilt brass of the dial plate, mellowed
SILVER = (0.80, 0.79, 0.74)                   # silvered brass of the chapter ring (matte, slightly warm)
TARNISH = (0.30, 0.21, 0.10)                  # brown oxide where nobody has polished
INK = (0.035, 0.03, 0.03)                     # black engraver's wax in the cuts
GOLD = (0.86, 0.66, 0.28)                     # gold leaf of the binder's tooling
# Deep red-brown mahogany. Dark and light are kept close together on purpose: with a wide range the growth
# rings of tk.wood read as painted stripes on a case this small (seen in the first textured review).
MAHOG = dict(dark=(0.085, 0.030, 0.020), light=(0.20, 0.072, 0.038))


# ---------------------------------------------------------------------------------------------------
# Small 2D helpers for the texture painting
# ---------------------------------------------------------------------------------------------------
def place(dst, src, cx, cy):
    """Max-blend the mask `src` into the mask `dst`, centred on pixel (cx, cy). Clips at the borders.
    Max (not add) so that overlapping strokes stay one stroke instead of becoming brighter."""
    h, w = src.shape
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    xa, ya = max(x0, 0), max(y0, 0)
    xb, yb = min(dst.shape[1], x0 + w), min(dst.shape[0], y0 + h)
    if xb <= xa or yb <= ya:
        return
    dst[ya:yb, xa:xb] = np.maximum(dst[ya:yb, xa:xb], src[ya - y0:yb - y0, xa - x0:xb - x0])


def iso(shape):
    """`aniso` argument that makes tk.fbm isotropic on a non-square canvas. fbm measures frequency in cycles
    per image along each axis, so on a tall canvas its blobs come out tall unless this is passed."""
    h, w = shape
    return (1.0, h / w) if h >= w else (w / h, 1.0)


def cap_font(name, cap_px):
    """A font sized so that its CAPITALS are cap_px tall. Sizes on a dial are thought of in millimetres of
    letter height, not in points, so this is the convenient handle."""
    probe = tk.font(name, 200)
    l, t, r, b = probe.getbbox("H")
    return tk.font(name, 200 * cap_px / (b - t))


def word_tile(text, fnt, spacing=0):
    """One line of text as a mask cropped tight to the ink, so it can be centred exactly where it is placed."""
    l, t, r, b = fnt.getbbox(text)
    w = int((r - l) + spacing * len(text) + fnt.size * 2)
    m = tk.text_mask(w, int(fnt.size * 2.4), text, fnt, spacing=spacing)
    ys, xs = np.nonzero(m > 0.03)
    return m[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def resize_mask(m, w, h):
    """Resample a mask to w x h pixels."""
    im = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8)).resize((max(1, int(w)), max(1, int(h))), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255


def rot_tile(m, deg_cw):
    """Turn a mask clockwise by deg_cw about its centre; the tile grows so nothing is cut off."""
    im = Image.fromarray((np.clip(m, 0, 1) * 255).astype(np.uint8))
    return np.asarray(im.rotate(-deg_cw, resample=Image.BICUBIC, expand=True), np.float32) / 255


def arc_word(dst, text, fnt, cx, cy, radius, centre_deg, spacing=0.0):
    """Write `text` along a circle with the tops of the letters pointing outward, centred on the direction
    centre_deg (clockwise from 12 o'clock). tk.text_arc_mask can only centre a text at the very top or the very
    bottom; the selector in the arch needs one word at upper-left and one at upper-right."""
    d = ImageDraw.Draw(tk.new_mask(8, 8))
    adv = [d.textlength(ch, font=fnt) + spacing for ch in text]
    a = math.radians(centre_deg) - (sum(adv) - spacing) / 2 / radius
    ts = int(fnt.size * 1.8)
    for ch, ad in zip(text, adv):
        ang = a + (ad - spacing) / 2 / radius                      # direction of this letter's centre
        tile = rot_tile(tk.text_mask(ts, ts, ch, fnt), math.degrees(ang))
        place(dst, tile, cx + radius * math.sin(ang), cy - radius * math.cos(ang))
        a += ad / radius


def star7(d, cx, cy, r_out, r_in, lw, facets=True):
    """Seven-pointed star (one of the library's emblems) as an engraver would cut it: the outline, plus a line
    from the centre to every point and every notch so each ray reads as two facets."""
    pts = []
    for k in range(14):
        a = math.pi * k / 7
        r = r_out if k % 2 == 0 else r_in
        pts.append((cx + r * math.sin(a), cy - r * math.cos(a)))
    d.line(pts + pts[:2], fill=255, width=int(lw), joint="curve")
    if facets:
        for k, (x, y) in enumerate(pts):
            d.line((cx, cy, x, y), fill=255, width=max(1, int(lw * (0.7 if k % 2 == 0 else 0.45))))


def emblem(kind, s, lw):
    """Line drawings of the world's emblems, each in an s x s mask with stroke width lw. Drawn here from
    geometry (not from any existing artwork) so that the same marks appear on the dial and on the leather."""
    s = int(s)
    im = tk.new_mask(s, s)
    d = ImageDraw.Draw(im)
    c = (s - 1) / 2
    lw = max(2, int(round(lw)))
    if kind == "hourglass":
        w, h = s * 0.25, s * 0.36
        for sy in (-1, 1):                                          # the two end plates
            d.line((c - w * 1.3, c + sy * h, c + w * 1.3, c + sy * h), fill=255, width=lw * 2)
        for sx in (-1, 1):
            d.line([(c + sx * w, c - h), (c + sx * lw * 0.5, c), (c + sx * w, c + h)], fill=255, width=lw, joint="curve")   # glass
            d.line((c + sx * w * 1.15, c - h, c + sx * w * 1.15, c + h), fill=255, width=max(1, lw // 2))                   # posts
        d.polygon([(c - w * 0.70, c + h - lw), (c + w * 0.70, c + h - lw), (c, c + h * 0.35)], fill=255)    # sand that has fallen
        d.polygon([(c - w * 0.42, c - h * 0.45), (c + w * 0.42, c - h * 0.45), (c, c - h * 0.04)], fill=255)  # sand still to fall
    elif kind == "crescent":
        d.ellipse((c - s * 0.36, c - s * 0.36, c + s * 0.36, c + s * 0.36), fill=255)
        ox, oy, r2 = c + s * 0.17, c - s * 0.03, s * 0.30           # bite a smaller, offset disc out of it
        d.ellipse((ox - r2, oy - r2, ox + r2, oy + r2), fill=0)
        d.ellipse((ox - s * 0.04, c - s * 0.04, ox + s * 0.04, c + s * 0.04), fill=255)   # the star in its arms
    elif kind == "eye":
        up = [(c + s * 0.40 * t, c - s * 0.20 * (1 - t * t)) for t in np.linspace(-1, 1, 25)]
        d.line(up, fill=255, width=lw, joint="curve")               # upper lid
        d.line([(x, 2 * c - y) for x, y in up], fill=255, width=lw, joint="curve")   # lower lid (mirror image)
        d.ellipse((c - s * 0.125, c - s * 0.125, c + s * 0.125, c + s * 0.125), outline=255, width=lw)   # iris
        d.ellipse((c - s * 0.05, c - s * 0.05, c + s * 0.05, c + s * 0.05), fill=255)                    # pupil
        for k in range(-2, 3):                                      # five lashes fanning over the lid
            a = k * 0.32
            d.line((c + s * 0.27 * math.sin(a), c - s * 0.27 * math.cos(a), c + s * 0.38 * math.sin(a), c - s * 0.38 * math.cos(a)),
                   fill=255, width=max(1, int(lw * 0.8)))
    elif kind == "sun":
        d.ellipse((c - s * 0.15, c - s * 0.15, c + s * 0.15, c + s * 0.15), outline=255, width=lw)
        d.ellipse((c - s * 0.045, c - s * 0.045, c + s * 0.045, c + s * 0.045), fill=255)
        for k in range(12):                                         # long and short rays alternate
            a = math.pi * k / 6
            r1 = s * (0.40 if k % 2 == 0 else 0.31)
            d.line((c + s * 0.21 * math.sin(a), c - s * 0.21 * math.cos(a), c + r1 * math.sin(a), c - r1 * math.cos(a)),
                   fill=255, width=lw if k % 2 == 0 else max(1, int(lw * 0.7)))
    elif kind == "key":
        by, bx, br = c - s * 0.25, s * 0.15, s * 0.13               # the bow: an oval ring at the top
        d.ellipse((c - bx, by - br, c + bx, by + br), outline=255, width=int(lw * 1.5))
        d.line((c, by + br, c, c + s * 0.42), fill=255, width=int(lw * 1.6))                                   # shank
        for k in (0.035, 0.085):                                     # two turned collars under the bow
            yy = by + br + s * k
            d.ellipse((c - s * 0.04, yy - s * 0.017, c + s * 0.04, yy + s * 0.017), fill=255)
        d.rectangle((c, c + s * 0.25, c + s * 0.16, c + s * 0.41), fill=255)                                   # solid bit...
        d.rectangle((c + s * 0.095, c + s * 0.305, c + s * 0.17, c + s * 0.345), fill=0)                       # ...with a ward cut
    elif kind == "flame":
        def tongue(k, ox, oy, side):
            # A teardrop: x = sin(u) * sin(u/2)^1.5, y = cos(u); the tip (u = 0) is pushed sideways so it licks.
            pts = []
            for i in range(61):
                u = math.tau * i / 60
                lean = side * 0.13 * ((1 + math.cos(u)) / 2) ** 2
                pts.append((c + ox + k * s * (0.30 * math.sin(u) * abs(math.sin(u / 2)) ** 1.5 + lean),
                            c + oy - k * s * 0.40 * math.cos(u)))
            d.line(pts, fill=255, width=lw, joint="curve")
        tongue(1.00, 0.0, -s * 0.02, 1)                              # the tall middle tongue
        tongue(0.56, -s * 0.19, s * 0.15, -1)                        # a smaller one licking left
        tongue(0.46, s * 0.20, s * 0.19, 1)                          # and a smaller one still on the right
        tongue(0.40, 0.0, s * 0.20, -1)                              # the bright core, low in the middle
    return tk.mask_arr(im)


def engrave(c, mask, depth=2.6, half_px=5.0, fill=INK, strength=0.95):
    """Cut a mask into metal the way a dial is engraved: a V-groove in the height map, filled with black wax.
    The wax is not metallic and is rougher than the plate, which is what makes the lettering read at any angle."""
    mask = np.clip(mask, 0, 1)
    soft = tk.aa(mask, 0.7)                                         # anti-aliased coverage
    c.paint(soft * strength, color=fill, rough=0.62, metal=0.0)
    c.ht -= tk.blur(tk.vcut(mask, half_px), 0.6, wrap=False) * depth


def brass_canvas(w, h, seed, base=GILT):
    """A flat piece of brass plate, brushed along its length, with brown tarnish in soft patches."""
    c = tk.Canvas(w, h, base=base, rough=0.33, metal=1.0)
    br = tk.fbm((h, w), 8, 0.9, seed, aniso=(1, 50))                # long horizontal streaks = brushing
    c.a *= (0.93 + 0.14 * br)[..., None]
    c.r += 0.10 * (br - 0.5)
    c.ht += br * 0.25
    tn = tk.smoothstep(0.35, 1.0, tk.fbm((h, w), 2, 2.3, seed + 1, aniso=iso((h, w))))   # broad and soft-edged
    c.paint(tn * 0.38, color=TARNISH, rough=0.55)
    return c


def stamp_rot(dst, sub, x, y):
    """Paste canvas `sub` into `dst` turned a quarter-turn anticlockwise (its left end goes to the bottom).
    Used to fit the long motto plate into the tall spare column of the dial sheet. Height is rotated with the
    colour, and the normal map is derived from the finished sheet, so the lighting stays correct."""
    r = tk.Canvas(sub.h, sub.w)
    r.a, r.r, r.m, r.ht = (np.rot90(x_, 1).copy() for x_ in (sub.a, sub.r, sub.m, sub.ht))
    dst.stamp(r, x, y)


# ---------------------------------------------------------------------------------------------------
# 1. Textures
# ---------------------------------------------------------------------------------------------------
def paint_dial_plate():
    """The break-arch dial plate, 3072 x 4096 px for 180 x 240 mm. Returns (canvas, extra AO map)."""
    PW, PH = 3072, 4096

    def X(x):                                                       # plate x (m, from the centre line) -> pixel x
        return (x + PLATE_W / 2) * PPM

    def Y(z):                                                       # plate z (m, up from the bottom edge) -> pixel y
        return (PLATE_H - z) * PPM

    def R(r):                                                       # metres -> pixels
        return r * PPM

    # ---- the plate itself: gilt brass, brushed top-to-bottom
    c = tk.Canvas(PW, PH, base=GILT, rough=0.33, metal=1.0)
    brush = tk.fbm((PH, PW), 8, 0.9, SEED + 11, aniso=(50, 1))
    c.a *= (0.93 + 0.14 * brush)[..., None]
    c.r += 0.10 * (brush - 0.5)
    c.ht += brush * 0.25

    # Distance fields from the two dial centres; every ring and disc below is a threshold of one of these.
    yy, xx = np.mgrid[0:PH, 0:PW].astype(np.float32)
    cx, cy = X(0), Y(RING_Z)                                        # centre of the chapter ring
    ax, ay = X(0), Y(ARCH_Z)                                        # centre of the selector in the arch
    rr = np.hypot(xx - cx, yy - cy)
    ra = np.hypot(xx - ax, yy - ay)

    def annulus(field, r0, r1):                                     # anti-aliased ring r0..r1 (pixels)
        return tk.smoothstep(r0 - 1.5, r0 + 1.5, field) * (1 - tk.smoothstep(r1 - 1.5, r1 + 1.5, field))

    # ---- matted centres: the engraver stipples the middle with a punch so polished hands show against it.
    matt = np.maximum(1 - tk.smoothstep(R(RING_R0) - 1.5, R(RING_R0) + 1.5, rr),
                      1 - tk.smoothstep(R(ARCH_R0) - 1.5, R(ARCH_R0) + 1.5, ra))
    stip = tk.fbm((PH, PW), 200, 0.3, SEED + 12, aniso=iso((PH, PW)), hi=520)    # band-passed = even punch marks
    c.paint(matt, color=(0.63, 0.48, 0.24), rough=0.52)
    c.a *= (1 - 0.22 * matt * (stip - 0.5))[..., None]
    c.ht += matt * (stip - 0.5) * 2.2

    # ---- silvered rings: separate rings of brass, silvered matte, sitting proud of the plate
    silver = np.maximum(annulus(rr, R(RING_R0), R(RING_R1)), annulus(ra, R(ARCH_R0), R(ARCH_R1)))
    grain = tk.fbm((PH, PW), 120, 0.5, SEED + 13, aniso=iso((PH, PW)))
    c.paint(silver, color=SILVER, rough=0.42, metal=1.0)
    c.a *= (1 - 0.10 * silver * (grain - 0.5))[..., None]
    c.ht += tk.blur(silver, 2.0, wrap=False) * 1.6                  # soft step up = a bevelled edge in the normal map

    # ---- everything that is engraved goes into ONE mask E, then is cut in one pass.
    im = tk.new_mask(PW, PH)
    d = ImageDraw.Draw(im)

    def circ(x0, y0, r, w):
        d.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), outline=255, width=int(w))

    # minute track at the rim of the chapter ring: two circles with sixty ticks, every fifth one heavy
    circ(cx, cy, R(0.0745), 5)
    circ(cx, cy, R(0.0708), 5)
    circ(cx, cy, R(0.0578), 5)                                      # inner border of the ring
    for i in range(60):
        a = math.tau * i / 60
        s_, c_ = math.sin(a), math.cos(a)
        d.line((cx + s_ * R(0.0708), cy - c_ * R(0.0708), cx + s_ * R(0.0745), cy - c_ * R(0.0745)),
               fill=255, width=13 if i % 5 == 0 else 5)
    # centre: a border circle, and the seven-pointed star around the hand arbor
    circ(cx, cy, R(0.0525), 4)
    star7(d, cx, cy, R(0.0235), R(0.0105), 8)
    # corner pieces: a double roundel per corner with three shrinking dots trailing along each edge
    corners = ((-1, 1, "hourglass"), (1, 1, "sun"), (-1, -1, "crescent"), (1, -1, "eye"))
    for sx, sz, kind in corners:
        ex, ey = X(sx * 0.0679), Y(RING_Z + sz * 0.0679)
        circ(ex, ey, R(0.0125), 5)
        circ(ex, ey, R(0.0110), 3)
        for dist, rad in ((0.0165, 0.0011), (0.0205, 0.0008), (0.0238, 0.0005)):
            for (qx, qy) in ((ex - sx * R(dist), ey), (ex, ey + sz * R(dist))):
                d.ellipse((qx - R(rad), qy - R(rad), qx + R(rad), qy + R(rad)), fill=255)
    # selector in the arch: border circles, a rosette on its centre, a diamond at 12 between the two words
    circ(ax, ay, R(0.0302), 4)
    circ(ax, ay, R(0.0228), 4)
    tk.rosette(d, ax, ay, R(0.0105), petals=8)
    ty = ay - R((ARCH_R0 + ARCH_R1) / 2)
    d.polygon([(ax, ty - 26), (ax + 15, ty), (ax, ty + 26), (ax - 15, ty)], fill=255)
    E = tk.mask_arr(im)

    # Roman numerals. Each is set upright, squeezed if wider than its 30-degree slot, then turned so its foot
    # points at the centre (the way clock dials are engraved: VI stands on its head).
    fnum = cap_font("cardo_b", R(0.0105))
    for i, numeral in enumerate(ROMAN):
        t = word_tile(numeral, fnum, spacing=4)
        if t.shape[1] > R(0.0275):
            t = resize_mask(t, R(0.0275), t.shape[0])
        a = math.radians(30 * i)
        place(E, rot_tile(t, 30 * i), cx + R(0.0643) * math.sin(a), cy - R(0.0643) * math.cos(a))
    # the signature, on an arc under the centre (top=False: reads left to right along the bottom)
    E = np.maximum(E, tk.text_arc_mask(PW, PH, SIGNATURE, cap_font("cardo_b", R(0.0043)), cx, cy, R(0.047), top=False, spacing=8))
    # KEPT / SPENT either side of 12 on the selector ring
    farch = cap_font("cardo_b", R(0.0046))
    arc_word(E, ARCH_WORDS[0], farch, ax, ay, R((ARCH_R0 + ARCH_R1) / 2), -52, spacing=10)
    arc_word(E, ARCH_WORDS[1], farch, ax, ay, R((ARCH_R0 + ARCH_R1) / 2), 52, spacing=10)
    # the four emblems in their roundels
    for sx, sz, kind in corners:
        place(E, emblem(kind, R(0.0185), R(0.00045)), X(sx * 0.0679), Y(RING_Z + sz * 0.0679))
    # the maker's mark <+>, small, at the foot of the plate under VI (where a dial carries its fine print)
    place(E, tk.crest_symbol(int(R(0.0062)), 0.085), X(0), Y(0.0088))
    engrave(c, E, depth=2.6, half_px=5.0)

    # ---- winding holes: a dark hole with a bright bushing, and a ring of key-rub around it
    for wx, wz in WIND:
        dw = np.hypot(xx - X(wx), yy - Y(wz))
        rub = np.exp(-(dw / R(0.0085)) ** 2)                         # years of the key finding the hole
        c.a *= (1 + 0.14 * rub)[..., None]
        c.r -= 0.12 * rub
        bush = annulus(dw, R(0.0036), R(0.0050))
        c.paint(bush, color=(0.86, 0.68, 0.33), rough=0.22, metal=1.0, height=1.2)
        hole = 1 - tk.smoothstep(R(0.0036) - 1.5, R(0.0036) + 1.5, dw)
        c.paint(hole, color=(0.015, 0.012, 0.01), rough=0.9, metal=0.0, height=-6.0)

    # ---- age. Where the door frame meets the plate nobody can reach with a cloth: tarnish and dust collect
    # there, and that is also where the door shades the plate, so the same edge field feeds the AO channel.
    om = tk.new_mask(PW, PH)
    od = ImageDraw.Draw(om)
    od.rectangle((X(-OPEN_HW), Y(0.178), X(OPEN_HW), Y(0.005)), fill=255)
    od.ellipse((X(0) - R(OPEN_R), Y(0.178) - R(OPEN_R), X(0) + R(OPEN_R), Y(0.178) + R(OPEN_R)), fill=255)
    dist = ndi.distance_transform_edt(tk.mask_arr(om) > 0.5).astype(np.float32)   # px inside the visible opening
    edge = 1 - tk.smoothstep(0, R(0.010), dist)
    cloud = tk.fbm((PH, PW), 3, 1.9, SEED + 14, aniso=iso((PH, PW)))
    tarn = tk.smoothstep(0.45, 0.95, cloud * 0.65 + edge * 0.6)
    c.paint(tarn * 0.45, color=TARNISH, rough=0.56)
    dust = (1 - tk.smoothstep(0, R(0.0035), dist)) * (0.5 + 0.5 * cloud)
    c.paint(dust * 0.45, color=(0.11, 0.085, 0.055), rough=0.85, metal=0.3)
    # hairline scratches from a century of dusting: they catch light (rougher, paler) but have no real depth
    rng = random.Random(SEED + 15)
    sm = tk.new_mask(PW, PH)
    sd = ImageDraw.Draw(sm)
    for _ in range(320):
        x0, y0 = rng.uniform(0, PW), rng.uniform(0, PH)
        a, ln = rng.uniform(0, math.tau), rng.uniform(80, 520)
        sd.line((x0, y0, x0 + math.cos(a) * ln, y0 + math.sin(a) * ln), fill=rng.randint(70, 190), width=rng.choice((1, 1, 2)))
    scr = tk.blur(tk.mask_arr(sm), 0.6, wrap=False)
    c.a *= (1 + 0.22 * scr)[..., None]
    c.r += 0.16 * scr
    c.r = np.clip(c.r, 0.05, 1.0)
    return c, (1 - 0.45 * (1 - tk.smoothstep(0, R(0.006), dist))).astype(np.float32)


def paint_motto_plate():
    """The plinth plate, drawn landscape: 3243 x 614 px for 190 x 36 mm. Two engraved lines."""
    c = brass_canvas(PQ_L, PQ_T, SEED + 21)
    im = tk.new_mask(PQ_L, PQ_T)
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, PQ_L - 41, PQ_T - 41), outline=255, width=7)       # engraved double border
    d.rectangle((62, 62, PQ_L - 63, PQ_T - 63), outline=255, width=3)
    for x in (236, PQ_L - 237):                                             # a small star closes each end
        star7(d, x, PQ_T / 2, 62, 27, 4)
    E = tk.mask_arr(im)
    # Both lines are set with ONE font size: size the longer line to the plate, then use that size for both.
    f0 = cap_font("cardo_b", 160)
    widest = max(word_tile(t, f0, spacing=26).shape[1] for t in MOTTO)
    k = min(1.0, (PQ_L - 2 * 350) / widest)
    f = cap_font("cardo_b", 160 * k)
    for t, yy in zip(MOTTO, (PQ_T / 2 - 118, PQ_T / 2 + 118)):
        place(E, word_tile(t, f, spacing=26 * k), PQ_L / 2, yy)
    engrave(c, E, depth=2.8, half_px=6.0)
    # tarnish gathers at the border where polishing rags do not reach; the middle is rubbed bright
    yy_, xx_ = np.mgrid[0:PQ_T, 0:PQ_L].astype(np.float32)
    rim = 1 - tk.smoothstep(0, 150, np.minimum(np.minimum(xx_, PQ_L - xx_), np.minimum(yy_, PQ_T - yy_)))
    c.paint(rim * 0.45, color=TARNISH, rough=0.58)
    return c


def paint_back_plate():
    """The back-door plate: 1024 x 512 px for 110 x 55 mm. The maker's mark <+> over two lines of instruction."""
    c = brass_canvas(BPW, BPH, SEED + 31)
    im = tk.new_mask(BPW, BPH)
    d = ImageDraw.Draw(im)
    d.rectangle((22, 22, BPW - 23, BPH - 23), outline=255, width=4)
    E = tk.mask_arr(im)
    place(E, tk.crest_symbol(210, 0.08), BPW / 2, 132)
    f0 = cap_font("cardo_b", 46)
    widest = max(word_tile(t, f0, spacing=7).shape[1] for t in BACK_LINES)
    k = min(1.0, (BPW - 130) / widest)
    f = cap_font("cardo_b", 46 * k)
    for t, yy in zip(BACK_LINES, (318, 408)):
        place(E, word_tile(t, f, spacing=7 * k), BPW / 2, yy)
    engrave(c, E, depth=2.4, half_px=3.5)
    return c


def paint_leather(seed, kind):
    """One side panel, 1024 x 2048 px for 104 x 208 mm: green morocco with a gilt-tooled border, a roundel
    holding one emblem, two stars and a powdering of small dots, as on the spines of the Study's own books."""
    w, h = 1024, 2048
    c = tk.Canvas(w, h, base=(0.05, 0.15, 0.09), rough=0.5)
    tone = tk.fbm((h, w), 3, 1.8, seed, aniso=iso((h, w)))
    peb = tk.fbm((h, w), 70, 0.5, seed + 1, aniso=iso((h, w)), hi=170)     # pebble grain of goatskin, about 1.5 mm
    green = tk.lerp(tk.col((0.030, 0.095, 0.060)), tk.col((0.070, 0.200, 0.120)), tone[..., None])
    c.a[:] = green * (0.86 + 0.28 * peb[..., None])                        # grain tops are rubbed lighter
    c.ht[:] = tk.smoothstep(0.25, 0.75, peb) * 1.5
    c.r[:] = 0.44 + 0.16 * (1 - peb) + 0.06 * tone                         # tops polished by handling, valleys dull

    # ---- tooling mask: every impression of a hot brass tool
    m = tk.filigree_border(w, h, seed + 2, margin=0.075, band=0.115)       # the binder's roll: a running leaf border
    im = tk.new_mask(w, h)
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, w - 41, h - 41), outline=255, width=7)            # fillets outside the roll...
    d.rectangle((58, 58, w - 59, h - 59), outline=255, width=3)
    d.rectangle((212, 212, w - 213, h - 213), outline=255, width=4)        # ...and one inside it
    ccx, ccy = w / 2, h / 2
    for r_, lw_ in ((262, 7), (240, 3)):                                   # central roundel
        d.ellipse((ccx - r_, ccy - r_, ccx + r_, ccy + r_), outline=255, width=lw_)
    for sy in (-1, 1):                                                     # a seven-pointed star above and below
        star7(d, ccx, ccy + sy * 520, 62, 27, 5)
    # powdering of dots on a staggered lattice; each is struck by hand, so each lands a pixel or two off
    rng = random.Random(seed + 3)
    row = 0
    y = 268.0
    while y < h - 260:
        x = 268.0 + (46.5 if row % 2 else 0.0)
        while x < w - 260:
            clear = math.hypot(x - ccx, y - ccy) > 318 and min(math.hypot(x - ccx, y - (ccy + sy * 520)) for sy in (-1, 1)) > 100
            if clear:
                jx, jy, r_ = x + rng.uniform(-2.5, 2.5), y + rng.uniform(-2.5, 2.5), rng.uniform(4.5, 6.0)
                d.ellipse((jx - r_, jy - r_, jx + r_, jy + r_), fill=255)
            x += 93.0
        y += 80.5
        row += 1
    m = np.maximum(m, tk.mask_arr(im))
    em = emblem(kind, 430, 10)
    if kind == "key":
        em = rot_tile(em, 38)                                              # a key lies at a slant; upright it reads as a cross-and-ring
    place(m, em, ccx, ccy)

    # A tool leaves a dent first ("blind" tooling: pressed, darkened leather); gold leaf then sticks in the dent.
    blind = tk.aa(m, 1.0)
    c.paint(blind * 0.85, color=(0.018, 0.05, 0.035), rough=0.62)
    c.ht -= tk.blur(np.clip(m, 0, 1), 1.5, wrap=False) * 2.4
    # The gold has worn through in soft patches, most of all near the edges where hands lift the clock.
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    rim = 1 - tk.smoothstep(0, 230, np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy)))
    keep = tk.smoothstep(0.10, 0.40, tk.fbm((h, w), 7, 1.5, seed + 5, aniso=iso((h, w))) - 0.20 * rim)
    c.paint(blind * keep * 0.96, color=GOLD, rough=0.30, metal=1.0)
    # scuffed, greyed leather and grime where the panel meets its wooden frame
    c.paint(rim * 0.30 * (0.4 + 0.6 * tone), color=(0.16, 0.20, 0.14), rough=0.68)
    grime = 1 - tk.smoothstep(0, 34, np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy)))
    c.paint(grime * 0.6, color=(0.03, 0.035, 0.025), rough=0.8, metal=0.0)
    return c


def build_textures(texdir):
    """Paint and save the four texture sets. Colours are sRGB 0..1; height is in arbitrary texel units."""
    # ---- Mahogany: tileable, grain along U. Recipe from the wood-table builder (wood + French-polish
    # roughness), in a darker red and at a finer scale for a small case.
    S = 2048
    c = tk.Canvas(S, S)
    albedo, height, pores = tk.wood((S, S), SEED + 1, rings=2.5, stretch=12.0, along="x", figure=0.6, **MAHOG)
    c.a[:] = albedo
    c.ht[:] = height * 0.8
    sheen = tk.fbm((S, S), 3, 1.7, SEED + 2)
    dull = tk.smoothstep(0.55, 0.95, tk.fbm((S, S), 5, 1.6, SEED + 4))     # patches where the polish has sunk
    # Glossy polish, open pores a little duller. The variation is kept small: large swings in roughness show
    # up under a lamp as grey smears rather than as age.
    c.r[:] = np.clip(0.27 + 0.05 * sheen + 0.14 * pores + 0.07 * dull, 0, 1)
    c.a *= (0.94 + 0.12 * tk.fbm((S, S), 2, 2.0, SEED + 3)[..., None])     # broad uneven fading
    c.save(texdir, f"{ASSET}_Mahogany", nstrength=1.8, ao_strength=0)

    # ---- Brass: tileable, for the turned and cast fittings. Darker and browner than the dial: these are
    # handled, not polished.
    S = 1024
    b = tk.Canvas(S, S, base=(0.64, 0.48, 0.23), rough=0.36, metal=1.0)
    lines = tk.fbm((S, S), 10, 0.9, SEED + 5, aniso=(40, 1))               # turning marks running round the part
    b.a *= (0.90 + 0.20 * lines)[..., None]
    b.r += 0.12 * (lines - 0.5)
    spots = tk.fbm((S, S), 4, 1.7, SEED + 6)
    b.paint(tk.smoothstep(0.32, 0.85, spots) * 0.68, color=TARNISH, rough=0.58)
    pits = tk.smoothstep(0.80, 0.95, tk.fbm((S, S), 60, 0.6, SEED + 7))    # casting pits holding dark dirt
    b.paint(pits * 0.6, color=(0.10, 0.075, 0.045), rough=0.8, metal=0.4)
    b.ht[:] = lines * 0.5 - pits * 1.2
    b.save(texdir, f"{ASSET}_Brass", nstrength=2.0, ao_strength=0.4)

    # ---- Dial sheet: assemble the three engraved plates on one 4096 canvas (see the layout note at the top).
    sheet = tk.Canvas(DT, DT, base=GILT, rough=0.35, metal=1.0)
    plate, plate_ao = paint_dial_plate()
    sheet.stamp(plate, 0, 0)
    sheet.ao_extra = np.ones((DT, DT), np.float32)
    sheet.ao_extra[:, :3072] = plate_ao
    del plate
    stamp_rot(sheet, paint_motto_plate(), 3072, 0)
    sheet.stamp(paint_back_plate(), BPX, BPY)
    sheet.save(texdir, f"{ASSET}_Dial", nstrength=2.5, ao_strength=0.5, wrap=False)
    del sheet

    # ---- Leather sheet: the two side panels next to each other (left half = -X side, right half = +X side).
    lt = tk.Canvas(2048, 2048)
    lt.stamp(paint_leather(SEED + 41, "key"), 0, 0)
    lt.stamp(paint_leather(SEED + 51, "flame"), 1024, 0)
    lt.save(texdir, f"{ASSET}_Leather", nstrength=2.2, ao_strength=0.5, wrap=False)


# ---------------------------------------------------------------------------------------------------
# 2. Mesh
# ---------------------------------------------------------------------------------------------------
def grain_uv(vertical):
    """Box-projected tiling UVs with a choice of grain direction. The mahogany texture has its grain along U.
    A joiner runs the grain along the length of every piece, so uprights (stiles, the case sides, the back
    door) swap U and V on their vertical faces."""
    def fn(co, n):
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if az >= ax and az >= ay:
            return (co.x * UVS, co.y * UVS)
        u, v = (co.y, co.z) if ax >= ay else (co.x, co.z)
        return (v * UVS, u * UVS) if vertical else (u * UVS, v * UVS)
    return fn


def clamp01(x, pad=0.004):
    """Keep a unique-texture coordinate just inside its cell so edge faces never sample the neighbour."""
    return min(max(x, pad), 1 - pad)


def opening_path(y):
    """The edge of the door's break-arch opening as a closed loop (anticlockwise seen from the front), plus a
    flag per point saying whether it is a hard 90-degree corner.
    Each hard corner gets a helper point 4 mm before and after it. mk.sweep takes the tangent at a point from
    its two neighbours, so equal spacing either side makes the section sit exactly on the mitre line."""
    d = 0.004
    pts, hard = [], []

    def add(x, z, corner=False):
        pts.append(mk.V(x, y, z))
        hard.append(corner)
    hw, z0, zs, r = OPEN_HW, OPEN_Z0, OPEN_ZS, OPEN_R
    add(-hw, z0, True); add(-hw + d, z0); add(hw - d, z0)             # sill, left to right
    add(hw, z0, True); add(hw, z0 + d); add(hw, zs - d)               # up the right side
    add(hw, zs, True); add(hw - d, zs); add(r + d, zs)                # right shoulder, inward
    add(r, zs, True)                                                  # springing of the arch
    da, n = d / r, 22
    for i in range(n + 1):                                            # over the arch, right to left
        a = da + (math.pi - 2 * da) * i / n
        add(r * math.cos(a), zs + r * math.sin(a))
    add(-r, zs, True); add(-r - d, zs); add(-hw + d, zs)              # left shoulder, outward
    add(-hw, zs, True); add(-hw, zs - d); add(-hw, z0 + d)            # down the left side
    return pts, hard


def build_mesh():
    """Returns (MB, colliders). One mesh builder -> one object per LOD."""
    mb = mk.MB()

    # ---- four brass bun feet. lathe profiles run from the axis at the bottom, out, up, and back to the axis.
    foot = [(0.0, 0.0), (0.011, 0.0), (0.0165, 0.004), (0.0165, 0.007), (0.012, 0.0095), (0.0135, FOOT_H), (0.0, FOOT_H)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            mk.lathe(mb, foot, BRASS, segments=20, center=(sx * (PL_W / 2 - 0.018), sy * (PL_D / 2 - 0.018), 0), cap=False)

    # ---- plinth: one moulded block. profile_solid stacks copies of the outline at (inset, z) pairs, so the
    # list below IS the moulding section read from the bottom up: a torus, the flat frieze, an ogee.
    plinth = [(0.004, FOOT_H), (0.0, FOOT_H + 0.004), (0.0, FOOT_H + 0.010), (0.004, FOOT_H + 0.013),
              (BAND_IN, BAND_Z0), (BAND_IN, BAND_Z1),
              (0.003, BAND_Z1 + 0.002), (0.003, BAND_Z1 + 0.005), (0.006, BAND_Z1 + 0.007),
              (0.012, BAND_Z1 + 0.010), (0.017, BAND_Z1 + 0.016), (0.019, PL_TOP)]
    tc.profile_solid(mb, tc.loop_rect(PL_W, PL_D, 0.005, 3), plinth, WOOD, UVS)

    # ---- motto plate, pinned to the front of the frieze with two brass screws.
    # The plate's texture was turned a quarter-turn (see stamp_rot): along the plate (s) maps to V, and up the
    # plate (t) maps to U running right-to-left inside the column that starts at x = 3072 px.
    y_band = -(PL_D / 2 - BAND_IN)

    def motto_uv(co, n):
        s = clamp01((co.x + PQ_W / 2) / PQ_W)
        t = clamp01((co.z - (PQ_Z - PQ_H / 2)) / PQ_H)
        return ((3072 + (1 - t) * PQ_T) / DT, 1 - (1 - s) * PQ_L / DT)
    mk.cbox(mb, (PQ_W, 0.003, PQ_H), (0, y_band - 0.0005, PQ_Z), DIAL, chamfer=0.0006, uvfn=motto_uv)
    screw = [(0.0, 0.0), (0.0024, 0.0), (0.0024, 0.0004), (0.0014, 0.0011), (0.0, 0.0012)]
    for sx in (-1, 1):
        mk.lathe(mb, screw, BRASS, segments=10, center=(sx * (PQ_W / 2 - 0.007), y_band - 0.002, PQ_Z), axis_rot=mk.rotx(90), cap=False)

    # ---- case body: a plain box with the grain running up it. Door, panels, back and top are planted on.
    mk.cbox(mb, (BODY_W, BODY_D, BODY_H), (0, 0, BODY_Z0 + BODY_H / 2), WOOD, chamfer=0.0025, uvfn=grain_uv(True))

    # ---- side panels: tooled leather set in a small mahogany frame (two uprights, two rails between them).
    for sx in (-1, 1):
        half = 0 if sx < 0 else 1                                    # left half of the leather sheet = -X side

        def leather_uv(co, n, sx=sx, half=half):
            # Seen from outside, the viewer's right is +Y on the +X side and -Y on the -X side.
            s = clamp01((co.y * sx + SP_W / 2) / SP_W, 0.006)
            t = clamp01((co.z - (SP_ZC - SP_H / 2)) / SP_H, 0.003)
            return ((half + s) * 0.5, t)
        mk.cbox(mb, (0.003, SP_W, SP_H), (sx * (BODY_W / 2 + 0.0005), 0, SP_ZC), LEATHER, chamfer=0.0008, uvfn=leather_uv)
        fx = sx * (BODY_W / 2 + 0.002)                               # frame stands 5 mm proud, leather 2 mm
        for sy in (-1, 1):
            mk.cbox(mb, (0.006, 0.008, SP_H + 0.016), (fx, sy * (SP_W / 2 + 0.004), SP_ZC), WOOD, chamfer=0.002, uvfn=grain_uv(True))
            mk.cbox(mb, (0.006, SP_W, 0.008), (fx, 0, SP_ZC + sy * (SP_H / 2 + 0.004)), WOOD, chamfer=0.002, uvfn=grain_uv(False))

    # ---- front door, built as a joiner frames it: two stiles (grain up), a bottom rail, and an arched top
    # rail sawn from one board. Chamfers on the stiles and rail leave a fine V at every joint.
    door_yc = (DOOR_YB + DOOR_YF) / 2
    stile_w = DOOR_W / 2 - OPEN_HW
    for sx in (-1, 1):
        mk.cbox(mb, (stile_w, DOOR_T, DOOR_Z1 - DOOR_Z0), (sx * (OPEN_HW + stile_w / 2), door_yc, (DOOR_Z0 + DOOR_Z1) / 2),
                WOOD, chamfer=0.0025, uvfn=grain_uv(True))
    mk.cbox(mb, (2 * OPEN_HW, DOOR_T, OPEN_Z0 - DOOR_Z0), (0, door_yc, (DOOR_Z0 + OPEN_Z0) / 2), WOOD, chamfer=0.0025, uvfn=grain_uv(False))
    # Arched rail: a rectangle with a half-round bitten out of its lower edge, drawn anticlockwise in (x, z)
    # and extruded. rotx(90) stands the drawing up: drawing y becomes world z, extrusion depth runs toward -Y.
    arch = [(-OPEN_HW, OPEN_ZS)]
    arch += [(OPEN_R * math.cos(a), OPEN_ZS + OPEN_R * math.sin(a)) for a in (math.pi * (1 - i / 32) for i in range(33))]
    arch += [(OPEN_HW, OPEN_ZS), (OPEN_HW, DOOR_Z1), (-OPEN_HW, DOOR_Z1)]
    mk.extrude_poly(mb, arch, 0.0, DOOR_T, WOOD, uvscale=UVS, center=(0, DOOR_YB, 0), rot=mk.rotx(90))

    # ---- brass sight bead round the opening: a small rounded section swept along the opening's edge.
    path, hard = opening_path(DOOR_YF + 0.0005)
    run = [0.0]
    for i in range(1, len(path)):
        run.append(run[-1] + (path[i] - path[i - 1]).length)

    def mitre(s):
        # sweep hands us the fraction of the path length; find the point it belongs to. At a hard corner the
        # section lies on the 45-degree mitre line, so it must be 1/cos(45) wider in the plane of the door or
        # the bead would pinch thin there.
        i = min(range(len(run)), key=lambda k: abs(run[k] - s * run[-1]))
        return (1.0, 1.4142 if hard[i] else 1.0)
    mk.sweep(mb, mk.rounded_rect(0.0045, 0.0055, 0.0016, 2), path, BRASS, closed_path=True, caps=False,
             uvscale=(1, UVS), scale_fn=mitre, up_hint=mk.V(0, -1, 0))

    # ---- door furniture: two hinge barrels on the right edge, a keyhole escutcheon on the left stile, and a
    # lobed brass patera in each spandrel above the arch.
    for hz in (DOOR_Z0 + 0.040, DOOR_Z1 - 0.064):
        mk.lathe(mb, [(0.0, 0.0), (0.0032, 0.0), (0.0032, 0.024), (0.0, 0.024)], BRASS, segments=10,
                 center=(DOOR_W / 2 + 0.0012, DOOR_YF + 0.001, hz), cap=False)
    ex = -(OPEN_HW + stile_w / 2)
    mk.lathe(mb, [(0.0, 0.0), (0.0068, 0.0), (0.0068, 0.0010), (0.0052, 0.0020), (0.0, 0.0020)], BRASS, segments=18,
             center=(ex, DOOR_YF, SP_ZC), axis_rot=mk.rotx(90), cap=False)
    mk.cbox(mb, (0.0020, 0.0008, 0.0058), (ex, DOOR_YF - 0.0020, SP_ZC), STEEL, chamfer=0.0)       # the keyhole itself
    patera = [(0.0, 0.0), (0.0085, 0.0), (0.0085, 0.0012), (0.0066, 0.0026), (0.0044, 0.0017), (0.0030, 0.0017), (0.0020, 0.0040), (0.0, 0.0046)]
    for sx in (-1, 1):
        mk.lathe(mb, patera, BRASS, segments=32, center=(sx * 0.070, DOOR_YF, OPEN_ZS + 0.046), axis_rot=mk.rotx(90), cap=False,
                 rmod=lambda a, j, r: r * (1 + 0.09 * math.cos(8 * a)) if 1 <= j <= 3 else r)      # eight petals on the rim

    # ---- dial plate: a flat sheet behind the door. Its front face covers the left 3072 px of the dial sheet.
    def plate_uv(co, n):
        return (clamp01((co.x + PLATE_W / 2) / PLATE_W, 0.002) * 3072 / DT, clamp01((co.z - PLATE_Z0) / PLATE_H, 0.002))
    mk.cbox(mb, (PLATE_W, 0.002, PLATE_H), (0, Y_PLATE + 0.001, PLATE_Z0 + PLATE_H / 2), DIAL, chamfer=0.0, uvfn=plate_uv)

    # ---- hands: real blued-steel geometry standing off the plate, so they cast shadows and can be re-posed.
    # Each outline is drawn pointing up (+y), anticlockwise, with the arbor at the origin. roty() turns it
    # clockwise as seen from the front; rotx(90) stands it up against the dial.
    def hand(poly, deg_cw, plate_z, standoff, thick=0.0010):
        mk.extrude_poly(mb, poly, 0.0, thick, STEEL, uvscale=1.0, center=(0, Y_PLATE - standoff, PLATE_Z0 + plate_z),
                        rot=mk.roty(deg_cw) @ mk.rotx(90))
    hour = [(-0.0020, -0.008), (0.0020, -0.008), (0.0036, 0.0), (0.0024, 0.022), (0.0075, 0.032), (0.0064, 0.039),
            (0.0, 0.0505), (-0.0064, 0.039), (-0.0075, 0.032), (-0.0024, 0.022), (-0.0036, 0.0)]            # spade
    minute = [(-0.0016, -0.012), (0.0016, -0.012), (0.0030, 0.0), (0.0018, 0.042), (0.0031, 0.052),
              (0.0, 0.0715), (-0.0031, 0.052), (-0.0018, 0.042), (-0.0030, 0.0)]                             # spear
    pointer = [(-0.0011, -0.004), (0.0011, -0.004), (0.0021, 0.0), (0.0009, 0.014), (0.0, 0.0195), (-0.0009, 0.014), (-0.0021, 0.0)]
    # Nine minutes past ten: the hands frame XII and leave the signature under the centre clear.
    hand(hour, 30 * 10 + 9 / 2, RING_Z, 0.0030)
    hand(minute, 6 * 9, RING_Z, 0.0050)
    hand(pointer, -52, ARCH_Z, 0.0022, thick=0.0008)                 # the selector rests on KEPT
    boss = [(0.0, 0.0), (0.0022, 0.0), (0.0022, 0.0062), (0.0048, 0.0062), (0.0048, 0.0070), (0.0030, 0.0080), (0.0, 0.0084)]
    mk.lathe(mb, boss, BRASS, segments=16, center=(0, Y_PLATE, PLATE_Z0 + RING_Z), axis_rot=mk.rotx(90), cap=False)
    mk.lathe(mb, [(0.0, 0.0), (0.0012, 0.0), (0.0012, 0.0032), (0.0026, 0.0032), (0.0018, 0.0042), (0.0, 0.0045)], BRASS, segments=12,
             center=(0, Y_PLATE, PLATE_Z0 + ARCH_Z), axis_rot=mk.rotx(90), cap=False)

    # ---- cornice and bell top, one profile: cyma cornice, a flat ledge for the finials, then the concave-
    # then-convex sweep of the bell up to a flat platform. Inset 0.017 at the foot matches the body exactly.
    z = CN_Z0
    top = [(0.017, z), (0.016, z + 0.003), (0.010, z + 0.006), (0.006, z + 0.011), (0.002, z + 0.013), (0.0, z + 0.015),
           (0.0, z + 0.020), (0.003, z + 0.022),
           (0.026, z + 0.023), (0.028, z + 0.030), (0.034, z + 0.039), (0.044, z + 0.047), (0.050, z + 0.051),
           (0.055, z + 0.057), (0.056, z + 0.063), (0.058, TOP_Z)]
    tc.profile_solid(mb, tc.loop_rect(CN_W, CN_D, 0.004, 3), top, WOOD, UVS, cap_bottom=False)

    # ---- handle: a wooden pad, two turned brass posts, and a bail that swells in the middle for the hand.
    mk.cbox(mb, (0.140, 0.044, 0.005), (0, 0, TOP_Z + 0.0025), WOOD, chamfer=0.0015, uvscale=UVS)
    hz = TOP_Z + 0.005
    post = [(0.0, 0.0), (0.009, 0.0), (0.009, 0.002), (0.005, 0.004), (0.004, 0.008), (0.0062, 0.011), (0.0062, 0.014), (0.0, 0.015)]
    for sx in (-1, 1):
        mk.lathe(mb, post, BRASS, segments=16, center=(sx * 0.052, 0, hz), cap=False)
        mk.uvsphere(mb, 0.0062, (sx * 0.052, 0, hz + 0.014), BRASS, segs=14, rings=8)              # pivot knuckle
    bail = mk.bezier((-0.052, 0, hz + 0.014), (-0.063, 0, hz + 0.058), (0.063, 0, hz + 0.058), (0.052, 0, hz + 0.014), 28)
    mk.tube(mb, bail, 0.0036, BRASS, segs=12, caps=True, uvscale=(1, UVS),
            scale_fn=lambda t: (1 + 0.55 * math.sin(math.pi * t) ** 2,) * 2, up_hint=mk.V(0, 1, 0))

    # ---- four flame finials on the cornice ledge. rmod flutes the upper rows and shifts the flutes a little
    # on each row, which twists them into a spiral flame; the urn below stays round.
    fin = [(0.0, 0.0), (0.008, 0.0), (0.008, 0.003), (0.005, 0.005), (0.0042, 0.009), (0.0088, 0.014), (0.0094, 0.019),
           (0.0075, 0.024), (0.0050, 0.029), (0.0030, 0.034), (0.0014, 0.038), (0.0, 0.041)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            mk.lathe(mb, fin, BRASS, segments=20, center=(sx * 0.131, sy * 0.076, CN_Z0 + 0.022), cap=False,
                     rmod=lambda a, j, r: r * (1 + 0.14 * math.cos(5 * (a + 0.45 * j))) if 5 <= j <= 10 else r)

    # ---- back: a plain planted door with a turned knob, and the instruction plate bearing the maker's mark.
    yb = BODY_D / 2
    mk.cbox(mb, (0.200, 0.004, 0.230), (0, yb + 0.001, SP_ZC), WOOD, chamfer=0.0015, uvfn=grain_uv(True))

    def back_uv(co, n):
        s = clamp01((BP_W / 2 - co.x) / BP_W)                        # read from behind: the viewer's right is -X
        t = clamp01((co.z - (BP_Z - BP_H / 2)) / BP_H)
        return ((BPX + s * BPW) / DT, 1 - (BPY + (1 - t) * BPH) / DT)
    mk.cbox(mb, (BP_W, 0.0015, BP_H), (0, yb + 0.0035, BP_Z), DIAL, chamfer=0.0004, uvfn=back_uv)
    knob = [(0.0, 0.0), (0.004, 0.0), (0.0035, 0.004), (0.007, 0.007), (0.0075, 0.010), (0.005, 0.0125), (0.0, 0.013)]
    mk.lathe(mb, knob, BRASS, segments=16, center=(-0.085, yb + 0.003, SP_ZC), axis_rot=mk.rotx(-90), cap=False)

    # ---- collision: five boxes, one per mass (plinth and feet, case, cornice, bell top, handle).
    colliders = [
        ((-PL_W / 2, -PL_D / 2, 0.0), (PL_W / 2, PL_D / 2, PL_TOP)),
        ((-BODY_W / 2 - 0.005, DOOR_YF, BODY_Z0), (BODY_W / 2 + 0.005, yb + 0.004, BODY_Z1)),
        ((-CN_W / 2, -CN_D / 2, CN_Z0), (CN_W / 2, CN_D / 2, CN_Z0 + 0.023)),
        ((-CN_W / 2 + 0.026, -CN_D / 2 + 0.026, CN_Z0 + 0.023), (CN_W / 2 - 0.026, CN_D / 2 - 0.026, hz)),
        ((-0.062, -0.009, hz), (0.062, 0.009, hz + 0.053)),
    ]
    return mb, colliders


# ---------------------------------------------------------------------------------------------------
# 3 + 4. Materials and finishing
# ---------------------------------------------------------------------------------------------------
if __name__ == "__main__":
    d = pl.asset_dir(ASSET)                                          # <work>/out/<ASSET>/ with textures/ inside
    texdir = os.path.join(d, "textures")
    mk.clear_scene()                                                 # always start from an empty Blender scene
    if TEX:
        build_textures(texdir)
    mb, colliders = build_mesh()
    # make_mat wires T_<prefix>_BC/_N/_ORM into a Principled BSDF when the files exist. The `color` given here
    # only shows in a NOTEX build made before any texture is on disk, where it keeps the parts tellable apart.
    materials = [
        mk.make_mat(f"M_{ASSET}_Mahogany", texdir, f"{ASSET}_Mahogany", roughness=0.3, color=(0.22, 0.08, 0.04, 1),
                    detail="T_Detail_WoodGrain_N|10|0.35"),
        mk.make_mat(f"M_{ASSET}_Brass", texdir, f"{ASSET}_Brass", roughness=0.38, metallic=1.0, color=(0.70, 0.52, 0.24, 1),
                    detail="T_Detail_Metal_N|8|0.25"),
        mk.make_mat(f"M_{ASSET}_Dial", texdir, f"{ASSET}_Dial", roughness=0.35, metallic=1.0, color=(0.80, 0.61, 0.27, 1)),
        mk.make_mat(f"M_{ASSET}_Leather", texdir, f"{ASSET}_Leather", roughness=0.5, color=(0.05, 0.15, 0.09, 1)),
        # Blued steel needs no texture: a constant near-black blue, fully metallic and fairly glossy.
        mk.make_mat(f"M_{ASSET}_BluedSteel", texdir, None, roughness=0.3, metallic=1.0, color=(0.03, 0.045, 0.10, 1)),
    ]
    pl.finish(ASSET, mb, materials, colliders,
              desc="Victorian Study bracket clock: mahogany case with a bell top, aged brass feet, finials and handle, "
                   "an engraved break-arch dial (silvered chapter ring, KEPT / SPENT selector, signed 'MADE UNDER THE "
                   "GREEN LAMP'), gilt-tooled green leather side panels, and a brass plate on the plinth reading "
                   "'NO HOUR IS LOST / THAT IS WRITTEN DOWN'. Maker's mark <+> at the foot of the dial and on the back plate.",
              lod_ratios=(0.5, 0.2),
              details=("T_Detail_WoodGrain_N", "T_Detail_Metal_N"))
    # Result:  <work>/out/<ASSET>/<ASSET>.blend + stats.json      (source + bounds / triangle counts)
    #          <work>/packs/<ASSET>/                              (Unity-ready folder: fbx, manifest, Textures/, README)
