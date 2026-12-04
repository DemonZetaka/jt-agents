"""Manuscript page drawing kit: inks drawn as PIL masks, composited onto parchment."""
import math, random
import numpy as np
from PIL import Image, ImageDraw
from . import texkit as tk

SYL = ["ar", "en", "ur", "is", "om", "ae", "ti", "ra", "vel", "mor", "dun", "eth", "qua", "lix", "tor", "num", "sa", "ke", "phi", "ro",
       "the", "an", "ul", "ir", "os", "ven", "cal", "dra", "mi", "ne", "su", "ta", "lor", "gan", "hel", "ix", "ob", "ys", "zen", "cor"]


def word(rng, lo=1, hi=4):
    return "".join(rng.choice(SYL) for _ in range(rng.randint(lo, hi)))


def sentence(rng, n=None):
    n = n or rng.randint(4, 10)
    w = [word(rng) for _ in range(n)]
    w[0] = w[0].capitalize()
    return " ".join(w) + rng.choice([".", ".", ";", ":"])


class Page:
    """A page with several ink layers. Coordinates are pixels."""

    def __init__(self, w, h, seed=0):
        self.w, self.h = w, h
        self.rng = random.Random(seed)
        self.layers = {}
        self.draws = {}

    def ink(self, name="black"):
        if name not in self.layers:
            self.layers[name] = Image.new("L", (self.w, self.h), 0)
            self.draws[name] = ImageDraw.Draw(self.layers[name])
        return self.draws[name]

    def mask(self, name):
        return tk.mask_arr(self.layers[name]) if name in self.layers else np.zeros((self.h, self.w), np.float32)

    def paste_rot(self, name, tile, cx, cy, angle):
        """Paste an L tile rotated by angle (deg) centred at cx,cy (max blend)."""
        self.ink(name)
        t = tile.rotate(angle, resample=Image.BICUBIC, expand=True)
        x0, y0 = int(cx - t.width / 2), int(cy - t.height / 2)
        base = self.layers[name]
        reg = base.crop((x0, y0, x0 + t.width, y0 + t.height))
        base.paste(Image.fromarray(np.maximum(np.asarray(reg), np.asarray(t))), (x0, y0))

    # ---------- text ----------
    def text(self, xy, s, fontname="cardo", size=40, ink="black", anchor="la", angle=0):
        f = tk.font(fontname, size)
        if angle == 0:
            self.ink(ink).text(xy, s, fill=255, font=f, anchor=anchor)
        else:
            l, t, r, b = f.getbbox(s)
            tile = Image.new("L", (int(r - l + size), int(size * 2)), 0)
            ImageDraw.Draw(tile).text((tile.width / 2, tile.height / 2), s, fill=255, font=f, anchor="mm")
            self.paste_rot(ink, tile, xy[0], xy[1], angle)

    def para(self, box, fontname="cardo", size=34, ink="black", gap=1.32, justify=True, real=None):
        """Fill a box with pseudo-Latin prose (or the words of `real`)."""
        x0, y0, x1, y1 = box
        f = tk.font(fontname, size)
        d = self.ink(ink)
        y = y0
        words = real.split() if real else None
        wi = 0
        while y + size <= y1:
            x = x0
            line = []
            while True:
                if words is not None:
                    if wi >= len(words):
                        break
                    wd = words[wi]
                else:
                    wd = word(self.rng) + self.rng.choice(["", "", "", ",", "."])
                wl = d.textlength(wd + " ", font=f)
                if x + wl > x1:
                    break
                line.append(wd)
                x += wl
                wi += 1
            d.text((x0 + self.rng.uniform(-2, 2), y + self.rng.uniform(-1.5, 1.5)), " ".join(line), fill=255, font=f)
            y += size * gap
            if words is not None and wi >= len(words):
                break
        return y

    def script(self, box, script, size=34, ink="black", gap=1.6, width=None):
        script.write(self.ink(ink), box, self.rng, size, width=width, line_gap=gap)

    def hand(self, xy, s, size=44, ink="black", angle=None):
        self.text(xy, s, "hand", size, ink, anchor="mm", angle=self.rng.uniform(-9, 9) if angle is None else angle)

    def initial(self, x, y, s, ch, ink="red"):
        d = self.ink(ink)
        d.rectangle((x, y, x + s, y + s), outline=255, width=max(2, s // 28))
        d.text((x + s / 2, y + s / 2), ch, fill=255, font=tk.font("gloock", s * 0.8), anchor="mm")
        r2 = random.Random(ord(ch))
        dd = self.ink(ink)
        for k in range(4):
            tk.draw_scroll(dd, x + s / 2, y + s / 2, k * math.pi / 2 + 0.7, s * 0.55, max(1.5, s / 60), r2, depth=1, side=1, leaf=False)

    # ---------- diagrams ----------
    def rule(self, x0, y0, x1, y1, w=3, ink="black"):
        self.ink(ink).line((x0, y0, x1, y1), fill=255, width=w)

    def frame(self, box, w=4, ink="black", double=True):
        d = self.ink(ink)
        d.rectangle(box, outline=255, width=w)
        if double:
            g = w * 3
            d.rectangle((box[0] + g, box[1] + g, box[2] - g, box[3] - g), outline=255, width=max(1, w // 2))

    def table(self, box, rows, cols, size=26, ink="black", header=None, fn=None):
        x0, y0, x1, y1 = box
        d = self.ink(ink)
        f = tk.font("cardo", size)
        rh, cw = (y1 - y0) / rows, (x1 - x0) / cols
        for r in range(rows + 1):
            d.line((x0, y0 + r * rh, x1, y0 + r * rh), fill=255, width=3 if r in (0, 1, rows) else 1)
        for c in range(cols + 1):
            d.line((x0 + c * cw, y0, x0 + c * cw, y1), fill=255, width=3 if c in (0, cols) else 1)
        for r in range(rows):
            for c in range(cols):
                if r == 0 and header:
                    s = header[c % len(header)]
                elif fn:
                    s = fn(r, c, self.rng)
                else:
                    s = str(self.rng.randint(1, 999))
                d.text((x0 + (c + 0.5) * cw, y0 + (r + 0.5) * rh), s, fill=255, font=f, anchor="mm")

    def die(self, x, y, s, n, ink="black"):
        d = self.ink(ink)
        d.rounded_rectangle((x, y, x + s, y + s), radius=s * 0.16, outline=255, width=max(2, int(s / 16)))
        pos = {1: [(1, 1)], 2: [(0, 0), (2, 2)], 3: [(0, 0), (1, 1), (2, 2)], 4: [(0, 0), (2, 0), (0, 2), (2, 2)],
               5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)], 6: [(0, 0), (2, 0), (0, 1), (2, 1), (0, 2), (2, 2)]}[n]
        r = s * 0.085
        for (i, j) in pos:
            cx, cy = x + s * (0.25 + 0.25 * i), y + s * (0.25 + 0.25 * j)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)

    def tetra(self, cx, cy, s, ink="black", w=4, hatch=True, label=None):
        """Wireframe tetrahedron (a d4)."""
        d = self.ink(ink)
        A = (cx, cy - s * 0.62); B = (cx - s * 0.55, cy + s * 0.38); C = (cx + s * 0.55, cy + s * 0.38); D = (cx + s * 0.12, cy + s * 0.08)
        for p, q in ((A, B), (B, C), (C, A)):
            d.line((*p, *q), fill=255, width=w)
        for p in (A, B, C):
            d.line((*p, *D), fill=255, width=max(1, w // 2))
        if hatch:
            for k in range(1, 7):
                t = k / 7
                p = (A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t)
                q = (A[0] + (D[0] - A[0]) * t, A[1] + (D[1] - A[1]) * t)
                d.line((*p, *q), fill=255, width=1)
        if label:
            d.text((D[0] + s * 0.18, D[1] + s * 0.16), label, fill=255, font=tk.font("cardo_b", s * 0.22), anchor="mm")

    def wheel(self, cx, cy, r, n, ink="black", labels=True):
        d = self.ink(ink)
        for rr, w in ((r, 4), (r * 0.78, 2), (r * 0.22, 3)):
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=255, width=w)
        f = tk.font("cardo", r * 0.11)
        for i in range(n):
            a = math.tau * i / n
            d.line((cx + math.cos(a) * r * 0.22, cy + math.sin(a) * r * 0.22, cx + math.cos(a) * r, cy + math.sin(a) * r), fill=255, width=2)
            if labels:
                am = a + math.pi / n
                d.text((cx + math.cos(am) * r * 0.89, cy + math.sin(am) * r * 0.89), str(self.rng.randint(0, 36)), fill=255, font=f, anchor="mm")
            if i % 2 == 0:
                am = a + math.pi / n
                pts = [(cx + math.cos(a) * r * 0.24, cy + math.sin(a) * r * 0.24), (cx + math.cos(a) * r * 0.76, cy + math.sin(a) * r * 0.76),
                       (cx + math.cos(a + math.tau / n) * r * 0.76, cy + math.sin(a + math.tau / n) * r * 0.76),
                       (cx + math.cos(a + math.tau / n) * r * 0.24, cy + math.sin(a + math.tau / n) * r * 0.24)]
                self.hatch_poly(pts, ink, step=max(5, int(r / 28)))

    def hatch_poly(self, pts, ink="black", step=8, angle=0.7):
        """Diagonal hatching clipped to a polygon."""
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        x0, y0, x1, y1 = int(min(xs)), int(min(ys)), int(max(xs)) + 1, int(max(ys)) + 1
        if x1 - x0 < 2 or y1 - y0 < 2:
            return
        tile = Image.new("L", (x1 - x0, y1 - y0), 0)
        td = ImageDraw.Draw(tile)
        L = (x1 - x0) + (y1 - y0)
        for k in range(-L, L, step):
            td.line((k, 0, k + (y1 - y0) / math.tan(angle), y1 - y0), fill=255, width=1)
        clip = Image.new("L", tile.size, 0)
        ImageDraw.Draw(clip).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
        tile = Image.fromarray(np.minimum(np.asarray(tile), np.asarray(clip)))
        self.ink(ink)
        base = self.layers[ink]
        reg = base.crop((x0, y0, x1, y1))
        base.paste(Image.fromarray(np.maximum(np.asarray(reg), np.asarray(tile))), (x0, y0))

    def suit(self, cx, cy, s, kind, ink="black"):
        ch = {"spade": "♠", "heart": "♥", "diamond": "♦", "club": "♣"}[kind]
        self.ink(ink).text((cx, cy), ch, fill=255, font=tk.font("dejavu", s), anchor="mm")

    def card(self, x, y, w, h, kind, rank, ink="black", suit_ink="red"):
        d = self.ink(ink)
        d.rounded_rectangle((x, y, x + w, y + h), radius=w * 0.1, outline=255, width=max(2, int(w / 40)))
        si = suit_ink if kind in ("heart", "diamond") else ink
        self.suit(x + w / 2, y + h / 2, w * 0.5, kind, si)
        self.ink(si).text((x + w * 0.14, y + h * 0.1), rank, fill=255, font=tk.font("cardo_b", w * 0.2), anchor="mm")

    def circle_magic(self, cx, cy, r, ink="black", script=None, n=None, w=4):
        d = self.ink(ink)
        rng = self.rng
        n = n or rng.choice([3, 5, 6, 7, 8])
        for rr, ww in ((r, w), (r * 0.9, max(1, w // 2)), (r * 0.72, w), (r * 0.3, max(1, w // 2))):
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=255, width=ww)
        skip = 2 if n in (5, 7, 8) else 1
        pts = [(cx + math.cos(-math.pi / 2 + math.tau * i * skip / n) * r * 0.72, cy + math.sin(-math.pi / 2 + math.tau * i * skip / n) * r * 0.72) for i in range(n + 1)]
        d.line(pts, fill=255, width=max(2, w // 2), joint="curve")
        if n == 6:
            pts2 = [(cx + math.cos(math.pi / 2 + math.tau * i * 2 / 6) * r * 0.72, cy + math.sin(math.pi / 2 + math.tau * i * 2 / 6) * r * 0.72) for i in range(4)]
            d.line(pts2, fill=255, width=max(2, w // 2))
        if script:
            m = int(math.tau * r * 0.81 / (r * 0.085))
            for i in range(m):
                a = math.tau * i / m
                gx, gy = cx + math.cos(a) * r * 0.81, cy + math.sin(a) * r * 0.81
                script.draw_glyph(d, rng.randrange(len(script.glyphs)), gx - r * 0.025, gy - r * 0.035, r * 0.05, r * 0.07, max(1.5, r / 110))

    def dome(self, cx, cy, r, ink="black", layers=3, w=4):
        """Forcefield dome diagram: nested arcs over a ground line with force arrows."""
        d = self.ink(ink)
        d.line((cx - r * 1.25, cy, cx + r * 1.25, cy), fill=255, width=w)
        for k in range(layers):
            rr = r * (1 - 0.2 * k)
            d.arc((cx - rr, cy - rr, cx + rr, cy + rr), 180, 360, fill=255, width=w if k == 0 else max(1, w // 2))
        for i in range(7):
            a = math.pi + math.pi * (i + 0.5) / 7
            x0, y0 = cx + math.cos(a) * r * 1.38, cy + math.sin(a) * r * 1.38
            x1, y1 = cx + math.cos(a) * r * 1.06, cy + math.sin(a) * r * 1.06
            self.arrow(x0, y0, x1, y1, ink, max(2, w // 2))
        # stick figure of the caster
        h = r * 0.34
        d.line((cx, cy, cx, cy - h * 0.6), fill=255, width=w)
        d.ellipse((cx - h * 0.13, cy - h * 0.9, cx + h * 0.13, cy - h * 0.64), outline=255, width=max(2, w // 2))
        d.line((cx - h * 0.3, cy - h * 0.62, cx + h * 0.3, cy - h * 0.62), fill=255, width=max(2, w // 2))
        d.line((cx - h * 0.3, cy - h * 0.62, cx - h * 0.42, cy - h * 0.95), fill=255, width=max(2, w // 2))
        d.line((cx + h * 0.3, cy - h * 0.62, cx + h * 0.42, cy - h * 0.95), fill=255, width=max(2, w // 2))

    def arrow(self, x0, y0, x1, y1, ink="black", w=3):
        d = self.ink(ink)
        d.line((x0, y0, x1, y1), fill=255, width=w)
        a = math.atan2(y1 - y0, x1 - x0)
        s = w * 5
        d.polygon([(x1, y1), (x1 - s * math.cos(a - 0.4), y1 - s * math.sin(a - 0.4)), (x1 - s * math.cos(a + 0.4), y1 - s * math.sin(a + 0.4))], fill=255)

    def hexgrid(self, box, s, ink="black", w=2, prob=1.0):
        x0, y0, x1, y1 = box
        d = self.ink(ink)
        dx, dy = s * 1.5, s * math.sqrt(3) / 2
        j = 0
        y = y0 + s
        while y < y1 - s:
            x = x0 + s + (0.75 * s * 2 if j % 2 else 0)
            while x < x1 - s:
                if self.rng.random() < prob:
                    pts = [(x + s * math.cos(math.tau * k / 6), y + s * math.sin(math.tau * k / 6)) for k in range(7)]
                    d.line(pts, fill=255, width=w)
                x += dx * 2
            y += dy
            j += 1

    def wave_rings(self, cx, cy, r, n=6, ink="black", w=2):
        d = self.ink(ink)
        for k in range(1, n + 1):
            rr = r * k / n
            for a0 in range(0, 360, 60):
                d.arc((cx - rr, cy - rr, cx + rr, cy + rr), a0 + 6 * k, a0 + 40 + 6 * k, fill=255, width=w)

    # ---------- creatures (naturalist plates) ----------
    def _poly(self, pts, ink, w=3, fill_ink=None, close=True):
        d = self.ink(ink)
        if fill_ink:
            self.ink(fill_ink).polygon(pts, fill=255)
        d.line(pts + (pts[:1] if close else []), fill=255, width=w, joint="curve")

    def fish(self, cx, cy, L, ink="black", wash="wash", kind=0):
        w = max(2, int(L / 110))
        H = L * (0.2 if kind == 0 else 0.3)
        top = [(cx - L / 2 + L * t, cy - H * math.sin(math.pi * t) ** (0.7 if kind == 0 else 0.55)) for t in np.linspace(0, 0.82, 24)]
        bot = [(cx - L / 2 + L * t, cy + H * 0.8 * math.sin(math.pi * t) ** 0.7) for t in np.linspace(0.82, 0, 24)]
        tail = [(cx + L * 0.32, cy - H * 0.05), (cx + L * 0.5, cy - H * 0.75), (cx + L * 0.43, cy), (cx + L * 0.5, cy + H * 0.75), (cx + L * 0.32, cy + H * 0.05)]
        self._poly(top + tail + bot, ink, w, wash)
        d = self.ink(ink)
        ex, ey = cx - L * 0.38, cy - H * 0.2
        d.ellipse((ex - L * 0.018, ey - L * 0.018, ex + L * 0.018, ey + L * 0.018), outline=255, width=w)
        d.ellipse((ex - L * 0.006, ey - L * 0.006, ex + L * 0.006, ey + L * 0.006), fill=255)
        d.arc((cx - L * 0.36, cy - H * 0.6, cx - L * 0.26, cy + H * 0.5), -70, 70, fill=255, width=w)
        self._poly([(cx - L * 0.05, cy - H * 0.92), (cx + L * 0.05, cy - H * 1.5), (cx + L * 0.18, cy - H * 0.62)], ink, w, None, False)
        self._poly([(cx - L * 0.02, cy + H * 0.75), (cx + L * 0.03, cy + H * 1.2), (cx + L * 0.1, cy + H * 0.65)], ink, w, None, False)
        self._poly([(cx - L * 0.22, cy + H * 0.1), (cx - L * 0.12, cy + H * 0.5), (cx - L * 0.14, cy + H * 0.05)], ink, w, None, True)
        for i in range(9):
            for j in range(3):
                sx, sy = cx - L * 0.2 + i * L * 0.052 + (j % 2) * L * 0.026, cy - H * 0.3 + j * H * 0.3
                d.arc((sx - L * 0.02, sy - L * 0.02, sx + L * 0.02, sy + L * 0.02), -70, 70, fill=255, width=1)

    def _union(self, polys, ink, wash, w):
        """Fill several overlapping polygons as one silhouette: single outer outline + wash fill."""
        from PIL import ImageFilter
        tmp = Image.new("L", (self.w, self.h), 0)
        td = ImageDraw.Draw(tmp)
        for pts in polys:
            td.polygon(pts, fill=255)
        k = max(3, (int(w) * 2) | 1)
        edge = Image.fromarray(np.clip(np.asarray(tmp.filter(ImageFilter.MaxFilter(k)), np.int16) - np.asarray(tmp.filter(ImageFilter.MinFilter(3)), np.int16), 0, 255).astype(np.uint8))
        for name, layer in ((ink, edge), (wash, tmp)):
            if name is None:
                continue
            self.ink(name)
            self.layers[name].paste(Image.fromarray(np.maximum(np.asarray(self.layers[name]), np.asarray(layer))))

    @staticmethod
    def _ell(cx, cy, a, b, ang=0.0, n=40):
        ca, sa = math.cos(ang), math.sin(ang)
        return [(cx + a * math.cos(t) * ca - b * math.sin(t) * sa, cy + a * math.cos(t) * sa + b * math.sin(t) * ca) for t in np.linspace(0, math.tau, n, endpoint=False)]

    def bird(self, cx, cy, S, ink="black", wash="wash"):
        """Perched raptor in profile, facing left."""
        w = max(2, int(S / 120))
        d = self.ink(ink)
        # tail
        tail = [(cx + S * 0.06, cy + S * 0.14), (cx + S * 0.2, cy + S * 0.44), (cx + S * 0.27, cy + S * 0.42), (cx + S * 0.2, cy + S * 0.1)]
        for k in range(1, 4):
            t = k / 4
            d.line((cx + S * (0.08 + 0.1 * t), cy + S * 0.15, cx + S * (0.2 + 0.07 * t), cy + S * 0.43), fill=255, width=1)
        hx, hy = cx - S * 0.115, cy - S * 0.285
        self._union([tail, self._ell(cx, cy, S * 0.25, S * 0.135, math.radians(62)), self._ell(hx, hy, S * 0.085, S * 0.075, 0.2),
                     [(hx - S * 0.03, hy + S * 0.05), (hx + S * 0.07, hy + S * 0.03), (cx + S * 0.02, cy - S * 0.15), (cx - S * 0.12, cy - S * 0.12)]], ink, wash, w)
        self._poly([(hx - S * 0.07, hy - S * 0.02), (hx - S * 0.135, hy + S * 0.0), (hx - S * 0.15, hy + S * 0.04), (hx - S * 0.125, hy + S * 0.07), (hx - S * 0.115, hy + S * 0.035),
                    (hx - S * 0.065, hy + S * 0.035)], ink, w, wash)                                # hooked beak
        d.ellipse((hx - S * 0.05, hy - S * 0.035, hx - S * 0.015, hy), outline=255, width=w)
        d.ellipse((hx - S * 0.04, hy - S * 0.026, hx - S * 0.026, hy - S * 0.012), fill=255)
        d.line((hx - S * 0.07, hy - S * 0.045, hx - S * 0.005, hy - S * 0.05), fill=255, width=w)   # brow
        wing = [(cx - S * 0.06, cy - S * 0.17), (cx + S * 0.07, cy - S * 0.16), (cx + S * 0.16, cy - S * 0.02), (cx + S * 0.2, cy + S * 0.16), (cx + S * 0.2, cy + S * 0.33),
                (cx + S * 0.12, cy + S * 0.2), (cx + S * 0.02, cy + S * 0.08), (cx - S * 0.05, cy - S * 0.04)]
        self._poly(wing, ink, w, wash)
        for row in range(4):                                                                       # feather rows
            for k in range(5 - row):
                fx = cx - S * 0.02 + S * 0.045 * k + row * S * 0.035
                fy = cy - S * 0.1 + row * S * 0.075 + k * S * 0.012
                d.arc((fx - S * 0.03, fy - S * 0.03, fx + S * 0.03, fy + S * 0.03), 20, 160, fill=255, width=1)
        for k in range(10):                                                                        # breast flecks
            bx = cx - S * (0.12 - 0.012 * (k % 3)); by = cy - S * 0.12 + k * S * 0.03
            d.line((bx, by, bx - S * 0.012, by + S * 0.022), fill=255, width=1)
        by = cy + S * 0.33
        d.line((cx - S * 0.36, by, cx + S * 0.36, by - S * 0.02), fill=255, width=w * 3)             # branch
        for lx in (-0.1, -0.02):
            d.line((cx + S * lx, cy + S * 0.2, cx + S * lx - S * 0.01, by - S * 0.01), fill=255, width=w * 2)
            for k in (-1, 0, 1):
                d.arc((cx + S * lx - S * 0.035 + k * S * 0.02, by - S * 0.02, cx + S * lx + S * 0.005 + k * S * 0.02, by + S * 0.035), 150, 330, fill=255, width=w)

    def beast(self, cx, cy, S, ink="black", wash="wash", antlers=True):
        """Stag in profile, facing left."""
        w = max(2, int(S / 120))

        def leg(x, hind):
            y0 = cy + S * 0.04
            if hind:
                return [(x - S * 0.04, y0), (x + S * 0.028, y0 + S * 0.2), (x + S * 0.004, y0 + S * 0.38), (x + S * 0.008, y0 + S * 0.42), (x + S * 0.04, y0 + S * 0.42), (x + S * 0.034, y0 + S * 0.38),
                        (x + S * 0.062, y0 + S * 0.19), (x + S * 0.045, y0)]
            return [(x - S * 0.03, y0), (x - S * 0.016, y0 + S * 0.2), (x - S * 0.02, y0 + S * 0.38), (x - S * 0.028, y0 + S * 0.42), (x + S * 0.006, y0 + S * 0.42), (x + S * 0.006, y0 + S * 0.38),
                    (x + S * 0.014, y0 + S * 0.2), (x + S * 0.03, y0)]
        hx, hy = cx - S * 0.43, cy - S * 0.335
        far = [leg(cx - S * 0.14, False), leg(cx + S * 0.21, True)]
        self._union(far, ink, wash, w)
        polys = [self._ell(cx, cy, S * 0.3, S * 0.125, -0.05), self._ell(cx - S * 0.2, cy - S * 0.01, S * 0.13, S * 0.14, 0.3),
                 leg(cx - S * 0.23, False), leg(cx + S * 0.13, True),
                 [(cx - S * 0.31, cy - S * 0.02), (cx - S * 0.43, cy - S * 0.3), (cx - S * 0.34, cy - S * 0.38), (cx - S * 0.25, cy - S * 0.3), (cx - S * 0.1, cy - S * 0.1)],
                 self._ell(hx, hy, S * 0.1, S * 0.045, 0.42),
                 [(hx + S * 0.05, hy - S * 0.015), (hx + S * 0.135, hy - S * 0.08), (hx + S * 0.1, hy + S * 0.025)],
                 [(cx + S * 0.27, cy - S * 0.07), (cx + S * 0.34, cy - S * 0.03), (cx + S * 0.32, cy + S * 0.04), (cx + S * 0.28, cy + S * 0.0)]]
        self._union(polys, ink, wash, w)
        d = self.ink(ink)
        d.ellipse((hx - S * 0.094, hy + S * 0.024, hx - S * 0.076, hy + S * 0.04), fill=255)           # nose
        d.ellipse((hx + S * 0.0, hy - S * 0.02, hx + S * 0.02, hy + S * 0.0), fill=255)                # eye
        d.arc((cx - S * 0.33, cy - S * 0.12, cx - S * 0.09, cy + S * 0.14), 280, 60, fill=255, width=max(1, w - 1))   # shoulder line
        d.arc((cx + S * 0.04, cy - S * 0.1, cx + S * 0.28, cy + S * 0.14), 120, 250, fill=255, width=max(1, w - 1))   # haunch line
        for k in range(10):
            fx = cx - S * 0.12 + (k % 5) * S * 0.07 + (k // 5) * S * 0.03
            fy = cy - S * 0.03 + (k // 5) * S * 0.06
            d.line((fx, fy, fx + S * 0.012, fy + S * 0.03), fill=255, width=1)
        if antlers:
            for sgn in (0, 1):
                bx, by = hx + S * (0.045 + 0.022 * sgn), hy - S * 0.04
                pts, _ = tk.clothoid(bx, by, -math.pi / 2 + 0.75 - 0.12 * sgn, S * 0.3, -1.2 / S, -4.0 / S, step=2.0)
                n = len(pts)
                tk.stroke_poly(d, pts, [max(2, w * 2.2 * (1 - 0.55 * i / n)) for i in range(n)])
                for t, l in ((0.12, 0.08), (0.38, 0.1), (0.62, 0.085), (0.84, 0.06)):
                    px, py = pts[int(t * (n - 1))]
                    a_ = -math.pi / 2 - 0.35 - 0.1 * sgn
                    tp = [(px + math.cos(a_) * S * l * i / 12 + math.sin(i / 12 * 1.6) * S * 0.012, py + math.sin(a_) * S * l * i / 12) for i in range(13)]
                    tk.stroke_poly(d, tp, [max(1.5, w * 1.7 * (1 - 0.7 * i / 13)) for i in range(13)])

    def octopus(self, cx, cy, S, ink="black", wash="wash"):
        w = max(2, int(S / 110))
        d = self.ink(ink)
        mant = [(cx + S * 0.17 * math.cos(t), cy - S * 0.2 + S * 0.24 * math.sin(t) * (1.0 if math.sin(t) < 0 else 0.6)) for t in np.linspace(0, math.tau, 40)]
        self._poly(mant, ink, w, wash)
        for ex in (-0.07, 0.07):
            d.ellipse((cx + S * ex - S * 0.025, cy - S * 0.12, cx + S * ex + S * 0.025, cy - S * 0.07), outline=255, width=w)
            d.line((cx + S * ex - S * 0.015, cy - S * 0.095, cx + S * ex + S * 0.015, cy - S * 0.095), fill=255, width=w)
        r2 = random.Random(int(cx + cy))
        for k in range(8):
            a = math.pi * 0.08 + math.pi * 0.84 * k / 7
            side = 1 if k < 4 else -1
            pts, _ = tk.clothoid(cx + math.cos(a) * S * 0.12 * 1.0, cy - S * 0.06, a if True else 0, S * r2.uniform(0.42, 0.55), side * 1.0 / S, side * r2.uniform(14, 22) / S, step=2.0)
            n = len(pts)
            tk.stroke_poly(d, pts, [max(1.5, S * 0.045 * (1 - i / n) ** 0.8) for i in range(n)])
            wd = self.ink(wash)

    def serpent(self, cx, cy, L, ink="black", wash="wash"):
        d = self.ink(ink)
        w = max(2, int(L / 130))
        pts = [(cx - L / 2 + L * t, cy + L * 0.09 * math.sin(t * math.tau * 1.6) * (1 - 0.3 * t)) for t in np.linspace(0, 1, 120)]
        n = len(pts)
        widths = [L * 0.045 * math.sin(math.pi * min(1, (i / n) * 1.15 + 0.12)) ** 0.6 + 2 for i in range(n)]
        tk.stroke_poly(self.ink(wash), pts, widths)
        up = [(x, y - wd / 2) for (x, y), wd in zip(pts, widths)]
        dn = [(x, y + wd / 2) for (x, y), wd in zip(pts, widths)]
        d.line(up, fill=255, width=w, joint="curve")
        d.line(dn, fill=255, width=w, joint="curve")
        hx, hy = pts[0]
        d.ellipse((hx - L * 0.035, hy - L * 0.028, hx + L * 0.03, hy + L * 0.028), outline=255, width=w)
        d.ellipse((hx - L * 0.012, hy - L * 0.014, hx - L * 0.002, hy - L * 0.004), fill=255)
        d.line((hx - L * 0.035, hy, hx - L * 0.07, hy - L * 0.012), fill=255, width=w)
        d.line((hx - L * 0.035, hy, hx - L * 0.07, hy + L * 0.012), fill=255, width=w)
        for i in range(6, n - 4, 5):
            (x, y), wd = pts[i], widths[i]
            d.arc((x - wd * 0.4, y - wd / 2, x + wd * 0.4, y + wd / 2), 270, 90, fill=255, width=1)

    def moth(self, cx, cy, S, ink="black", wash="wash"):
        w = max(2, int(S / 110))
        d = self.ink(ink)
        for sgn in (-1, 1):
            up = [(cx + sgn * S * x, cy + S * y) for x, y in ((0.02, -0.05), (0.2, -0.36), (0.46, -0.4), (0.5, -0.2), (0.38, -0.02), (0.03, 0.02))]
            lo = [(cx + sgn * S * x, cy + S * y) for x, y in ((0.03, 0.02), (0.36, 0.02), (0.4, 0.2), (0.26, 0.36), (0.1, 0.3), (0.02, 0.12))]
            self._poly(up, ink, w, wash)
            self._poly(lo, ink, w, wash)
            ex, ey = cx + sgn * S * 0.32, cy - S * 0.24
            for rr in (0.07, 0.04, 0.015):
                d.ellipse((ex - S * rr, ey - S * rr, ex + S * rr, ey + S * rr), outline=255, width=w)
            for k in range(5):
                t = k / 4
                d.line((cx + sgn * S * 0.03, cy - S * 0.02, cx + sgn * S * (0.2 + 0.3 * t), cy - S * (0.36 - 0.3 * t)), fill=255, width=1)
            d.line((cx + sgn * S * 0.01, cy - S * 0.14, cx + sgn * S * 0.1, cy - S * 0.34), fill=255, width=w)
        d.ellipse((cx - S * 0.03, cy - S * 0.14, cx + S * 0.03, cy + S * 0.2), fill=255)

    def jelly(self, cx, cy, S, ink="black", wash="wash"):
        w = max(2, int(S / 110))
        d = self.ink(ink)
        bell = [(cx + S * 0.25 * math.cos(t), cy - S * 0.22 * math.sin(t)) for t in np.linspace(0, math.pi, 30)]
        scal = [(cx - S * 0.25 + S * 0.5 * t, cy + S * 0.03 * abs(math.sin(t * math.pi * 6))) for t in np.linspace(1, 0, 40)]
        self._poly(bell + scal[::-1][::-1], ink, w, wash)
        r2 = random.Random(int(cx * 3 + cy))
        for k in range(9):
            x0 = cx - S * 0.21 + S * 0.42 * k / 8
            pts = [(x0 + S * 0.02 * math.sin(t * 9 + k), cy + S * 0.02 + S * (0.35 + 0.12 * r2.random()) * t) for t in np.linspace(0, 1, 30)]
            d.line(pts, fill=255, width=max(1, w - 1), joint="curve")
        for k in range(1, 5):
            d.arc((cx - S * 0.25 * k / 5, cy - S * 0.2, cx + S * 0.25 * k / 5, cy + S * 0.1), 180, 360, fill=255, width=1)

    # ---------- composite ----------
    def compose(self, albedo, inks, seed=0, fade=0.25):
        """inks: {layer: (rgb, opacity)}. Returns new albedo. Ink is unevenly faded."""
        h, w = albedo.shape[:2]
        out = albedo.copy()
        var = tk.fbm((h, w), 6, 1.5, seed + 3)
        fine = tk.fbm((h, w), 60, 0.6, seed + 4)
        total = np.zeros((h, w), np.float32)
        for name, (rgb, op) in inks.items():
            if name not in self.layers:
                continue
            m = tk.blur(self.mask(name), 0.6, wrap=False)
            m = m * op * (1 - fade * var) * (0.82 + 0.18 * fine)
            out = out * (1 - m[..., None]) + tk.col(rgb) * m[..., None]
            total = np.maximum(total, m)
        return np.clip(out, 0, 1), total


def blots(shape, seed, n=5, size=0.05):
    """Ink blot / splash mask."""
    h, w = shape
    rng = random.Random(seed)
    m = np.zeros((h, w), np.float32)
    im = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(im)
    for _ in range(n):
        cx, cy = rng.uniform(0.1, 0.9) * w, rng.uniform(0.1, 0.9) * h
        r = rng.uniform(0.3, 1.0) * size * min(w, h)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        for k in range(rng.randint(5, 14)):
            a = rng.uniform(0, math.tau)
            dist = r * rng.uniform(1.1, 3.0)
            rr = r * rng.uniform(0.05, 0.25)
            d.ellipse((cx + math.cos(a) * dist - rr, cy + math.sin(a) * dist - rr, cx + math.cos(a) * dist + rr, cy + math.sin(a) * dist + rr), fill=255)
            if rng.random() < 0.4:
                d.line((cx, cy, cx + math.cos(a) * dist, cy + math.sin(a) * dist), fill=255, width=max(1, int(rr * 0.6)))
    m = tk.mask_arr(im)
    n_ = tk.fbm(shape, 20, 1.2, seed + 1)
    m = tk.smoothstep(0.35, 0.6, tk.blur(m, min(w, h) * 0.004, wrap=False) + (n_ - 0.5) * 0.35)
    return m
