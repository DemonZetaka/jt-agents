"""Ten small cryptid statues (stone / wood / metal).  usage: python statues.py 1 [2 ... 10]"""
import sys, os, math, random
import numpy as np
from PIL import Image
sys.path.insert(0, os.environ.get("RYDIA_KIT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # kit root (holds lib/)
from lib import meshkit as mk, texkit as tk, pipeline as pl
import tables_common as tc
import bpy, bmesh
from mathutils import Vector, Matrix

V = Vector
TEXRES = int(os.environ.get("TEXRES", "2048"))
INFO = {
    1: ("Mothman", "bronze", "Dark bronze with verdigris. Winged, neckless figure with great round eyes."),
    2: ("JerseyDevil", "iron", "Cast iron with rust in the hollows. Horse-headed, bat-winged, cloven-hooved."),
    3: ("Sasquatch", "walnut", "Carved walnut. A heavy ape-man caught mid-stride."),
    4: ("Chupacabra", "basalt", "Dark basalt. A crouching, spine-backed beast."),
    5: ("LochNessMonster", "soapstone", "Polished green soapstone. Neck and humps rising from carved water."),
    6: ("Wendigo", "limestone", "Weathered pale limestone. Gaunt, stag-skulled and antlered."),
    7: ("Jackalope", "boxwood", "Carved pale boxwood. A sitting hare with antlers."),
    8: ("Thunderbird", "brass", "Gilt brass, worn dark in the recesses. A great bird with wings spread on a crag."),
    9: ("Kraken", "obsidian", "Black volcanic glass. A bulbous head and eight curling arms."),
    10: ("FlatwoodsMonster", "pewter", "Tarnished pewter. A hooded figure in a pleated skirt with clawed hands."),
}


# ------------------------------------------------------------------ part helpers
def S(mb, c, r, sc=(1, 1, 1), rot=None):
    sub = mk.MB()
    mk.uvsphere(sub, r, (0, 0, 0), 0, segs=20, rings=14, scale=sc)
    M = Matrix.Translation(V(c))
    if rot is not None:
        M = M @ rot
    mb.merge(sub, M)


def C(mb, p0, p1, r0, r1=None):
    mk.capsule(mb, p0, p1, r0, r0 if r1 is None else r1, 0, segs=16, rings=6)


def T(mb, pts, r0, r1=None, n=18, bez=True):
    r1 = r0 if r1 is None else r1
    path = mk.bezier(*[V(p) for p in pts], n) if (bez and len(pts) == 4) else [V(p) for p in pts]
    k = r1 / r0
    mk.tube(mb, path, r0, 0, segs=12, caps=True, scale_fn=lambda t: (1 + (k - 1) * t, 1 + (k - 1) * t))
    S(mb, path[0], r0 * 0.98)
    S(mb, path[-1], r1 * 0.98)


def PL(mb, poly, thick, M):
    """Flat plate from a 2D polygon (local XY, CCW), centred on local z."""
    sub = mk.MB()
    area = sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1] for i in range(len(poly)))
    if area < 0:
        poly = poly[::-1]
    mk.extrude_poly(sub, poly, -thick / 2, thick / 2, 0)
    mb.merge(sub, M)


def limb(mb, pts, radii):
    for i in range(len(pts) - 1):
        C(mb, pts[i], pts[i + 1], radii[i], radii[i + 1])


def mirror(fn):
    for sx in (-1, 1):
        fn(sx)


def XZ(y=0.0, yaw=0.0, pitch=0.0):
    """Matrix placing a local-XY polygon into the world XZ plane (local z -> world -y), then yaw about Z."""
    M = Matrix(((1, 0, 0, 0), (0, 0, -1, y), (0, 1, 0, 0), (0, 0, 0, 1)))
    return mk.rotz(yaw) @ mk.rotx(pitch) @ M


def antler(mb, base, side, scale=1.0, tines=3, fwd=-0.02):
    b = V(base)
    tip = b + V((side * 0.09, fwd, 0.13)) * scale
    path = mk.bezier(b, b + V((side * 0.02, 0, 0.05)) * scale, b + V((side * 0.09, fwd * 0.5, 0.07)) * scale, tip, 14)
    mk.tube(mb, path, 0.0075 * scale, 0, segs=10, caps=True, scale_fn=lambda t: (1 - 0.6 * t, 1 - 0.6 * t))
    S(mb, path[0], 0.008 * scale)
    for k in range(tines):
        i = 4 + k * 3
        p = path[i]
        q = p + V((side * (0.01 - 0.012 * k), fwd * 0.8 - 0.012, 0.045 - 0.006 * k)) * scale
        mk.tube(mb, [p, (p + q) / 2 + V((0, -0.006, 0.004)) * scale, q], 0.0055 * scale, 0, segs=8, caps=True, scale_fn=lambda t: (1 - 0.65 * t, 1 - 0.65 * t))


def claws(mb, p, d, n=3, L=0.03, r=0.006, spread=0.9, drop=0.0):
    p = V(p); d = V(d).normalized()
    side = V((-d.y, d.x, 0))
    side = side.normalized() if side.length > 1e-6 else V((1, 0, 0))
    for k in range(n):
        a = (k - (n - 1) / 2) * spread / max(n - 1, 1)
        dd = d * math.cos(a) + side * math.sin(a)
        C(mb, p, p + dd * L + V((0, 0, -drop)), r, r * 0.25)


