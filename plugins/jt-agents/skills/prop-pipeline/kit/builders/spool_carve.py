"""Lift the pen strokes from carvings_top.jpg into a clean, centred, high-res burn mask."""
import sys, os, math
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("SPOOL_SKETCH") or os.path.join(HERE, "spool_ref", "carvings_top.jpg")   # the sketch is not bundled: point SPOOL_SKETCH at it
OUT = os.path.join(HERE, "spool_ref") + os.sep


def extract(S=4096, disc_frac=0.955, debug=False):
    """Returns (mask SxS float 0..1 of strokes, hub_radius_frac). Disc centre = image centre; disc radius = disc_frac*S/2."""
    g = np.asarray(Image.open(SRC).convert("L"), np.float32) / 255
    bg = ndi.gaussian_filter(ndi.maximum_filter(g, 25), 30)
    n = np.clip(g / np.maximum(bg, 1e-3), 0, 1)
    ink = n < 0.55
    H, W = g.shape
    yy, xx = np.mgrid[0:H, 0:W]
    k0 = W / 1500.0
    c0 = np.array([755.0, 1042.0]) * k0          # measured on the sketch
    R0 = 612.0 * k0
    rr0 = np.hypot(xx - c0[0], yy - c0[1])
    # outline circle: ink within a narrow annulus around the measured radius
    sel = ink & (np.abs(rr0 - R0) < 26 * k0)
    P = np.c_[xx[sel], yy[sel]].astype(np.float64)
    for _ in range(5):
        A = np.c_[2 * P[:, 0], 2 * P[:, 1], np.ones(len(P))]
        b = (P ** 2).sum(1)
        cx, cy, k = np.linalg.lstsq(A, b, rcond=None)[0]
        R = math.sqrt(k + cx * cx + cy * cy)
        d = np.abs(np.hypot(P[:, 0] - cx, P[:, 1] - cy) - R)
        P = P[d < max(5 * k0, np.percentile(d, 75))]
    # hub scribble: dense dark blob near the middle
    dens = ndi.gaussian_filter(ink.astype(np.float32), 14 * k0)
    dens[np.hypot(xx - cx, yy - cy) > R * 0.36] = 0
    blob = dens > 0.62
    lab, nl = ndi.label(blob)
    sizes = ndi.sum(blob, lab, range(1, nl + 1))
    blob = ndi.binary_fill_holes(lab == (1 + int(np.argmax(sizes))))
    by, bx = ndi.center_of_mass(blob)
    br = math.sqrt(blob.sum() / math.pi) + 12 * k0
    if debug:
        print("circle", cx, cy, R, "hub", bx, by, br)
    # erase the hand-drawn outline: it is always the outermost stroke, so follow the outermost ink radius per angle
    rr = np.hypot(xx - cx, yy - cy)
    th = np.arctan2(yy - cy, xx - cx)
    NA = 1440
    band = ink & (np.abs(rr - R) < 40 * k0)
    ai = ((th[band] + math.pi) / math.tau * NA).astype(int) % NA
    rout = np.full(NA, np.nan)
    np.fmax.at(rout, ai, rr[band])
    idx = np.arange(NA)
    ok = ~np.isnan(rout)
    rout = np.interp(idx, idx[ok], rout[ok], period=NA)
    rout = ndi.median_filter(rout, 161, mode="wrap")
    rout = ndi.gaussian_filter1d(rout, 12, mode="wrap")
    rlim = rout[((th + math.pi) / math.tau * NA).astype(int) % NA]
    dh = np.hypot(xx - bx, yy - by)
    keep = (rr < rlim - 9 * k0) & (dh > br * 1.04)
    # drop small leftovers of the hub scribble's edge
    lab, nl = ndi.label(ink & keep)
    if nl:
        far = ndi.maximum(dh, lab, range(1, nl + 1))
        area = ndi.sum(np.ones_like(dh), lab, range(1, nl + 1))
        bad = np.where((far < br * 1.3) & (area < 1500 * k0 * k0))[0] + 1
        keep &= ~np.isin(lab, bad)
    # drop hairline outline traces that live entirely in the outermost band, and anything not attached to real ink
    lab, nl = ndi.label(ink & keep, structure=np.ones((3, 3)))
    if nl:
        rmin = ndi.minimum(rr, lab, range(1, nl + 1))
        objs = ndi.find_objects(lab)
        longd = np.array([max(o[0].stop - o[0].start, o[1].stop - o[1].start) for o in objs])
        area = ndi.sum(np.ones_like(rr), lab, range(1, nl + 1))
        thin = area / np.maximum(longd, 1) < 5.0 * k0          # hairlines: long but with very little ink
        bad = np.where((rmin > R - 50 * k0) & ((longd > 30 * k0) | thin) & ~((longd < 26 * k0) & ~thin))[0] + 1
        good = (lab > 0) & ~np.isin(lab, bad)
        keep &= ndi.binary_dilation(good, iterations=int(4 * k0))
    soft = np.where(keep, 1 - n, 0).astype(np.float32)          # darkness 0..1
    # similarity transform: hub centre -> texture centre; farthest outline point stays inside the disc
    reach = R + math.hypot(cx - bx, cy - by)
    scale = (disc_frac * S / 2) / reach
    oy, ox = np.mgrid[0:S, 0:S].astype(np.float32)
    sx = (ox - S / 2) / scale + bx
    sy = (oy - S / 2) / scale + by
    up = ndi.map_coordinates(soft, [sy, sx], order=3, mode="constant")
    up = ndi.gaussian_filter(up, scale * 0.55)
    m = np.clip((up - 0.2) / 0.22, 0, 1)
    m = m * m * (3 - 2 * m)
    return m.astype(np.float32), br * scale / (S / 2), (R * scale / (S / 2))


if __name__ == "__main__":
    m, hub, rim = extract(2048, debug=True)
    print("hub frac", hub, "rim frac", rim, "coverage", float(m.mean()))
    Image.fromarray((255 - m * 255).astype(np.uint8)).save(OUT + "mask_preview.png")
