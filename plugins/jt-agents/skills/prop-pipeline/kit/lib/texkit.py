"""Procedural PBR texture kit (numpy / PIL / scipy). Colours are authored in sRGB 0..1."""
import os, math, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from scipy import ndimage as ndi

FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fonts")
FONTS = {k: os.path.join(FONT_DIR, v) for k, v in {
    "cardo": "Cardo-Regular.ttf", "cardo_b": "Cardo-Bold.ttf", "cardo_i": "Cardo-Italic.ttf",
    "gloock": "Gloock-Regular.ttf", "italiana": "Italiana-Regular.ttf",
    "crimson": "CrimsonPro-Regular.ttf", "crimson_i": "CrimsonPro-Italic.ttf", "crimson_b": "CrimsonPro-Bold.ttf",
    "basker": "LibreBaskerville-Regular.ttf", "hand": "NothingYouCouldDo-Regular.ttf",
    "jura": "Jura-Medium.ttf", "tektur": "Tektur-Medium.ttf", "pixel": "Silkscreen-Regular.ttf",
    "mono": "JetBrainsMono-Regular.ttf", "youngserif": "YoungSerif-Regular.ttf", "dejavu": "DejaVuSans.ttf",
}.items()}
# Drop any extra .ttf/.otf into fonts/ and refer to it by file name (without extension) or by full path.


def font(name, size):
    p = FONTS.get(name, name)
    if not os.path.exists(p):
        for ext in (".ttf", ".otf", ".ttc"):
            q = os.path.join(FONT_DIR, name + ext)
            if os.path.exists(q):
                p = q
                break
    if not os.path.exists(p):
        p = FONTS["dejavu"]
    return ImageFont.truetype(p, int(size))


# ---------------- noise ----------------
def fbm(shape, base=4.0, beta=1.8, seed=0, aniso=(1.0, 1.0), hi=None):
    """Periodic fractal noise in 0..1. base: lowest frequency (cycles per image). aniso stretches (y, x) frequencies:
    aniso=(1, 8) means features are 8x longer along x."""
    if isinstance(shape, int):
        shape = (shape, shape)
    h, w = shape
    rng = np.random.default_rng(seed)
    white = rng.standard_normal((h, w)).astype(np.float32)
    F = np.fft.rfft2(white)
    fy = np.fft.fftfreq(h)[:, None] * h * aniso[0]
    fx = np.fft.rfftfreq(w)[None, :] * w * aniso[1]
    f = np.sqrt(fy * fy + fx * fx)
    amp = np.where(f >= base, 1.0 / np.maximum(f, 1e-6) ** beta, 0.0)
    if hi is not None:
        amp = np.where(f > hi, 0.0, amp)
    out = np.fft.irfft2(F * amp, s=(h, w)).astype(np.float32)
    lo_, hi_ = np.percentile(out, [0.5, 99.5])
    return np.clip((out - lo_) / max(hi_ - lo_, 1e-9), 0, 1)


def warp(img, dx, dy):
    """Sample img at (x+dx, y+dy) with wrap. dx,dy in pixels."""
    h, w = img.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    coords = [yy + dy, xx + dx]
    if img.ndim == 2:
        return ndi.map_coordinates(img, coords, order=1, mode="wrap")
    return np.dstack([ndi.map_coordinates(img[..., c], coords, order=1, mode="wrap") for c in range(img.shape[2])])