# ------------------------------------------------------------------ creatures (z=0 is the top of the plinth)
def mothman(mb):
    # digitigrade, clawed legs
    def leg(s):
        limb(mb, [(s * 0.028, 0.006, 0.15), (s * 0.04, -0.02, 0.088), (s * 0.036, 0.012, 0.03), (s * 0.036, 0.0, 0.012)], [0.028, 0.019, 0.011, 0.012])
        claws(mb, (s * 0.036, -0.002, 0.012), (s * 0.15, -1, 0), 3, 0.045, 0.0075, 1.0, 0.006)
        C(mb, (s * 0.036, 0.004, 0.012), (s * 0.036, 0.032, 0.006), 0.006, 0.002)
    mirror(leg)
    C(mb, (0, 0.008, 0.15), (0, -0.006, 0.235), 0.04, 0.056)
    S(mb, (0, -0.02, 0.225), 0.056, (1.0, 0.75, 0.95))               # deep furred chest
    mirror(lambda s: S(mb, (s * 0.05, 0.0, 0.252), 0.03, (1, 0.9, 0.9)))   # shoulders
    S(mb, (0, -0.016, 0.278), 0.042, (1.12, 0.95, 0.82))             # head sunk between the shoulders
    mirror(lambda s: S(mb, (s * 0.024, -0.05, 0.274), 0.02, (1, 0.8, 1)))  # great round eyes
    mirror(lambda s: S(mb, (s * 0.024, -0.064, 0.274), 0.009))
    S(mb, (0, -0.058, 0.252), 0.012, (1.2, 1, 0.7))                   # small proboscis-mouth
    def antenna(s):
        pts = [(s * 0.012, -0.012, 0.305), (s * 0.02, -0.03, 0.36), (s * 0.055, -0.045, 0.385), (s * 0.075, -0.03, 0.365)]
        T(mb, pts, 0.006, 0.003)
        path = mk.bezier(*[V(q) for q in pts], 10)
        for i in range(2, 10):
            for sgn in (-1, 1):
                C(mb, path[i], path[i] + V((0, sgn * 0.012, 0.004)), 0.003, 0.001)
    mirror(antenna)
    def arm(s):
        limb(mb, [(s * 0.06, -0.004, 0.25), (s * 0.072, -0.03, 0.185), (s * 0.05, -0.062, 0.15)], [0.017, 0.012, 0.01])
        claws(mb, (s * 0.05, -0.062, 0.15), (-s * 0.5, -0.6, -0.6), 3, 0.028, 0.005, 0.9)
    mirror(arm)
    def wing(s):
        M = XZ(y=0.04, yaw=-s * 24)
        poly = [(0.015, 0.25), (0.05, 0.345), (0.11, 0.42), (0.18, 0.44), (0.235, 0.4), (0.245, 0.33), (0.215, 0.265), (0.225, 0.2), (0.185, 0.215), (0.2, 0.135),
                (0.155, 0.155), (0.16, 0.07), (0.115, 0.1), (0.105, 0.025), (0.07, 0.07), (0.045, 0.012), (0.02, 0.09)]
        PL(mb, [(s * x, z) for x, z in poly], 0.011, M)
        for (x1, z1) in ((0.18, 0.435), (0.24, 0.335), (0.222, 0.205), (0.198, 0.14), (0.158, 0.075), (0.104, 0.03), (0.046, 0.018)):   # wing ribs
            T(mb, [M @ V((s * 0.03, 0.25, 0.005)), M @ V((s * (0.03 + x1) / 2 + s * 0.02, (0.25 + z1) / 2 + 0.02, 0.005)), M @ V((s * x1, z1, 0.005))], 0.0075, 0.003, bez=False)
        for (x, z, r) in ((0.165, 0.335, 0.026), (0.13, 0.15, 0.018)):   # eye-spots
            S(mb, M @ V((s * x, z, 0.004)), r, (1, 0.3, 1))
            S(mb, M @ V((s * x, z, 0.009)), r * 0.45, (1, 0.4, 1))
    mirror(wing)


def jersey_devil(mb):
    C(mb, (0, 0.025, 0.15), (0, -0.015, 0.235), 0.05, 0.046)
    T(mb, [(0, -0.02, 0.245), (0, -0.03, 0.29), (0, -0.07, 0.31), (0, -0.08, 0.33)], 0.03, 0.021)
    C(mb, (0, -0.075, 0.335), (0, -0.155, 0.3), 0.028, 0.017)          # long horse head
    S(mb, (0, -0.16, 0.298), 0.019, (1.1, 1, 0.9))
    mirror(lambda s: S(mb, (s * 0.02, -0.095, 0.343), 0.0085))
    mirror(lambda s: T(mb, [(s * 0.014, -0.065, 0.355), (s * 0.022, -0.06, 0.39), (s * 0.03, -0.04, 0.415), (s * 0.026, -0.02, 0.425)], 0.0085, 0.002))
    mirror(lambda s: S(mb, (s * 0.027, -0.06, 0.352), 0.011, (0.5, 0.9, 1.8), mk.roty(s * 25)))
    mirror(lambda s: limb(mb, [(s * 0.036, 0.02, 0.155), (s * 0.045, -0.035, 0.09), (s * 0.042, 0.02, 0.045), (s * 0.042, 0.0, 0.012)], [0.034, 0.02, 0.013, 0.015]))
    mirror(lambda s: S(mb, (s * 0.042, -0.006, 0.01), 0.017, (0.9, 1.2, 0.75)))
    mirror(lambda s: limb(mb, [(s * 0.05, -0.012, 0.225), (s * 0.068, -0.045, 0.18), (s * 0.055, -0.085, 0.165)], [0.016, 0.012, 0.01]))
    def wing(s):
        poly = [(0.02, 0.2), (0.07, 0.3), (0.14, 0.375), (0.24, 0.4), (0.26, 0.385), (0.235, 0.3), (0.2, 0.245), (0.215, 0.18), (0.16, 0.2), (0.15, 0.13), (0.1, 0.165), (0.07, 0.11), (0.02, 0.155)]
        PL(mb, [(s * x, z) for x, z in poly], 0.01, XZ(y=0.045, yaw=-s * 20))
        for (x1, z1) in ((0.25, 0.39), (0.21, 0.185), (0.15, 0.135), (0.07, 0.115)):   # finger bones
            M = XZ(y=0.045, yaw=-s * 20)
            T(mb, [M @ V((s * 0.03, 0.21, 0.006)), M @ V((s * x1, z1, 0.006))], 0.007, 0.0035, bez=False)
    mirror(wing)
    T(mb, [(0, 0.06, 0.15), (0.02, 0.14, 0.1), (0.12, 0.12, 0.03), (0.13, 0.03, 0.02)], 0.017, 0.006)
    S(mb, (0.13, 0.018, 0.02), 0.016, (1.1, 1.6, 0.5))


def sasquatch(mb):
    C(mb, (0, 0.01, 0.165), (0, -0.016, 0.262), 0.066, 0.076)
    S(mb, (0, 0.006, 0.15), 0.068, (1.05, 0.95, 0.8))
    mirror(lambda s: S(mb, (s * 0.034, -0.062, 0.25), 0.04, (1, 0.6, 0.8)))          # pectorals
    mirror(lambda s: S(mb, (s * 0.082, -0.006, 0.275), 0.042, (1, 0.95, 0.9)))        # shoulders
    S(mb, (0, 0.04, 0.27), 0.07, (1.2, 0.6, 0.9))                                    # trapezius / hump
    head = mk.MB()
    S(head, (0, -0.012, 0.0), 0.045, (0.95, 1.0, 1.08))
    S(head, (0, 0.0, 0.036), 0.032, (0.85, 0.95, 1.0))                                # sagittal crest
    S(head, (0, -0.046, 0.008), 0.03, (1.25, 0.5, 0.32))                              # brow ridge
    S(head, (0, -0.05, -0.02), 0.026, (1.0, 0.75, 0.8))                               # muzzle
    S(head, (0, -0.066, -0.012), 0.009, (1.3, 1, 0.8))                                # nose
    for sx in (-1, 1):
        S(head, (sx * 0.016, -0.054, 0.0), 0.006)
        S(head, (sx * 0.043, -0.008, -0.004), 0.011, (0.5, 1, 1.3))
    mb.merge(head, Matrix.Translation((0, -0.026, 0.322)) @ mk.rotz(38) @ mk.rotx(-6))   # looking back over the shoulder
    def arm(s, swing):
        el = V((s * 0.12, swing * 0.05, 0.18))
        ha = V((s * 0.108, swing * 0.105, 0.09))
        limb(mb, [(s * 0.088, -0.004, 0.272), el, ha], [0.036, 0.03, 0.026])
        S(mb, ha + V((0, swing * 0.006, -0.014)), 0.029, (0.75, 1.0, 1.15))
        claws(mb, ha + V((0, swing * 0.006, -0.03)), (0, swing * 0.3, -1), 4, 0.024, 0.0075, 0.9)
    arm(-1, 1); arm(1, -1)
    def leg(s, y_knee, y_foot, lift):
        limb(mb, [(s * 0.04, 0.004, 0.158), (s * 0.046, y_knee, 0.088), (s * 0.046, y_foot + 0.02, 0.024 + lift)], [0.048, 0.035, 0.026])
        S(mb, (s * 0.046, y_knee * 0.5 + 0.012, 0.12), 0.04, (0.9, 1.1, 1.3))          # thigh mass
        S(mb, (s * 0.046, y_foot - 0.012, 0.014 + lift * 0.5), 0.027, (1.0, 2.2, 0.55), mk.rotx(-lift * 400))
        claws(mb, (s * 0.046, y_foot - 0.055, 0.012 + lift * 0.2), (0, -1, 0), 4, 0.016, 0.008, 1.0)
    leg(-1, -0.062, -0.058, 0.0)
    leg(1, 0.03, 0.09, 0.02)


def chupacabra(mb):
    C(mb, (0, 0.085, 0.085), (0, -0.05, 0.125), 0.05, 0.056)
    S(mb, (0, -0.07, 0.145), 0.045, (1, 1.1, 1))
    T(mb, [(0, -0.08, 0.15), (0, -0.11, 0.17), (0, -0.13, 0.165), (0, -0.14, 0.155)], 0.03, 0.028)
    S(mb, (0, -0.15, 0.158), 0.038, (0.95, 1.15, 0.92))
    C(mb, (0, -0.17, 0.148), (0, -0.21, 0.138), 0.024, 0.016)          # snout
    mirror(lambda s: S(mb, (s * 0.024, -0.168, 0.172), 0.014))           # big eyes
    mirror(lambda s: C(mb, (s * 0.026, -0.135, 0.185), (s * 0.05, -0.115, 0.24), 0.012, 0.003))   # ears
    mirror(lambda s: C(mb, (s * 0.01, -0.205, 0.132), (s * 0.011, -0.207, 0.108), 0.005, 0.0015))  # fangs
    for i in range(9):                                                   # dorsal spines
        t = i / 8
        p = V((0, -0.12 + 0.24 * t, 0.2 - 0.07 * t - 0.03 * math.sin(t * math.pi)))
        if t < 0.25:
            p = V((0, -0.14 + 0.2 * t, 0.2 - 0.05 * t))
        L = 0.05 * math.sin(math.pi * (0.15 + 0.8 * t)) + 0.012
        C(mb, p - V((0, 0, 0.02)), p + V((0, 0.012, L)), 0.011, 0.002)
    def hind(s):
        S(mb, (s * 0.055, 0.07, 0.085), 0.05, (0.75, 1.15, 1.2))
        limb(mb, [(s * 0.065, 0.045, 0.1), (s * 0.07, 0.11, 0.05), (s * 0.07, 0.05, 0.016)], [0.03, 0.02, 0.014])
        S(mb, (s * 0.07, 0.03, 0.012), 0.016, (0.9, 2.0, 0.7))
    mirror(hind)
    def fore(s):
        limb(mb, [(s * 0.045, -0.06, 0.12), (s * 0.052, -0.075, 0.06), (s * 0.05, -0.095, 0.014)], [0.024, 0.016, 0.013])
        for k in (-1, 0, 1):
            C(mb, (s * 0.05 + k * 0.01, -0.1, 0.012), (s * 0.05 + k * 0.014, -0.13, 0.006), 0.006, 0.002)
    mirror(fore)
    T(mb, [(0, 0.12, 0.07), (0, 0.19, 0.06), (0.06, 0.2, 0.02), (0.1, 0.15, 0.012)], 0.016, 0.004)


def nessie(mb):
    # carved water
    sub = mk.MB()
    mk.lathe(sub, [(0.0, -0.01), (0.2, -0.01), (0.205, 0.0), (0.19, 0.012), (0.1, 0.016), (0.0, 0.014)], 0, segments=40, cap=False,
             rmod=lambda a, j, r: r * (1 + 0.03 * math.sin(a * 5) + 0.02 * math.sin(a * 9 + 1)))
    mb.merge(sub, Matrix.Diagonal(V((0.75, 1.15, 1, 1))))
    for (x, y, r) in ((0, -0.085, 0.07), (0, 0.035, 0.085), (0, 0.13, 0.07), (0.01, 0.2, 0.045)):
        mk.torus(mb, r, 0.006, (x, y, 0.014), 0, segs=28, rsegs=8)
    T(mb, [(0, -0.07, -0.02), (0, -0.06, 0.16), (0, -0.2, 0.2), (0, -0.165, 0.275)], 0.046, 0.024, n=24)
    S(mb, (0, -0.172, 0.285), 0.028, (0.9, 1.5, 0.85), mk.rotx(-20))
    C(mb, (0, -0.19, 0.28), (0, -0.225, 0.268), 0.019, 0.014)
    mirror(lambda s: S(mb, (s * 0.02, -0.185, 0.297), 0.0075))
    for i in range(7):   # neck ridge
        t = i / 6
        p = mk.bezier(V((0, -0.07, -0.02)), V((0, -0.06, 0.16)), V((0, -0.2, 0.2)), V((0, -0.165, 0.275)), 10)[2 + i]
        S(mb, p + V((0, 0.03 * (1 - 0.4 * t), 0.012)), 0.011 * (1 - 0.3 * t), (0.5, 1, 1))
    S(mb, (0, 0.04, 0.0), 0.075, (0.95, 1.35, 0.85))
    S(mb, (0, 0.135, 0.0), 0.058, (0.95, 1.3, 0.8))
    T(mb, [(0.005, 0.19, -0.01), (0.015, 0.215, 0.05), (0.03, 0.25, 0.07), (0.04, 0.265, 0.045)], 0.022, 0.006)
    mirror(lambda s: S(mb, (s * 0.085, 0.02, 0.008), 0.04, (1.3, 0.8, 0.22), mk.rotz(s * 30)))