def blur(img, sigma, wrap=True):
    if sigma <= 0:
        return img
    mode = "wrap" if wrap else "nearest"
    if img.ndim == 3:
        return ndi.gaussian_filter(img, (sigma, sigma, 0), mode=mode)
    return ndi.gaussian_filter(img, sigma, mode=mode)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a + 1e-12), 0, 1)
    return t * t * (3 - 2 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def col(c):
    return np.array(c, dtype=np.float32)


def hexcol(s):
    s = s.lstrip("#")
    return np.array([int(s[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)


# ---------------- canvas ----------------
class Canvas:
    def __init__(self, w, h=None, base=(0.5, 0.5, 0.5), rough=0.5, metal=0.0):
        h = h or w
        self.w, self.h = w, h
        self.a = np.zeros((h, w, 3), np.float32) + col(base)
        self.r = np.full((h, w), rough, np.float32)
        self.m = np.full((h, w), metal, np.float32)
        self.ht = np.zeros((h, w), np.float32)
        self.e = None
        self.ao_extra = None
        self.alpha = None

    def paint(self, mask, color=None, rough=None, metal=None, height=None, emis=None):
        """Blend by mask (0..1 array or scalar). height is ADDED (mask*height)."""
        if np.isscalar(mask):
            mask = np.full((self.h, self.w), mask, np.float32)
        mask = np.clip(mask, 0, 1).astype(np.float32)
        if color is not None:
            c = color if isinstance(color, np.ndarray) and color.ndim == 3 else col(color)
            self.a = self.a * (1 - mask[..., None]) + c * mask[..., None]
        if rough is not None:
            self.r = self.r * (1 - mask) + rough * mask
        if metal is not None:
            self.m = self.m * (1 - mask) + metal * mask
        if height is not None:
            self.ht = self.ht + mask * height
        if emis is not None:
            if self.e is None:
                self.e = np.zeros((self.h, self.w, 3), np.float32)
            ec = emis if isinstance(emis, np.ndarray) and emis.ndim == 3 else col(emis)
            self.e = self.e * (1 - mask[..., None]) + ec * mask[..., None]

    def multiply(self, f):
        self.a = self.a * (f[..., None] if f.ndim == 2 else f)

    def region(self, x0, y0, x1, y1):
        """Sub-canvas view descriptor (pixel rect)."""
        return (int(x0), int(y0), int(x1), int(y1))

    def stamp(self, sub, x, y):
        """Paste another canvas at pixel (x,y)."""
        h, w = sub.h, sub.w
        self.a[y:y + h, x:x + w] = sub.a
        self.r[y:y + h, x:x + w] = sub.r
        self.m[y:y + h, x:x + w] = sub.m
        self.ht[y:y + h, x:x + w] = sub.ht
        if sub.e is not None:
            if self.e is None:
                self.e = np.zeros((self.h, self.w, 3), np.float32)
            self.e[y:y + h, x:x + w] = sub.e
        if sub.alpha is not None:
            if self.alpha is None:
                self.alpha = np.ones((self.h, self.w), np.float32)
            self.alpha[y:y + h, x:x + w] = sub.alpha

    def save(self, outdir, prefix, nstrength=4.0, ao_strength=1.0, wrap=True, ao_sigma=None):
        os.makedirs(outdir, exist_ok=True)
        a8 = (np.clip(self.a, 0, 1) * 255 + 0.5).astype(np.uint8)
        if self.alpha is not None:
            al = (np.clip(self.alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
            Image.fromarray(np.dstack([a8, al]), "RGBA").save(os.path.join(outdir, f"T_{prefix}_BC.png"))
        else:
            Image.fromarray(a8, "RGB").save(os.path.join(outdir, f"T_{prefix}_BC.png"))
        n = normal_from_height(self.ht, nstrength, wrap)
        Image.fromarray(n, "RGB").save(os.path.join(outdir, f"T_{prefix}_N.png"))
        ao = ao_from_height(self.ht, ao_strength, ao_sigma or max(self.w, self.h) / 256, wrap)
        if self.ao_extra is not None:
            ao = ao * self.ao_extra
        orm = np.dstack([ao, self.r, self.m])
        Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(outdir, f"T_{prefix}_ORM.png"))
        if self.e is not None:
            Image.fromarray((np.clip(self.e, 0, 1) * 255 + 0.5).astype(np.uint8), "RGB").save(os.path.join(outdir, f"T_{prefix}_E.png"))


def normal_from_height(ht, strength=4.0, wrap=True):
    mode = "wrap" if wrap else "nearest"
    dx = ndi.sobel(ht, axis=1, mode=mode) / 8.0
    dy = ndi.sobel(ht, axis=0, mode=mode) / 8.0
    nx = -dx * strength
    ny = dy * strength   # image y down -> OpenGL +Y up
    nz = np.ones_like(ht)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    n = np.dstack([nx / l, ny / l, nz / l]) * 0.5 + 0.5
    return (np.clip(n, 0, 1) * 255 + 0.5).astype(np.uint8)


def ao_from_height(ht, strength=1.0, sigma=8.0, wrap=True):
    if strength <= 0 or float(ht.max() - ht.min()) < 1e-6:
        return np.ones_like(ht)
    b = blur(ht, sigma, wrap)
    d = (b - ht)   # positive where lower than surroundings
    rng = max(float(ht.max() - ht.min()), 1e-6)
    return np.clip(1.0 - np.clip(d / rng, 0, 1) * 2.2 * strength, 0.25, 1.0).astype(np.float32)


# ---------------- drawing helpers (PIL masks) ----------------
def new_mask(w, h=None):
    return Image.new("L", (w, h or w), 0)


def mask_arr(im):
    return np.asarray(im, np.float32) / 255.0


def text_mask(w, h, text, fnt, xy=None, anchor="mm", spacing=0, stroke=0):
    im = new_mask(w, h)
    d = ImageDraw.Draw(im)
    xy = xy or (w / 2, h / 2)
    if spacing:
        # manual tracking
        tw = sum(d.textlength(ch, font=fnt) + spacing for ch in text) - spacing
        x = xy[0] - tw / 2 if anchor[0] == "m" else xy[0]
        for ch in text:
            d.text((x, xy[1]), ch, fill=255, font=fnt, anchor="l" + anchor[1], stroke_width=stroke, stroke_fill=255)
            x += d.textlength(ch, font=fnt) + spacing
    else:
        d.text(xy, text, fill=255, font=fnt, anchor=anchor, stroke_width=stroke, stroke_fill=255)
    return mask_arr(im)


def fit_font(name, text, max_w, max_h, start=None):
    size = int(start or max_h)
    while size > 6:
        f = font(name, size)
        l, t, r, b = f.getbbox(text)
        if r - l <= max_w and b - t <= max_h:
            return f
        size = int(size * 0.94)
    return font(name, size)


def stroke_poly(draw, pts, widths, fill=255):
    """Draw a tapering stroke as stamped circles along a dense polyline."""
    for (x, y), w in zip(pts, widths):
        r = w / 2
        draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def clothoid(x, y, heading, length, k0, k1, step=1.0):
    """Euler spiral polyline: curvature goes k0->k1 linearly along length."""
    pts = []
    n = max(2, int(length / step))
    for i in range(n + 1):
        s = i / n
        pts.append((x, y))
        k = k0 + (k1 - k0) * s
        heading += k * (length / n)
        x += math.cos(heading) * (length / n)
        y += math.sin(heading) * (length / n)
    return pts, heading


def draw_scroll(draw, x, y, heading, length, width, rng, depth=3, side=1, leaf=True):
    """Acanthus-like scroll: a clothoid that curls into a spiral, with alternating child scrolls and leaf buds."""
    curl = side * rng.uniform(5.0, 7.5) / length
    pts, _ = clothoid(x, y, heading, length, side * rng.uniform(0.2, 0.8) / length, curl * 2.2, step=1.0)
    n = len(pts)
    widths = [max(1.0, width * (1 - 0.82 * (i / n) ** 1.3)) for i in range(n)]
    stroke_poly(draw, pts, widths)
    # terminal bud
    ex, ey = pts[-1]
    rb = width * 0.9
    draw.ellipse((ex - rb, ey - rb, ex + rb, ey + rb), fill=255)
    if depth > 0:
        nchild = rng.choice([2, 3]) if depth > 1 else rng.choice([1, 2])
        for c in range(nchild):
            t = (c + 1) / (nchild + 1.3) + rng.uniform(-0.05, 0.05)
            i = int(t * n * 0.72)
            px, py = pts[i]
            qx, qy = pts[min(n - 1, i + 2)]
            hd = math.atan2(qy - py, qx - px)
            cs = -side if c % 2 == 0 else side
            draw_scroll(draw, px, py, hd + cs * rng.uniform(0.5, 0.9), length * rng.uniform(0.42, 0.58), width * 0.62, rng, depth - 1, cs, leaf)
    if leaf:
        # leaf blades along the outside of the stem
        for t in np.linspace(0.12, 0.6, 4):
            i = int(t * n)
            px, py = pts[i]
            qx, qy = pts[min(n - 1, i + 2)]
            hd = math.atan2(qy - py, qx - px) - side * 1.05
            ll = width * rng.uniform(2.2, 3.4)
            lp, _ = clothoid(px, py, hd, ll, side * 0.5 / ll, side * 2.5 / ll, step=1.0)
            lw = [max(1.0, width * 0.8 * math.sin(math.pi * (j + 1) / (len(lp) + 1)) ** 0.7) for j in range(len(lp))]
            stroke_poly(draw, lp, lw)


def rosette(draw, cx, cy, r, petals=8, rng=None, rings=2):
    """Open-work rosette: outlined petals in two rings with a beaded centre."""
    for ring in range(rings):
        rr = r * (1 - 0.42 * ring)
        off = math.pi / petals * ring
        for i in range(petals):
            a = off + math.tau * i / petals
            px, py = cx + math.cos(a) * rr * 0.55, cy + math.sin(a) * rr * 0.55
            for scale, fill in ((1.0, 255), (0.68, 0), (0.22, 255)):
                pts = []
                for k in range(24):
                    t = math.tau * k / 24
                    ex, ey = math.cos(t) * rr * 0.45 * scale, math.sin(t) * rr * 0.2 * scale
                    pts.append((px + ex * math.cos(a) - ey * math.sin(a), py + ex * math.sin(a) + ey * math.cos(a)))
                draw.polygon(pts, fill=fill)
    draw.ellipse((cx - r * 0.16, cy - r * 0.16, cx + r * 0.16, cy + r * 0.16), fill=0)
    draw.ellipse((cx - r * 0.13, cy - r * 0.13, cx + r * 0.13, cy + r * 0.13), fill=255)
    draw.ellipse((cx - r * 0.07, cy - r * 0.07, cx + r * 0.07, cy + r * 0.07), fill=0)


def symmetrize(arr, mode):
    """mode: 'x' mirror left->right, 'y' mirror top->bottom, 'xy' both, 'd4' full dihedral (square)."""
    a = arr
    if "x" in mode or mode == "d4":
        a = np.maximum(a, a[:, ::-1])
    if "y" in mode or mode == "d4":
        a = np.maximum(a, a[::-1, :])
    if mode == "d4" and a.shape[0] == a.shape[1]:
        a = np.maximum(a, a.T)
    return a


def radial_repeat(arr, n, mirror=True):
    """Take the wedge around +x of a square mask and repeat it n times around the centre."""
    h, w = arr.shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = (w - 1) / 2, (h - 1) / 2
    dx, dy = xx - cx, yy - cy
    r = np.sqrt(dx * dx + dy * dy)
    th = np.arctan2(dy, dx)
    seg = math.tau / n
    t = np.mod(th + seg / 2, seg) - seg / 2
    if mirror:
        t = np.abs(t)
    sx = cx + r * np.cos(t)
    sy = cy + r * np.sin(t)
    return ndi.map_coordinates(arr, [sy, sx], order=1, mode="constant")


def rinceau_tile(cw, h, seed, lw=None, depth=2):
    """One tileable cell of a running vine scroll (rinceau): a sine stem with a scroll curling into each lobe."""
    rng = random.Random(seed)
    lw = lw or max(1.5, h / 55)
    W = cw * 3
    im = new_mask(W, h)
    d = ImageDraw.Draw(im)
    amp = h * 0.20
    mid = h / 2
    # stem
    pts = [(x, mid + amp * math.sin(math.tau * x / cw)) for x in range(0, W + 1)]
    stroke_poly(d, pts, [lw * 2.2] * len(pts))
    st = random.getstate()
    for cell in range(-1, 4):
        r2 = random.Random(seed * 7 + 1)   # same scrolls in every cell => tileable
        for half, side in ((0.0, -1), (0.5, 1)):
            x0 = (cell + half) * cw
            y0 = mid
            # stem heading at the zero crossing
            hd = math.atan2(amp * math.tau / cw * (1 if half == 0 else -1), 1.0)
            L = math.hypot(cw * 0.5, h * 0.5) * r2.uniform(1.25, 1.4)
            draw_scroll(d, x0, y0, hd - side * 0.15, L, lw * 2.4, r2, depth=depth, side=side)
            # small counter-curl on the other side
            draw_scroll(d, x0 + cw * 0.12, y0 + (amp * 0.7 if half == 0 else -amp * 0.7), hd + side * 1.2, L * 0.38, lw * 1.6, r2, depth=1, side=-side)
            bx, by = x0 + cw * 0.25, mid + (amp if half == 0 else -amp) * 1.0
            d.ellipse((bx - lw * 2, by - lw * 2, bx + lw * 2, by + lw * 2), fill=255)
    a = mask_arr(im)[:, cw:2 * cw]
    return a


def filigree_strip(w, h, seed, line=None, cells=None, rules=True, depth=2):
    """Horizontal running filigree band, tileable in x."""
    cells = cells or max(1, round(w / (h * 1.9)))
    cw = int(round(w / cells))
    tile = rinceau_tile(cw, h, seed, line, depth)
    a = np.tile(tile, (1, cells))
    if a.shape[1] != w:
        a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((w, h), Image.LANCZOS), np.float32) / 255
    if rules:
        lw = line or max(1.5, h / 55)
        im2 = new_mask(w, h)
        d2 = ImageDraw.Draw(im2)
        for yy, ww in ((h * 0.045, 1.5), (h * 0.045 + lw * 3, 0.8), (h * 0.955, 1.5), (h * 0.955 - lw * 3, 0.8)):
            d2.line((0, yy, w, yy), fill=255, width=max(1, int(round(lw * ww))))
        a = np.maximum(a * (np.abs(np.linspace(-1, 1, h))[:, None] < 0.84), mask_arr(im2))
    return a


def corner_block(size, seed, lw=None):
    rng = random.Random(seed)
    lw = lw or max(1.5, size / 55)
    im = new_mask(size, size)
    d = ImageDraw.Draw(im)
    c = (size - 1) / 2
    for k in range(4):
        a0 = math.pi / 4 + k * math.pi / 2
        r2 = random.Random(seed)
        draw_scroll(d, c + math.cos(a0) * size * 0.1, c + math.sin(a0) * size * 0.1, a0 - 0.5, size * 0.52, lw * 2.4, r2, depth=2, side=1)
    a = mask_arr(im)
    a = np.maximum(a, a[:, ::-1])
    a = np.maximum(a, a.T)
    im2 = new_mask(size, size)
    d2 = ImageDraw.Draw(im2)
    rosette(d2, c, c, size * 0.2, petals=8)
    m = size * 0.045
    d2.rectangle((m, m, size - 1 - m, size - 1 - m), outline=255, width=max(1, int(lw * 1.5)))
    return np.maximum(a, mask_arr(im2))


def filigree_border(w, h, seed, margin=0.03, band=0.14, line=None):
    """Rectangular frame: rinceau bands along the edges, ornamental corner blocks. Returns mask 0..1."""
    m = int(margin * min(w, h))
    b = int(band * min(w, h))
    lw = line or max(1.5, b / 55)
    a = np.zeros((h, w), np.float32)
    top = filigree_strip(w - 2 * m - 2 * b, b, seed, lw)
    side = filigree_strip(h - 2 * m - 2 * b, b, seed + 1, lw)
    a[m:m + b, m + b:w - m - b] = top
    a[h - m - b:h - m, m + b:w - m - b] = top[::-1, ::-1]
    a[m + b:h - m - b, m:m + b] = np.rot90(side, 1)
    a[m + b:h - m - b, w - m - b:w - m] = np.rot90(side, 3)
    cb = corner_block(b, seed + 2, lw)
    for (y, x) in ((m, m), (m, w - m - b), (h - m - b, m), (h - m - b, w - m - b)):
        a[y:y + b, x:x + b] = cb
    return a


def polar_ring(strip, size, r0, r1):
    """Wrap a (tileable) strip into an annulus r0..r1 (fractions of size). Strip top = outer edge."""
    sh, sw = strip.shape
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    c = (size - 1) / 2
    dx, dy = xx - c, yy - c
    r = np.sqrt(dx * dx + dy * dy) / size
    th = (np.arctan2(dy, dx) + math.pi) / math.tau
    v = (r1 - r) / (r1 - r0)
    inside = (v >= 0) & (v <= 1)
    sy = np.clip(v, 0, 1) * (sh - 1)
    sx = np.mod(th * sw, sw)
    out = ndi.map_coordinates(strip, [sy, sx], order=1, mode="wrap")
    return np.where(inside, out, 0).astype(np.float32)


def filigree_medallion(size, seed, n=8, r_in=0.07, r_out=0.47, line=None, depth=3, rings=2):
    """Radially symmetric filigree medallion (square mask): rosette, radial scroll wedges, concentric rinceau rings."""
    rng = random.Random(seed)
    c = (size - 1) / 2
    lw = line or max(2.0, size / 520)
    a = np.zeros((size, size), np.float32)
    # ring layout
    if rings >= 2:
        bands = [(r_out - 0.085, r_out), (r_in + 0.105, r_in + 0.175)]
        wedge = (r_in + 0.185, r_out - 0.095)
    elif rings == 1:
        bands = [(r_out - 0.085, r_out)]
        wedge = (r_in + 0.03, r_out - 0.095)
    else:
        bands = []
        wedge = (r_in + 0.03, r_out)
    for i, (r0, r1) in enumerate(bands):
        bh = int((r1 - r0) * size * 2)
        circ = math.tau * (r0 + r1) / 2 * size
        cells = max(n, int(round(circ * 2 / (bh * 1.9) / n)) * n)
        strip = filigree_strip(int(cells * bh * 1.9), bh, seed + 11 * i, None, cells=cells)
        a = np.maximum(a, polar_ring(strip, size, r0, r1))
    # radial wedge scrolls
    im = new_mask(size, size)
    d = ImageDraw.Draw(im)
    R0, R1 = wedge[0] * size, wedge[1] * size
    span = R1 - R0
    draw_scroll(d, c + R0, c + lw, 0.05, span * 1.25, lw * 3.0, rng, depth=depth, side=1)
    draw_scroll(d, c + R0 + span * 0.35, c + lw, 0.35, span * 0.75, lw * 2.4, rng, depth=max(1, depth - 1), side=1)
    draw_scroll(d, c + R1, c + lw, math.pi - 0.3, span * 0.6, lw * 2.2, rng, depth=max(1, depth - 1), side=-1)
    w_ = radial_repeat(mask_arr(im), n, mirror=True)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    rr = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / size
    w_ = np.where((rr > wedge[0] - 0.004) & (rr < wedge[1] + 0.004), w_, 0)
    a = np.maximum(a, w_)
    im2 = new_mask(size, size)
    d2 = ImageDraw.Draw(im2)
    rosette(d2, c, c, (r_in + 0.03) * size, petals=n, rings=2)
    nb = n * 8
    for i in range(nb):
        a_ = math.tau * i / nb
        rb = (r_out + 0.012) * size
        bx, by = c + math.cos(a_) * rb, c + math.sin(a_) * rb
        d2.ellipse((bx - lw * 1.8, by - lw * 1.8, bx + lw * 1.8, by + lw * 1.8), fill=255)
    return np.maximum(a, mask_arr(im2))


def aa(mask, sigma=0.7):
    return np.clip(blur(mask, sigma, wrap=False), 0, 1)


# ---------------- materials ----------------
def shear(img, k):
    """Periodic integer shear: rows shift by k*y (keeps tileability)."""
    h, w = img.shape[:2]
    out = np.empty_like(img)
    for y in range(h):
        out[y] = np.roll(img[y], int(round(k * y * w / h)), axis=0)
    return out


def marble(shape, seed, base=(0.93, 0.92, 0.90), vein=(0.18, 0.18, 0.2), cloud=(0.80, 0.80, 0.82), vein_amount=1.0,
           scale=1.0, direction=1, gold=None):
    """Polished veined marble with a dominant vein direction. Returns (albedo HxWx3, vein_mask HxW)."""
    if isinstance(shape, int):
        shape = (shape, shape)
    h, w = shape
    S = max(h, w)
    wx = (fbm(shape, 2 * scale, 2.3, seed + 3) - 0.5) * S * 0.16
    wy = (fbm(shape, 2 * scale, 2.3, seed + 4) - 0.5) * S * 0.16
    a = np.zeros((h, w, 3), np.float32) + col(base)
    n1 = shear(fbm(shape, 1.5 * scale, 2.0, seed + 1, aniso=(2.0, 1.0)), direction)
    clouds = smoothstep(0.4, 0.85, warp(n1, wx * 0.6, wy * 0.6))
    a = lerp(a, col(cloud), clouds[..., None] * 0.6)
    vm = np.zeros((h, w), np.float32)
    layers = ((1.0, 0.030, 1.0, 1.0, 3.0), (2.0, 0.018, 0.8, 0.7, 3.5), (4.0, 0.012, 0.55, 0.45, 3.0), (9.0, 0.008, 0.3, 0.25, 2.0))
    for i, (fr, sharp, amt, wscale, an) in enumerate(layers):
        n = fbm(shape, fr * scale, 2.1, seed + 10 + i, hi=fr * scale * 8, aniso=(an, 1.0))
        n = shear(n, direction * (1 if i % 2 == 0 else 2))
        n = warp(n, wx * wscale, wy * wscale)
        ridge = 1 - np.abs(n * 2 - 1)
        gate = smoothstep(0.42, 0.62, warp(fbm(shape, 2.5 * scale, 2.0, seed + 30 + i), wy * 0.3, wx * 0.3))
        thick = 0.5 + 1.5 * fbm(shape, 4 * scale, 2.0, seed + 40 + i)
        v = smoothstep(1 - sharp * 2.5 * thick, 1 - sharp * 0.3, ridge) * gate
        vm = np.maximum(vm, v * amt)
    vm = np.clip(vm * vein_amount, 0, 1)
    soft = blur(vm, S / 700)
    halo = blur(vm, S / 90)
    a = lerp(a, col(vein), np.clip(soft * 0.92 + halo * 0.45, 0, 1)[..., None])
    if gold is not None:
        g = shear(fbm(shape, 3 * scale, 2.0, seed + 77, hi=40, aniso=(3.0, 1.0)), direction)
        g = warp(g, wx * 0.8, wy * 0.8)
        gm = smoothstep(0.97, 0.995, 1 - np.abs(g * 2 - 1))
        a = lerp(a, col(gold), gm[..., None])
    sp = fbm(shape, 80 * scale, 0.8, seed + 50)
    a = a * (0.965 + 0.07 * sp[..., None])
    return np.clip(a, 0, 1), vm


def wood(shape, seed, dark=(0.20, 0.06, 0.03), light=(0.52, 0.20, 0.08), rings=5.0, stretch=7.0, along="x", figure=0.5):
    """Flat-sawn hardwood with cathedral grain. Returns (albedo, height 0..1, pore mask)."""
    if isinstance(shape, int):
        shape = (shape, shape)
    h, w = shape
    S = max(h, w)
    if along == "x":
        an = (1.0, max(1.0, stretch * (h / w) ** 0.6))
        pan = (1.0, max(1.0, 30.0 * h / w))
    else:
        an = (max(1.0, stretch * (w / h) ** 0.6), 1.0)
        pan = (max(1.0, 30.0 * w / h), 1.0)
    base = fbm(shape, 1.0, 2.6, seed + 1, aniso=an, hi=12)
    wob = fbm(shape, 2.0, 2.2, seed + 2, aniso=(an[0] * 0.3 + 0.7, an[1] * 0.3 + 0.7))
    fine = fbm(shape, 8.0, 1.8, seed + 7, aniso=an)
    field = base * rings + wob * 1.2 * figure + fine * 0.12
    fr = field - np.floor(field)
    ring = smoothstep(0.0, 1.0, fr) ** 1.3
    line = smoothstep(0.80, 0.98, fr) * (1 - smoothstep(0.98, 1.0, fr))
    mott = fbm(shape, 2.0, 2.0, seed + 3, aniso=an)
    tone = np.clip(0.22 + 0.46 * ring + 0.16 * mott, 0, 1)
    a = lerp(col(light), col(dark), tone[..., None])
    a = lerp(a, col(dark) * 0.6, (line * 0.55)[..., None])
    pores = fbm(shape, 70.0, 0.5, seed + 4, aniso=pan)
    pm = smoothstep(0.70, 0.9, pores) * (0.35 + 0.65 * ring)
    a = lerp(a, col(dark) * 0.5, (pm * 0.32)[..., None])
    # ribbon figure across the grain (chatoyance)
    fan = (6.0, 1.0) if along == "x" else (1.0, 6.0)
    fig = fbm(shape, 5.0, 1.8, seed + 5, aniso=fan)
    a = a * (1.0 + 0.22 * figure * (fig[..., None] - 0.5))
    fib = fbm(shape, 140.0, 0.4, seed + 6, aniso=pan)
    a = a * (0.94 + 0.12 * fib[..., None])
    ht = 0.5 + 0.2 * (ring - 0.5) - 0.5 * pm - 0.2 * line + 0.06 * (fib - 0.5)
    return np.clip(a, 0, 1), ht.astype(np.float32), pm


def stone(shape, seed, base=(0.45, 0.44, 0.42), var=(0.30, 0.29, 0.28), speck=(0.75, 0.74, 0.72), scale=1.0):
    if isinstance(shape, int):
        shape = (shape, shape)
    n = fbm(shape, 3 * scale, 1.6, seed)
    f = fbm(shape, 40 * scale, 0.7, seed + 1)
    a = lerp(col(base), col(var), n[..., None])
    sp = smoothstep(0.78, 0.92, fbm(shape, 90 * scale, 0.3, seed + 2))
    a = lerp(a, col(speck), (sp * 0.5)[..., None])
    a = a * (0.9 + 0.2 * f[..., None])
    ht = 0.6 * n + 0.4 * f - 0.3 * smoothstep(0.7, 0.9, fbm(shape, 20 * scale, 1.0, seed + 3))
    return np.clip(a, 0, 1), ht.astype(np.float32)


def parchment(shape, seed, base=(0.80, 0.70, 0.50), stain=(0.55, 0.40, 0.22), edge_dark=0.5, fibre=1.0):
    if isinstance(shape, int):
        shape = (shape, shape)
    h, w = shape
    n = fbm(shape, 2, 2.0, seed)
    n2 = fbm(shape, 6, 1.6, seed + 1)
    a = np.zeros((h, w, 3), np.float32) + col(base)
    a = lerp(a, col(stain), (smoothstep(0.45, 0.9, n) * 0.55)[..., None])
    a = a * (0.9 + 0.2 * n2[..., None])
    fib = fbm(shape, 70, 0.5, seed + 2, aniso=(1.0, 6.0))
    a = a * (0.95 + 0.1 * fibre * fib[..., None])
    # foxing spots
    fx = smoothstep(0.86, 0.95, fbm(shape, 30, 1.0, seed + 3))
    a = lerp(a, col(stain) * 0.8, (fx * 0.5)[..., None])
    ht = 0.5 * n2 + 0.5 * fib
    return np.clip(a, 0, 1), ht.astype(np.float32)


# ---------------- invented scripts ----------------
class Script:
    """A procedurally invented alphabet: each glyph is a few strokes on a small grid."""

    def __init__(self, seed, style="runic", nglyph=28):
        rng = random.Random(seed)
        self.style = style
        self.glyphs = []
        for g in range(nglyph):
            strokes = []
            ns = rng.choice([2, 3, 3, 4]) if style != "dots" else rng.choice([1, 2, 3])
            pts = [(x / 2, y / 3) for x in range(3) for y in range(4)]
            cur = rng.choice(pts)
            for s in range(ns):
                nxt = rng.choice(pts)
                while nxt == cur:
                    nxt = rng.choice(pts)
                if style == "cursive":
                    ctrl = (rng.uniform(0, 1), rng.uniform(0, 1))
                    strokes.append(("q", cur, ctrl, nxt))
                elif style == "dots":
                    strokes.append(("d", cur, None, nxt))
                else:
                    strokes.append(("l", cur, None, nxt))
                cur = nxt if rng.random() < 0.7 else rng.choice(pts)
            if style in ("runic", "scratch") and rng.random() < 0.35:
                strokes.append(("d", rng.choice(pts), None, None))
            self.glyphs.append(strokes)

    def draw_glyph(self, d, gi, x, y, gw, gh, width, fill=255, rng=None):
        jit = (lambda: rng.uniform(-0.06, 0.06)) if rng else (lambda: 0.0)
        for kind, p0, c, p1 in self.glyphs[gi % len(self.glyphs)]:
            x0, y0 = x + (p0[0] + jit()) * gw, y + (p0[1] + jit()) * gh
            if kind == "d" and p1 is None:
                r = width * 0.9
                d.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=fill)
                continue
            x1, y1 = x + (p1[0] + jit()) * gw, y + (p1[1] + jit()) * gh
            if kind == "l":
                d.line((x0, y0, x1, y1), fill=fill, width=max(1, int(round(width))))
            elif kind == "d":
                r = width * 0.9
                d.ellipse((x0 - r, y0 - r, x0 + r, y0 + r), fill=fill)
                d.ellipse((x1 - r, y1 - r, x1 + r, y1 + r), fill=fill)
            else:
                cx, cy = x + c[0] * gw, y + c[1] * gh
                pts = []
                for i in range(9):
                    t = i / 8
                    pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1))
                d.line(pts, fill=fill, width=max(1, int(round(width))), joint="curve")

    def write(self, d, box, rng, size, width=None, fill=255, line_gap=1.6, ragged=0.25, para=0.12):
        """Fill a box (x0,y0,x1,y1) with lines of invented words."""
        x0, y0, x1, y1 = box
        gh = size
        gw = size * 0.62
        width = width or max(1.0, size / 9)
        y = y0
        while y + gh <= y1:
            x = x0 + (gw * 2 if rng.random() < para else 0)
            end = x1 - rng.uniform(0, ragged) * (x1 - x0)
            while x + gw < end:
                wl = rng.randint(2, 8)
                for k in range(wl):
                    if x + gw >= end:
                        break
                    self.draw_glyph(d, rng.randrange(len(self.glyphs)), x, y, gw * 0.8, gh, width, fill, rng)
                    x += gw
                x += gw * 0.8
            y += gh * line_gap
            if rng.random() < para * 0.6:
                y += gh * 0.8


# ---------------- carving / lettering helpers ----------------
def text_arc_mask(w, h, text, fnt, cx, cy, radius, top=True, spacing=0.0):
    """Text along a circle. top=True: over the top, letters' tops outward. top=False: along the bottom (smile), tops toward centre."""
    im = new_mask(w, h)
    d = ImageDraw.Draw(im)
    adv = [d.textlength(ch, font=fnt) + spacing for ch in text]
    total = sum(adv)
    ang_total = total / radius
    a = (1.5 * math.pi - ang_total / 2) if top else (0.5 * math.pi + ang_total / 2)
    asc, desc = fnt.getmetrics()
    ts = int((asc + desc) * 1.6)
    for ch, ad in zip(text, adv):
        half = ad / 2 / radius
        a = a + half if top else a - half
        tile = new_mask(ts, ts)
        ImageDraw.Draw(tile).text((ts / 2, ts / 2), ch, fill=255, font=fnt, anchor="mm")
        rot = math.degrees(1.5 * math.pi - a) if top else math.degrees(0.5 * math.pi - a)
        tile = tile.rotate(rot, resample=Image.BICUBIC)
        px, py = cx + radius * math.cos(a), cy + radius * math.sin(a)
        box = (int(px - ts / 2), int(py - ts / 2))
        im.paste(Image.fromarray(np.maximum(np.asarray(im.crop((box[0], box[1], box[0] + ts, box[1] + ts))), np.asarray(tile))), box)
        a = a + half if top else a - half
    return mask_arr(im)


def crest_symbol(size, weight=0.075):
    """The '<+>' mark as carved strokes with flared ends. Square mask."""
    S = size
    im = new_mask(S, S)
    d = ImageDraw.Draw(im)
    lw = int(S * weight)

    def seg(p, q):
        d.line((p[0] * S, p[1] * S, q[0] * S, q[1] * S), fill=255, width=lw)
        for x, y in (p, q):
            r = lw * 0.62
            d.ellipse((x * S - r, y * S - r, x * S + r, y * S + r), fill=255)
    seg((0.30, 0.24), (0.08, 0.5)); seg((0.08, 0.5), (0.30, 0.76))
    seg((0.70, 0.24), (0.92, 0.5)); seg((0.92, 0.5), (0.70, 0.76))
    seg((0.5, 0.30), (0.5, 0.70)); seg((0.36, 0.5), (0.64, 0.5))
    return mask_arr(im)


def shield_mask(size, lw=None):
    """Heraldic shield outline (double line). Square mask."""
    S = size
    lw = lw or max(2, S // 70)
    im = new_mask(S, S)
    d = ImageDraw.Draw(im)

    def outline(k):
        pts = []
        for i in range(41):
            t = i / 40
            # right half from top-centre down to the point
            if t < 0.45:
                x, y = 0.5 + 0.40 * (t / 0.45) ** 0.5 * (1 if t > 0 else 0), 0.10
                x = 0.5 + 0.40 * min(1.0, t / 0.4)
            else:
                u = (t - 0.45) / 0.55
                x = 0.5 + 0.40 * math.cos(u * math.pi / 2) ** 0.75
                y = 0.10 + 0.82 * math.sin(u * math.pi / 2) ** 1.25
            pts.append((x, y))
        full = [(1 - x, y) for x, y in pts[::-1]] + pts
        return [((0.5 + (x - 0.5) * k) * S, (0.5 + (y - 0.5) * k) * S) for x, y in full]
    d.line(outline(1.0) + outline(1.0)[:1], fill=255, width=int(lw * 2.2), joint="curve")
    d.line(outline(0.88) + outline(0.88)[:1], fill=255, width=lw, joint="curve")
    return mask_arr(im)


def vcut(mask, half_px):
    """V-groove depth profile (0..1) from a binary-ish mask: deepest along the stroke centre."""
    inside = mask > 0.5
    dist = ndi.distance_transform_edt(inside)
    return np.clip(dist / max(half_px, 1e-6), 0, 1).astype(np.float32)