def wendigo(mb):
    S(mb, (0, 0.005, 0.2), 0.04, (1.1, 0.8, 0.8))                       # pelvis
    C(mb, (0, 0.005, 0.21), (0, -0.01, 0.28), 0.022, 0.03)             # wasted waist
    S(mb, (0, -0.012, 0.315), 0.052, (1.0, 0.8, 1.05))                  # ribcage
    for i in range(4):
        mk.torus(mb, 0.044 - i * 0.003, 0.006, (0, -0.014, 0.335 - i * 0.02), 0, segs=20, rsegs=6, rot=mk.rotx(12))
    C(mb, (0, -0.012, 0.355), (0, -0.03, 0.39), 0.016, 0.013)          # neck
    C(mb, (0, -0.03, 0.4), (0, -0.105, 0.37), 0.027, 0.013)            # deer skull
    S(mb, (0, -0.03, 0.405), 0.03, (1, 1.05, 0.95))
    mirror(lambda s: S(mb, (s * 0.019, -0.058, 0.404), 0.011, (0.7, 1.2, 1)))
    mirror(lambda s: antler(mb, (s * 0.016, -0.02, 0.425), s, 1.15, 3))
    def arm(s):
        limb(mb, [(s * 0.055, -0.01, 0.345), (s * 0.085, 0.0, 0.25), (s * 0.075, -0.045, 0.16)], [0.016, 0.011, 0.009])
        S(mb, (s * 0.074, -0.05, 0.15), 0.014, (1, 1, 1.2))
        for k in range(4):
            C(mb, (s * 0.074 + (k - 1.5) * 0.007, -0.052, 0.142), (s * 0.074 + (k - 1.5) * 0.012, -0.07, 0.085), 0.0045, 0.0012)
    mirror(arm)
    def leg(s):
        limb(mb, [(s * 0.028, 0.005, 0.195), (s * 0.04, -0.045, 0.12), (s * 0.038, 0.02, 0.055), (s * 0.038, -0.01, 0.012)], [0.022, 0.014, 0.01, 0.011])
        S(mb, (s * 0.038, -0.022, 0.009), 0.012, (1, 2.0, 0.7))
    mirror(leg)


def jackalope(mb):
    S(mb, (0, 0.03, 0.075), 0.075, (0.9, 1.15, 1.0))
    S(mb, (0, -0.02, 0.115), 0.055, (0.9, 1.0, 1.1))                    # chest
    S(mb, (0, -0.05, 0.19), 0.044, (0.92, 1.15, 0.98))                  # head
    S(mb, (0, -0.092, 0.18), 0.022, (1.1, 1, 0.85))                     # muzzle
    mirror(lambda s: S(mb, (s * 0.022, -0.075, 0.176), 0.018, (1, 1, 0.9)))    # cheeks
    mirror(lambda s: S(mb, (s * 0.03, -0.06, 0.204), 0.0085))
    mirror(lambda s: S(mb, (s * 0.022, -0.02, 0.275), 0.02, (0.55, 0.3, 3.2), mk.euler(-12, s * 12, 0)))   # long ears
    mirror(lambda s: antler(mb, (s * 0.012, -0.045, 0.228), s, 0.62, 2, fwd=-0.01))
    mirror(lambda s: S(mb, (s * 0.058, 0.05, 0.06), 0.052, (0.7, 1.15, 1.1)))  # haunches
    mirror(lambda s: S(mb, (s * 0.062, -0.01, 0.014), 0.018, (0.9, 3.0, 0.7)))  # long hind feet
    mirror(lambda s: limb(mb, [(s * 0.028, -0.045, 0.1), (s * 0.03, -0.06, 0.02)], [0.02, 0.014]))
    mirror(lambda s: S(mb, (s * 0.03, -0.07, 0.012), 0.014, (0.9, 1.5, 0.7)))
    S(mb, (0, 0.115, 0.07), 0.026)


def thunderbird(mb):
    for (c, r, sc) in (((0, 0.01, 0.03), 0.085, (1.2, 1.0, 0.6)), ((0.05, 0.03, 0.05), 0.05, (1, 1, 0.9)), ((-0.05, -0.01, 0.045), 0.055, (1, 1.1, 0.8)), ((0, 0.0, 0.075), 0.05, (1, 1, 0.8))):
        S(mb, c, r, sc)
    C(mb, (0, 0.02, 0.15), (0, -0.02, 0.24), 0.052, 0.046)
    S(mb, (0, -0.03, 0.22), 0.05, (1.05, 0.9, 1.0))
    T(mb, [(0, -0.025, 0.25), (0, -0.03, 0.28), (0, -0.04, 0.29), (0, -0.045, 0.3)], 0.028, 0.024)
    S(mb, (0, -0.05, 0.31), 0.03, (0.95, 1.1, 1))
    T(mb, [(0, -0.07, 0.315), (0, -0.1, 0.315), (0, -0.115, 0.3), (0, -0.112, 0.28)], 0.014, 0.003)     # hooked beak
    mirror(lambda s: S(mb, (s * 0.022, -0.068, 0.32), 0.0075))
    for k in range(3):
        PL(mb, [(-0.012, 0), (0.012, 0), (0.004, 0.06 - k * 0.008), (-0.004, 0.06 - k * 0.008)], 0.008, Matrix.Translation((0, -0.03 + k * 0.014, 0.33)) @ mk.rotx(40 + k * 22) @ XZ())
    def wing(s):
        lead = [(0.03, 0.21), (0.1, 0.3), (0.19, 0.37), (0.29, 0.4)]
        trail = [(0.31, 0.375), (0.28, 0.33), (0.3, 0.3), (0.255, 0.28), (0.27, 0.245), (0.22, 0.235), (0.235, 0.2), (0.185, 0.195), (0.195, 0.16), (0.14, 0.165), (0.145, 0.125), (0.09, 0.14), (0.085, 0.1), (0.03, 0.13)]
        PL(mb, [(s * x, z) for x, z in lead + trail], 0.012, XZ(y=0.03, yaw=-s * 10))
        M = XZ(y=0.03, yaw=-s * 10)
        T(mb, [M @ V((s * 0.03, 0.2, 0.004)), M @ V((s * 0.1, 0.3, 0.004)), M @ V((s * 0.19, 0.365, 0.004)), M @ V((s * 0.285, 0.395, 0.004))], 0.014, 0.007)
    mirror(wing)
    PL(mb, [(-0.02, 0.0), (0.02, 0.0), (0.06, -0.12), (0.03, -0.11), (0.02, -0.135), (0, -0.115), (-0.02, -0.135), (-0.03, -0.11), (-0.06, -0.12)], 0.012,
       Matrix.Translation((0, 0.05, 0.16)) @ mk.rotx(-55) @ XZ())
    def leg(s):
        limb(mb, [(s * 0.03, 0.0, 0.155), (s * 0.035, -0.02, 0.105)], [0.022, 0.012])
        for k in (-1, 0, 1):
            C(mb, (s * 0.035, -0.022, 0.1), (s * 0.035 + k * 0.016, -0.05, 0.082), 0.007, 0.003)
    mirror(leg)


def kraken(mb):
    sub = mk.MB()
    mk.lathe(sub, [(0.0, -0.01), (0.17, -0.01), (0.175, 0.0), (0.16, 0.012), (0.08, 0.02), (0.0, 0.02)], 0, segments=40, cap=False,
             rmod=lambda a, j, r: r * (1 + 0.05 * math.sin(a * 4) + 0.03 * math.sin(a * 7 + 2)))
    mb.merge(sub)
    S(mb, (0, 0.03, 0.2), 0.072, (0.85, 0.95, 1.55), mk.rotx(-18))      # mantle
    S(mb, (0, 0.0, 0.11), 0.062, (1.0, 1.0, 0.9))
    mirror(lambda s: S(mb, (s * 0.05, -0.03, 0.125), 0.02, (0.6, 1, 1)))
    def fin(s):
        poly = [(0.0, 0.0), (0.075, 0.035), (0.03, 0.075), (0.0, 0.13)]
        PL(mb, [(s * x, z) for x, z in poly], 0.012, Matrix.Translation((s * 0.04, 0.075, 0.205)) @ mk.rotx(-18) @ XZ())
    mirror(fin)                                                         # pointed squid fins swept back along the mantle
    rng = random.Random(9)
    for k in range(8):
        a = math.tau * (k + 0.5) / 8
        dx, dy = math.cos(a), math.sin(a)
        reach = 0.12 + 0.03 * rng.random()
        hgt = (0.2 + 0.12 * rng.random()) if k % 2 == 0 else (0.06 + 0.05 * rng.random())
        p0 = V((dx * 0.04, dy * 0.04, 0.07))
        p1 = V((dx * reach, dy * reach, 0.0))
        p2 = V((dx * (reach + 0.05), dy * (reach + 0.05), hgt))
        curl = V((-dy, dx, 0)) * (0.06 if k % 2 == 0 else 0.04) * rng.choice([-1, 1])
        p3 = V((dx * (reach - 0.02), dy * (reach - 0.02), hgt * 0.8)) + curl
        path = mk.bezier(p0, p1, p2, p3, 22)
        mk.tube(mb, path, 0.026, 0, segs=12, caps=True, scale_fn=lambda t: (1 - 0.82 * t, 1 - 0.82 * t))
        S(mb, path[-1], 0.006)
        for i in range(3, 20, 2):   # suckers on the inner side
            tt = i / 22
            p = path[i]
            S(mb, p - V((dx, dy, 0)) * 0.02 * (1 - 0.8 * tt) + V((0, 0, -0.004)), 0.007 * (1 - 0.7 * tt) + 0.002)


def flatwoods(mb):
    sub = mk.MB()
    prof = [(0.0, 0.0), (0.105, 0.0), (0.112, 0.01), (0.1, 0.06), (0.078, 0.15), (0.058, 0.215), (0.05, 0.24), (0.0, 0.245)]
    mk.lathe(sub, prof, 0, segments=72, cap=False, rmod=lambda a, j, r: r * (1 + (0.07 * math.cos(a * 12) if 0 < j < 6 else 0.0) * (1 - j / 7)))
    mb.merge(sub)
    S(mb, (0, 0, 0.245), 0.06, (1.05, 0.9, 0.75))                       # shoulders
    mk.torus(mb, 0.052, 0.01, (0, 0, 0.222), 0, segs=28, rsegs=8)       # belt
    S(mb, (0, -0.01, 0.31), 0.042)                                       # round head
    mirror(lambda s: S(mb, (s * 0.018, -0.045, 0.315), 0.013))
    spade = [(0.0, 0.0), (0.035, 0.005), (0.085, 0.06), (0.09, 0.11), (0.06, 0.16), (0.0, 0.225), (-0.06, 0.16), (-0.09, 0.11), (-0.085, 0.06), (-0.035, 0.005)]
    PL(mb, spade, 0.016, Matrix.Translation((0, 0.022, 0.225)) @ XZ())
    def arm(s):
        limb(mb, [(s * 0.055, -0.005, 0.25), (s * 0.075, -0.05, 0.22), (s * 0.055, -0.1, 0.235)], [0.014, 0.01, 0.009])
        for k in (-1, 0, 1):
            C(mb, (s * 0.055, -0.1, 0.235), (s * 0.055 + k * 0.014, -0.135, 0.245 + abs(k) * -0.006), 0.005, 0.0015)
    mirror(arm)


CREATURES = {1: mothman, 2: jersey_devil, 3: sasquatch, 4: chupacabra, 5: nessie, 6: wendigo, 7: jackalope, 8: thunderbird, 9: kraken, 10: flatwoods}
PLINTH = {1: ("oct", 0.105, 0.05), 2: ("round", 0.12, 0.045), 3: ("rect", (0.2, 0.26), 0.04), 4: ("rect", (0.22, 0.42), 0.035), 5: ("rect", (0.34, 0.5), 0.035),
          6: ("oct", 0.1, 0.06), 7: ("round", 0.115, 0.04), 8: ("oct", 0.13, 0.05), 9: ("round", 0.2, 0.04), 10: ("round", 0.13, 0.05)}


def plinth(kind, size, h):
    mb = mk.MB()
    prof = [(0.008, 0.0), (0.0, 0.004), (0.0, h * 0.3), (0.006, h * 0.36), (0.012, h * 0.42), (0.012, h * 0.82), (0.008, h * 0.9), (0.016, h)]
    if kind == "oct":
        loop = tc.loop_ngon(size / math.cos(math.pi / 8), 8, phase=math.pi / 8)
    elif kind == "round":
        loop = tc.loop_circle(size, 48)
    else:
        loop = tc.loop_rect(size[0], size[1], 0.012, 3)
    tc.profile_solid(mb, loop, prof, 0, 1.0)
    return mb


# ------------------------------------------------------------------ materials (procedural, baked)
def node_material(kind, seed):
    m = bpy.data.materials.new("bake_" + kind)
    m.use_nodes = True
    nt = m.node_tree
    N = nt.nodes
    L = nt.links
    bsdf = N["Principled BSDF"]
    out = N["Material Output"]
    tc_ = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Location"].default_value = (seed * 0.37, seed * 0.11, seed * 0.23)
    L.new(tc_.outputs["Object"], mp.inputs["Vector"])

    def noise(scale, detail=6, rough=0.55, stretch=None):
        n = N.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = detail
        n.inputs["Roughness"].default_value = rough
        if stretch:
            mp2 = N.new("ShaderNodeMapping")
            mp2.inputs["Scale"].default_value = stretch
            L.new(mp.outputs["Vector"], mp2.inputs["Vector"])
            L.new(mp2.outputs["Vector"], n.inputs["Vector"])
        else:
            L.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n.outputs["Fac"]

    def ramp(sock, a, b, c0=(0, 0, 0, 1), c1=(1, 1, 1, 1)):
        r = N.new("ShaderNodeValToRGB")
        r.color_ramp.elements[0].position = a
        r.color_ramp.elements[1].position = b
        r.color_ramp.elements[0].color = c0
        r.color_ramp.elements[1].color = c1
        L.new(sock, r.inputs["Fac"])
        return r.outputs["Color"]

    def mix(fac, a, b):
        x = N.new("ShaderNodeMix")
        x.data_type = "RGBA"
        if isinstance(fac, (int, float)):
            x.inputs[0].default_value = fac
        else:
            L.new(fac, x.inputs[0])
        for sock, v in ((x.inputs[6], a), (x.inputs[7], b)):
            if isinstance(v, (int, float)):
                sock.default_value = (v, v, v, 1)
            elif isinstance(v, tuple):
                sock.default_value = v if len(v) == 4 else (*v, 1)
            else:
                L.new(v, sock)
        return x.outputs[2]

    def math_(op, a, b=None, clamp=True):
        x = N.new("ShaderNodeMath")
        x.operation = op
        x.use_clamp = clamp
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                x.inputs[i].default_value = v
            else:
                L.new(v, x.inputs[i])
        return x.outputs["Value"]
    ao = N.new("ShaderNodeAmbientOcclusion")
    ao.samples = 3
    ao.inputs["Distance"].default_value = 0.035
    cav = math_("SUBTRACT", 1.0, ao.outputs["AO"])           # 0 open .. 1 deep
    geo = N.new("ShaderNodeNewGeometry")
    edge = ramp(geo.outputs["Pointiness"], 0.52, 0.62)
    n_big = noise(9, 5)
    n_mid = noise(40, 6)
    n_fine = noise(260, 4, 0.7)

    def rgb(c):
        return (*c, 1)
    if kind in ("basalt", "limestone", "soapstone", "obsidian"):
        P = {"basalt": ((0.045, 0.045, 0.05), (0.11, 0.105, 0.10), 0.72, 0.9, (0.012, 0.012, 0.012)),
             "limestone": ((0.40, 0.37, 0.31), (0.62, 0.60, 0.52), 0.8, 0.92, (0.09, 0.09, 0.06)),
             "soapstone": ((0.07, 0.22, 0.16), (0.22, 0.42, 0.30), 0.16, 0.3, (0.02, 0.06, 0.04)),
             "obsidian": ((0.012, 0.012, 0.016), (0.05, 0.05, 0.06), 0.05, 0.12, (0.0, 0.0, 0.0))}[kind]
        colr = mix(ramp(n_big, 0.3, 0.72), rgb(P[0]), rgb(P[1]))
        colr = mix(math_("MULTIPLY", ramp(n_fine, 0.55, 0.75), 0.5), colr, rgb(tuple(min(1, c * 2.2 + 0.03) for c in P[1])))   # speckle
        if kind in ("soapstone", "obsidian"):
            v = noise(14, 8, 0.6, stretch=(1.0, 1.0, 3.0))
            vein = ramp(math_("ABSOLUTE", math_("SUBTRACT", v, 0.5, clamp=False), clamp=False), 0.0, 0.013, (1, 1, 1, 1), (0, 0, 0, 1))
            colr = mix(math_("MULTIPLY", vein, 0.42 if kind == "soapstone" else 0.08), colr, (0.55, 0.72, 0.62, 1) if kind == "soapstone" else (0.45, 0.45, 0.5, 1))
        dirt = math_("MULTIPLY", cav, {"obsidian": 0.5, "limestone": 2.4}.get(kind, 1.6))
        colr = mix(dirt, colr, rgb(P[4]))
        if kind in ("limestone", "basalt"):   # general grime
            colr = mix(math_("MULTIPLY", ramp(noise(5, 4), 0.45, 0.8), 0.4), colr, rgb(P[4]))
        if kind == "limestone":   # lichen / moss in sheltered places
            lich = math_("MULTIPLY", ramp(noise(22, 6), 0.55, 0.7), math_("ADD", math_("MULTIPLY", cav, 2.0), 0.15))
            colr = mix(lich, colr, (0.30, 0.34, 0.14, 1))
        rough = math_("ADD", math_("MULTIPLY", n_mid, P[3] - P[2]), P[2])
        rough = math_("ADD", rough, math_("MULTIPLY", cav, 0.4))
        metal = None
        hmix = math_("ADD", math_("MULTIPLY", n_mid, 0.5 if kind in ("basalt", "limestone") else 0.08), math_("MULTIPLY", n_fine, 0.5 if kind in ("basalt", "limestone") else 0.05))
        bump_strength = 0.35 if kind in ("basalt", "limestone") else 0.08
    elif kind in ("walnut", "boxwood"):
        P = {"walnut": ((0.045, 0.02, 0.011), (0.19, 0.095, 0.042)), "boxwood": ((0.42, 0.27, 0.11), (0.72, 0.55, 0.30))}[kind]
        w = N.new("ShaderNodeTexWave")
        w.wave_type = "RINGS"
        w.rings_direction = "X"
        w.inputs["Scale"].default_value = 26
        w.inputs["Distortion"].default_value = 6.0
        w.inputs["Detail Scale"].default_value = 1.6
        w.inputs["Detail"].default_value = 3
        mp2 = N.new("ShaderNodeMapping")
        mp2.inputs["Scale"].default_value = (1.0, 1.0, 0.12)
        mp2.inputs["Rotation"].default_value = (0.2, 0.1, 0)
        L.new(mp.outputs["Vector"], mp2.inputs["Vector"])
        L.new(mp2.outputs["Vector"], w.inputs["Vector"])
        grain = noise(300, 3, 0.6, stretch=(1.0, 1.0, 0.06))
        mid_ = tuple((a_ + b_) / 2 for a_, b_ in zip(P[0], P[1]))
        colr = mix(w.outputs["Fac"], rgb(tuple((a_ + m_) / 2 for a_, m_ in zip(P[0], mid_))), rgb(tuple((b_ + m_) / 2 for b_, m_ in zip(P[1], mid_))))
        colr = mix(math_("MULTIPLY", ramp(grain, 0.5, 0.75), 0.45), colr, rgb(tuple(c * 0.5 for c in P[0])))
        colr = mix(math_("MULTIPLY", cav, 1.5), colr, rgb(tuple(c * 0.3 for c in P[0])))
        colr = mix(math_("MULTIPLY", edge, 0.35), colr, rgb(tuple(min(1, c * 1.25) for c in P[1])))
        # tool facets
        vor = N.new("ShaderNodeTexVoronoi")
        vor.inputs["Scale"].default_value = 85
        L.new(mp.outputs["Vector"], vor.inputs["Vector"])
        rough = math_("ADD", math_("MULTIPLY", grain, 0.25), 0.36)
        rough = math_("ADD", rough, math_("MULTIPLY", cav, 0.3))
        metal = None
        hmix = math_("ADD", math_("MULTIPLY", vor.outputs["Distance"], 0.9), math_("MULTIPLY", grain, 0.35))
        bump_strength = 0.3
    else:
        P = {"bronze": ((0.22, 0.125, 0.05), (0.15, 0.42, 0.36), 0.34, 1.9, 0.0), "iron": ((0.11, 0.105, 0.10), (0.33, 0.13, 0.05), 0.5, 1.6, 0.0),
             "brass": ((0.86, 0.62, 0.22), (0.10, 0.07, 0.035), 0.2, 1.7, 0.7), "pewter": ((0.52, 0.53, 0.55), (0.05, 0.05, 0.055), 0.34, 1.6, 0.8)}[kind]
        f = math_("ADD", math_("MULTIPLY", cav, P[3]), math_("MULTIPLY", math_("SUBTRACT", n_big, 0.45), 1.2 if kind in ("bronze", "iron") else 0.5))
        f = math_("SUBTRACT", f, math_("MULTIPLY", edge, 0.8))
        f = ramp(f, 0.25, 0.6)
        base = mix(math_("MULTIPLY", n_mid, 0.4), rgb(P[0]), rgb(tuple(c * 0.65 for c in P[0])))
        base = mix(math_("MULTIPLY", edge, 0.5), base, rgb(tuple(min(1, c * 1.5 + 0.05) for c in P[0])))
        pat = mix(n_mid, rgb(P[1]), rgb(tuple(c * 0.6 for c in P[1])))
        colr = mix(f, base, pat)
        rough = mix(f, math_("ADD", math_("MULTIPLY", n_mid, 0.15), P[2]), 0.85)
        metal = mix(f, 1.0, P[4])
        hmix = math_("ADD", math_("MULTIPLY", n_fine, 0.3), math_("MULTIPLY", f, 0.6))
        bump_strength = 0.15
    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.002
    L.new(hmix, bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    L.new(colr, bsdf.inputs["Base Color"])
    L.new(rough, bsdf.inputs["Roughness"])
    if metal is not None:
        L.new(metal, bsdf.inputs["Metallic"])
    return m, {"color": colr, "rough": rough, "metal": metal, "bsdf": bsdf, "out": out}


DISPLACE = {"bronze": ("fur", 0.0016), "iron": ("cast", 0.0010), "walnut": ("chisel", 0.0016), "basalt": ("rock", 0.0016), "soapstone": ("cast", 0.0004),
            "limestone": ("rock", 0.0020), "boxwood": ("chisel", 0.0013), "brass": ("feather", 0.0014), "obsidian": ("cast", 0.0005), "pewter": ("cast", 0.0009)}


def add_displace(ob, kind):
    style, strength = DISPLACE[kind]
    emp = bpy.data.objects.new("dcoord", None)
    bpy.context.scene.collection.objects.link(emp)
    if style == "chisel":
        tex = bpy.data.textures.new("d", "VORONOI")
        tex.noise_scale = 0.012
        tex.distance_metric = "DISTANCE"
        emp.scale = (1, 1, 1)
    elif style in ("fur", "feather"):
        tex = bpy.data.textures.new("d", "CLOUDS")
        tex.noise_scale = 0.0045 if style == "fur" else 0.007
        tex.noise_depth = 2
        emp.scale = (1, 1, 5.5) if style == "fur" else (2.5, 1, 6.0)     # stretch features along Z (strokes run downward)
    elif style == "rock":
        tex = bpy.data.textures.new("d", "CLOUDS")
        tex.noise_scale = 0.01
        tex.noise_depth = 4
    else:
        tex = bpy.data.textures.new("d", "CLOUDS")
        tex.noise_scale = 0.006
        tex.noise_depth = 3
    m = ob.modifiers.new("Disp", "DISPLACE")
    m.texture = tex
    m.texture_coords = "OBJECT"
    m.texture_coords_object = emp
    m.strength = strength
    m.mid_level = 0.5
    return emp


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    ob.modifiers.clear()
    ob.data = me
    for p in ob.data.polygons:
        p.use_smooth = True


def join(a, b):
    bpy.ops.object.select_all(action="DESELECT")
    a.select_set(True)
    b.select_set(True)
    bpy.context.view_layer.objects.active = a
    bpy.ops.object.join()
    return a


def bake_all(hi, lo, kind, seed, texdir, prefix):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.render.bake.margin = 12
    sc.render.bake.use_clear = True
    m, S_ = node_material(kind, seed)
    hi.data.materials.clear()
    hi.data.materials.append(m)
    nt = m.node_tree
    emit = nt.nodes.new("ShaderNodeEmission")
    lm = bpy.data.materials.new("bake_target")
    lm.use_nodes = True
    imgnode = lm.node_tree.nodes.new("ShaderNodeTexImage")
    lm.node_tree.nodes.active = imgnode
    lo.data.materials.clear()
    lo.data.materials.append(lm)
    bpy.ops.object.select_all(action="DESELECT")
    hi.select_set(True)
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    res = {}

    def bake(name, btype, sock=None, samples=16, noncolor=True):
        img = bpy.data.images.new("bk_" + name, TEXRES, TEXRES, alpha=False, float_buffer=False)
        img.colorspace_settings.name = "Non-Color" if noncolor else "sRGB"
        imgnode.image = img
        for l in list(S_["out"].inputs["Surface"].links):
            nt.links.remove(l)
        if btype == "EMIT":
            for l in list(emit.inputs["Color"].links):
                nt.links.remove(l)
            nt.links.new(sock, emit.inputs["Color"])
            nt.links.new(emit.outputs["Emission"], S_["out"].inputs["Surface"])
        else:
            nt.links.new(S_["bsdf"].outputs["BSDF"], S_["out"].inputs["Surface"])
        sc.cycles.samples = samples
        bpy.ops.object.bake(type=btype, use_selected_to_active=True, cage_extrusion=0.004, max_ray_distance=0.012)
        buf = np.empty(TEXRES * TEXRES * 4, np.float32)
        img.pixels.foreach_get(buf)
        res[name] = buf.reshape(TEXRES, TEXRES, 4)[::-1, :, :3].copy()
        bpy.data.images.remove(img)
    import time
    t0 = time.time()
    bake("color", "EMIT", S_["color"], 16, noncolor=False)
    print("BAKE color", round(time.time() - t0)); t0 = time.time()
    bake("rough", "EMIT", S_["rough"], 8)
    if S_["metal"] is not None:
        bake("metal", "EMIT", S_["metal"], 8)
    print("BAKE rough/metal", round(time.time() - t0)); t0 = time.time()
    bake("normal", "NORMAL", None, 2)
    print("BAKE normal", round(time.time() - t0)); t0 = time.time()
    bake("ao", "AO", None, 24)
    print("BAKE ao", round(time.time() - t0))
    os.makedirs(texdir, exist_ok=True)

    def save(arr, tag):
        Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(texdir, f"T_{prefix}_{tag}.png"))
    save(res["color"], "BC")
    save(res["normal"], "N")
    metal = res["metal"][..., 0] if "metal" in res else np.zeros((TEXRES, TEXRES), np.float32)
    ao = np.clip(res["ao"][..., 0] * 1.15, 0, 1)
    save(np.dstack([ao, res["rough"][..., 0], metal]), "ORM")
    bpy.data.materials.remove(m)
    bpy.data.materials.remove(lm)


def build(n):
    name, kind, desc = INFO[n]
    asset = f"SM_Cryptid_{n:02d}_{name}"
    d = pl.asset_dir(asset)
    texdir = os.path.join(d, "textures")
    mk.clear_scene()
    notex = os.environ.get("NOTEX") == "1"
    pk_, psize, ph = PLINTH[n]
    body = mk.MB()
    CREATURES[n](body)
    body.transform(Matrix.Translation((0, 0, ph - 0.004)))
    base = body.to_object("base", sharp_deg=180, weld=0)
    rm = base.modifiers.new("Remesh", "REMESH")
    rm.mode = "VOXEL"
    rm.voxel_size = float(os.environ.get("VOXEL", "0.003" if notex else "0.0017"))
    rm.adaptivity = 0.0
    sm = base.modifiers.new("Smooth", "SMOOTH")
    sm.factor = 0.8
    sm.iterations = 6 if not notex else 3
    apply_mods(base)
    # low: decimated copy of the smooth base
    lo = base.copy()
    lo.data = base.data.copy()
    bpy.context.scene.collection.objects.link(lo)
    nt_ = sum(len(p.vertices) - 2 for p in lo.data.polygons)
    dec = lo.modifiers.new("Dec", "DECIMATE")
    dec.ratio = min(1.0, 17000 / max(nt_, 1))
    apply_mods(lo)
    # high: displaced sculpt detail
    hi = base
    emp = add_displace(hi, kind)
    apply_mods(hi)
    lo = join(lo, plinth(pk_, psize, ph).to_object("plinth_lo", sharp_deg=30))
    hi = join(hi, plinth(pk_, psize, ph).to_object("plinth_hi", sharp_deg=30))
    bm = bmesh.new()
    bm.from_mesh(lo.data)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = e.calc_face_angle(0) < math.radians(50)
    bm.to_mesh(lo.data)
    bm.free()
    if not lo.data.uv_layers:
        lo.data.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action="DESELECT")
    lo.select_set(True)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004, area_weight=0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    if not notex:
        bake_all(hi, lo, kind, n, texdir, asset)
        bpy.data.objects.remove(hi)
    else:
        bpy.data.objects.remove(lo)
        lo = hi     # preview the sculpt itself
    bpy.data.objects.remove(emp)
    lo.data.materials.clear()
    det = {"walnut": "T_Detail_WoodGrain_N|10|0.3", "boxwood": "T_Detail_WoodGrain_N|10|0.3", "basalt": "T_Detail_Stone_N|8|0.5", "limestone": "T_Detail_Stone_N|8|0.5",
           "soapstone": "", "obsidian": "", "bronze": "T_Detail_Metal_N|10|0.25", "iron": "T_Detail_Metal_N|10|0.4", "brass": "T_Detail_Metal_N|10|0.2", "pewter": "T_Detail_Metal_N|10|0.25"}[kind]
    lo.data.materials.append(mk.make_mat(f"M_{asset}", texdir, asset, roughness=0.5, detail=det))
    los = [min(v.co[i] for v in lo.data.vertices) for i in range(3)]
    his = [max(v.co[i] for v in lo.data.vertices) for i in range(3)]
    if pk_ == "rect":
        pb = ((-psize[0] / 2, -psize[1] / 2, 0), (psize[0] / 2, psize[1] / 2, ph))
    else:
        pb = ((-psize, -psize, 0), (psize, psize, ph))
    col = [pb, ((los[0] * 0.6, los[1] * 0.75, ph), (his[0] * 0.6, his[1] * 0.75, his[2]))]
    pl.finish(asset, None, None, col, desc=f"{name}. {desc}", lod_ratios=(0.4, 0.12), details=tuple([det.split("|")[0]] if det else []), obj=lo)


if __name__ == "__main__":
    for k in sys.argv[1:]:
        build(int(k))
