#!/usr/bin/env python3
"""Generate the fish item icons (pixel art, default 32x32) from fish.yml.

Everything that describes a fish or where it goes lives in the YAML config: output
namespace and folders, sprite size, body templates (shape numbers), colour palettes,
patterns, rarity overlays and the species list. This script only knows how to draw.

    python3 tools/generate/fishing/fish_sprites.py                    # writes the pack
    python3 tools/generate/fishing/fish_sprites.py --sheet ignored/fish_sheet.png
    python3 tools/generate/fishing/fish_sprites.py --config other.yml --only atlantic_cod

Output per fish (paths from config `output`):
    assets/<ns>/textures/<texture_dir>/<id>.png
    assets/<ns>/models/<model_dir>/<id>.json      (item/generated, layer0 = the texture)
    assets/<ns>/items/<item_dir>/<id>.json         (item definition -> the model)

Drawing model (numbers from the template, which the script scales uniformly so the fish fills the
canvas: `fit_length` / `fit_height`, default size - 3, per-species `scale`):
    The fish lies along x, head toward `facing` (left|right). t runs from 0 at the tail joint to 1
    at the nose. Body half height h(t) is a superellipse half on each side of `peak`; `snout` adds a
    bill / gar snout / hammer ahead of the nose. Colour comes from a 6-tone ramp per colour
    (outline, deep shadow, shadow, base, light, highlight; cool shadows, warm lights): dark dorsal
    band, ordered-dither countershading to the belly colour, rim light along the back, shaded
    underside, flank shimmer. Patterns (bars, bands, spots, mottled noise, dots, stripes ...) pick
    the colour and take the same lighting. Fins are translucent with alternating ray columns;
    the tail (fork | round | square | lunate, `lower_len` for shark tails) fans out in rays; pectoral
    and pelvic fins, gill slits, mouth/teeth, barbels, finlets, spines, angler lure and 2-4 px eyes
    (iris crescent, pupil, glint) are drawn on top, then a selective outline. Rays (`kind: ray`,
    top view) and the seahorse (`kind: path`, chain of discs) have their own drawers. Rarity
    overlays add 1 px sparkles in empty space.
Output is deterministic (seeded per fish id).
"""

from __future__ import annotations

import argparse
import copy
import json
import math
import sys
import zlib
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[2]


# ----------------------------------------------------------------------------- helpers

def rgb(c):
    c = str(c).lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def shade(c, f):
    """f > 0 lightens toward white, f < 0 darkens toward black."""
    if f >= 0:
        return tuple(round(v + (255 - v) * f) for v in c)
    return tuple(round(v * (1 + f)) for v in c)


def mix(a, b, x):
    return tuple(round(a[i] + (b[i] - a[i]) * x) for i in range(3))


def hash01(seed, *vals):
    h = zlib.crc32(("%s|" % seed + "|".join(str(v) for v in vals)).encode())
    return (h & 0xFFFFFF) / float(1 << 24)


def deep_merge(base, over):
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


# ----------------------------------------------------------------------------- tone ramp

LEVELS = {-3: -0.66, -2: -0.48, -1: -0.26, 0: 0.0, 1: 0.14, 2: 0.34}
BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def bayer(x, y):
    return (BAYER[y & 3][x & 3] + 0.5) / 16.0


class Ramp:
    """5-6 tone ramp of one colour: dark outline (-3), deep shadow (-2), shadow (-1), base (0),
    light (1), highlight (2). Shadows drift toward a cool tint, highlights toward a warm one."""

    def __init__(self, style):
        self.cool = rgb(style.get("shadow_tint", "#3a2a62"))
        self.warm = rgb(style.get("light_tint", "#fff3d0"))

    def __call__(self, c, lvl):
        lvl = max(-3, min(2, int(lvl)))
        c = shade(c, LEVELS[lvl])
        if lvl < 0:
            return mix(c, self.cool, 0.09 + 0.04 * (-lvl))
        if lvl > 0:
            return mix(c, self.warm, 0.07 * lvl)
        return c


def smooth(x):
    return x * x * (3 - 2 * x)


def vnoise(seed, x, y, cell, salt=0):
    gx, gy = x / cell, y / cell
    x0, y0 = math.floor(gx), math.floor(gy)
    fx, fy = smooth(gx - x0), smooth(gy - y0)
    v = [[hash01(seed, "vn", salt, x0 + i, y0 + j) for i in (0, 1)] for j in (0, 1)]
    top = v[0][0] + (v[0][1] - v[0][0]) * fx
    bot = v[1][0] + (v[1][1] - v[1][0]) * fx
    return top + (bot - top) * fy


def bresenham(x0, y0, x1, y1):
    pts = []
    dx, dy = abs(x1 - x0), -abs(y1 - y0)
    sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
    err = dx + dy
    while True:
        pts.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x0 += sx
        if e2 <= dx:
            err += dx
            y0 += sy
    return pts


# ----------------------------------------------------------------------------- scaling

def scale_tpl(tpl, k):
    """Scale every length of a template by k (sprite pixels)."""
    t = copy.deepcopy(tpl)
    for key in ("length", "height", "stalk", "wave_amp"):
        if key in t.get("body", {}):
            t["body"][key] = float(t["body"][key]) * k
    for sect, keys in (("filament", ("length",)), ("tail", ("length", "spread")), ("snout", ("length", "thick", "dy")),
                       ("spines", ("height",)), ("lure", ("height", "length")), ("barbels", ("length",)),
                       ("pectoral", ("length",)), ("pelvic", ("length",)),
                       ("ray", ("half_width", "half_length", "tail", "head_len", "eye_dx"))):
        if t.get(sect):
            for key in keys:
                if key in t[sect]:
                    t[sect][key] = float(t[sect][key]) * k
    for name, fin in (t.get("fins") or {}).items():
        if fin and "height" in fin:
            fin["height"] = float(fin["height"]) * k
    return t


def extents(tpl):
    """(total length, extent above centre, extent below centre) at scale 1."""
    b = tpl["body"]
    L, H, wave = float(b["length"]), float(b["height"]), float(b.get("wave_amp", 0))
    sn_ = tpl.get("snout") or {}
    S = float(sn_.get("length", 0)) * float(sn_.get("fit_weight", 1.0)) + float((tpl.get("barbels") or {}).get("length", 0)) * 0.7
    tail = tpl.get("tail") or {"type": "none"}
    T = float(tail.get("length", 0)) if tail.get("type", "none") != "none" else 0.0
    fins = tpl.get("fins") or {}
    up = max([float(fins[k]["height"]) for k in ("dorsal", "dorsal2") if fins.get(k) and "start" in fins[k]] + [0.0])
    dn = max([float(fins[k]["height"]) for k in ("anal", "ventral") if fins.get(k) and "start" in fins[k]] + [0.0])
    if tpl.get("spines"):
        up = max(up, float(tpl["spines"]["height"]))
    if tpl.get("lure"):
        up = max(up, float(tpl["lure"]["height"]) + 1)
    above, below = H + up + wave, H + dn + wave
    if T:
        spread, bias = float(tail.get("spread", H)), float(tail.get("upper_bias", 0.0))
        above = max(above, spread * (1 + bias) + wave)
        below = max(below, spread * (1 - bias) + wave)
    return S + L + T, above, below


def fit_template(tpl, size, style, fish):
    """Scale the template so the fish fills the canvas; fixes center_y so margins are equal."""
    tpl = copy.deepcopy(tpl)
    b = tpl["body"]
    b.setdefault("stalk", 1.0)
    total, above, below = extents(tpl)
    fit_len = float(fish.get("fit_length", tpl.get("fit_length", style.get("fit_length", size - 3))))
    fit_h = float(fish.get("fit_height", tpl.get("fit_height", style.get("fit_height", size - 3))))
    k = min(fit_len / total, fit_h / (above + below))
    k *= float(fish.get("scale", 1.0))
    tpl = scale_tpl(tpl, k)
    if "center_y" not in tpl["body"]:
        tpl["body"]["center_y"] = (size - (above + below) * k) / 2 + above * k
    tpl["_k"] = k
    return tpl


# ----------------------------------------------------------------------------- shape

class Shape:
    """Evaluates one (already scaled) template for one canvas size."""

    def __init__(self, tpl, size):
        self.size = size
        self.tpl = tpl
        b = tpl["body"]
        self.L = float(b["length"])
        self.H = float(b["height"])
        self.peak = float(b.get("peak", 0.6))
        self.front = float(b.get("front_exp", 2.0))
        self.back = float(b.get("back_exp", 1.6))
        self.stalk = float(b.get("stalk", 1.0))
        self.wave_amp = float(b.get("wave_amp", 0.0))
        self.wave_freq = float(b.get("wave_freq", 1.0))
        self.cy = float(b.get("center_y", size / 2))
        sn = tpl.get("snout") or {}
        self.S = float(sn.get("length", 0))
        self.sn_thick = float(sn.get("thick", 0.8))
        self.sn_dy = float(sn.get("dy", 0.0))
        self.sn_taper = float(sn.get("taper", 0.25))
        self.sn_join = float(sn.get("join", 1.0))
        self.B = float((tpl.get("barbels") or {}).get("length", 0)) * 0.7
        self.tail = tpl.get("tail") or {"type": "none"}
        self.T = float(self.tail.get("length", 0)) if self.tail.get("type", "none") != "none" else 0.0
        total = self.B + self.S + self.L + self.T
        self.start_x = max(0.5, (size - total) / 2 + float(b.get("offset_x", 0.0)))
        self.nose_x = self.start_x + self.B + self.S
        self.joint_x = self.nose_x + self.L

    def t_of(self, x):
        return 1.0 - (x - self.nose_x) / self.L

    def half(self, t):
        if t > 1:
            if self.S <= 0:
                return -1.0
            u = (t - 1) / (self.S / self.L)
            if u > 1:
                return -1.0
            return max(0.5, self.sn_thick * (1 - self.sn_taper * u))
        if t < 0:
            return -1.0
        p = self.peak
        if t >= p:
            u = (t - p) / max(1e-6, 1 - p)
            hb = self.H * max(0.0, 1 - abs(u) ** self.front) ** 0.5
            if self.S > 0 and t >= 1 - self.sn_join * (1 - p):
                hb = max(hb, self.sn_thick)
            return hb
        u = (p - t) / max(1e-6, p)
        s = max(0.0, 1 - abs(u) ** self.back) ** 0.5
        return self.stalk + (self.H - self.stalk) * s

    def center(self, t):
        if t > 1:
            return self.center(1.0) + self.sn_dy
        if not self.wave_amp:
            return self.cy
        return self.cy + self.wave_amp * math.sin(2 * math.pi * self.wave_freq * t)

    def tail_hit(self, x, y):
        """(inside, s, r) for the tail fin; s in (0, 1] along the tail, r in [-1, 1] across."""
        if self.T <= 0:
            return False, 0.0, 0.0
        s = (x - self.joint_x) / self.T
        if s <= 0 or s > 1:
            return False, s, 0.0
        tl = self.tail
        typ = tl.get("type", "fork")
        spread = float(tl.get("spread", self.H))
        bias = float(tl.get("upper_bias", 0.0))
        dy = y - self.center(0.0)
        lim = spread * (1 + bias) if dy < 0 else spread * (1 - bias)
        lim = max(lim, self.stalk + 0.5)
        outer = self.stalk + (lim - self.stalk) * s
        r = dy / max(1e-6, outer)
        if dy > 0 and s > float(tl.get("lower_len", 1.0)):
            return False, s, r
        if typ == "round":
            outer = self.stalk + (lim - self.stalk) * math.sin(math.pi / 2 * min(1.0, s * 1.5))
            cap = 1 - 0.5 * (dy / max(1e-6, lim)) ** 2
            return abs(dy) <= outer and s <= cap, s, dy / max(1e-6, outer)
        if abs(dy) > outer:
            return False, s, r
        if typ == "square":
            return True, s, r
        depth = float(tl.get("notch", 0.5))
        if typ == "lunate":
            inner = 1 - depth * (1 - (dy / lim) ** 2)
            return s <= inner, s, r
        start = 1 - depth
        if s > start:
            notch = (s - start) / max(1e-6, depth) * outer * float(tl.get("notch_width", 0.85))
            if abs(dy) < notch:
                return False, s, r
        return True, s, r

    def fin_hit(self, fin, t, dy, h, below):
        """(hit, d, span) for a vertical fin: d = px above the body edge, span = its tallest d."""
        if fin is None or "start" not in fin:
            return False, 0, 0
        a, b = float(fin["start"]), float(fin["end"])
        if not a <= t <= b:
            return False, 0, 0
        f = (t - a) / max(1e-6, b - a)          # 0 toward the tail, 1 toward the head
        prof = fin.get("profile", "front")
        if prof == "front":
            k = f ** 0.6
        elif prof == "back":
            k = (1 - f) ** 0.6
        elif prof == "flat":
            k = 1.0 if 0.06 < f < 0.94 else 0.55
        elif prof == "sail":
            k = (0.35 + 0.65 * f) * min(1.0, (1 - f) / 0.12) ** 0.7
        else:                                     # "mid"
            k = math.sin(math.pi * f) ** 0.8
        span = float(fin["height"]) * k
        d = (dy if below else -dy) - h
        return 0 < d <= span + 1e-6, d, span


# ----------------------------------------------------------------------------- patterns

def pcolor(pat, cols, key="color"):
    v = pat.get(key, "accent")
    return cols[v] if v in cols else rgb(v)


def pattern_color(pat, x, y, t, dy, h, shape, seed, cols):
    """Colour override of one pattern at a body pixel, or None."""
    typ = pat["type"]
    col = pcolor(pat, cols)
    n = dy / max(1e-6, h)                       # -1 top .. +1 belly edge
    hh = max(h, 0.5)
    if typ in ("stripes", "lateral"):           # horizontal bands at fractions of h
        w = max(float(pat.get("width", 0.22)), 0.55 / hh)
        rows = pat["rows"] if typ == "stripes" else [pat.get("row", 0.0)]
        if typ == "lateral" and t >= float(pat.get("t_max", 0.85)):
            return None
        if not float(pat.get("t_min", 0)) <= t <= float(pat.get("t_max", 1.0)):
            return None
        return col if any(abs(n - float(r)) <= w for r in rows) else None
    if typ == "bars":                           # vertical bands every `period` px
        period = float(pat.get("period", 4))
        width = float(pat.get("width", 1.5))
        lo, hi = float(pat.get("t_min", 0.15)), float(pat.get("t_max", 0.85))
        if not lo <= t <= hi:
            return None
        if n > float(pat.get("max_n", 0.6)) or n < float(pat.get("min_n", -1.5)):
            return None
        pos = (x - shape.nose_x) + float(pat.get("slant", 0.0)) * n \
            + float(pat.get("wave", 0.0)) * math.sin(y * float(pat.get("wave_freq", 1.4)))
        return col if pos % period < width else None
    if typ == "spots":
        dens = float(pat.get("density", 0.15))
        if n < float(pat.get("min_n", -1.5)) or n > float(pat.get("max_n", 0.5)):
            return None
        if not float(pat.get("t_min", 0)) <= t <= float(pat.get("t_max", 1)):
            return None
        cell = int(pat.get("cell", 3))
        size = int(pat.get("size", 1))
        cx, cy = (x // cell), (y // cell)
        salt = pat.get("salt", 0)
        if hash01(seed, "sp", salt, cx, cy) >= min(1.0, dens * cell * cell):
            return None
        sx = cx * cell + int(hash01(seed, "spx", salt, cx, cy) * max(1, cell - size + 1))
        sy = cy * cell + int(hash01(seed, "spy", salt, cx, cy) * max(1, cell - size + 1))
        return col if sx <= x < sx + size and sy <= y < sy + size else None
    if typ == "saddles":
        period = float(pat.get("period", 6))
        width = float(pat.get("width", 3))
        if n > float(pat.get("max_n", -0.1)):
            return None
        return col if (x - shape.nose_x + float(pat.get("phase", 0))) % period < width else None
    if typ == "eyespot":                        # a ring near the tail
        cx = shape.nose_x + shape.L * (1 - float(pat.get("t", 0.15)))
        cyy = shape.center(float(pat.get("t", 0.15))) + float(pat.get("dy", -0.5))
        r = math.hypot(x + 0.5 - cx, y + 0.5 - cyy)
        rad = float(pat.get("radius", 1.8))
        if r <= rad * 0.5:
            return cols.get("eye", (16, 16, 16))
        return col if r <= rad else None
    if typ == "mottled":
        dens = float(pat.get("density", 0.35))
        cell = float(pat.get("cell", 3))
        return col if vnoise(seed, x, y, cell, pat.get("salt", 0)) > 1 - dens else None
    if typ == "patch":                          # a coloured region by t and n ranges
        if float(pat["t_min"]) <= t <= float(pat["t_max"]) and float(pat.get("n_min", -1.5)) <= n <= float(pat.get("n_max", 1.5)):
            return col
        return None
    if typ == "band":                           # a vertical band, optionally curved and edged
        curve = float(pat.get("curve", 0.0))
        xp = x + 0.5 - curve * n * n
        x0 = shape.nose_x + shape.L * (1 - float(pat["t_max"]))
        x1 = shape.nose_x + shape.L * (1 - float(pat["t_min"]))
        if n > float(pat.get("max_n", 1.5)) or n < float(pat.get("min_n", -1.5)):
            return None
        if not x0 <= xp <= x1:
            return None
        ew = float(pat.get("edge_width", 1.0))
        if pat.get("edge") and (xp < x0 + ew or xp > x1 - ew):
            return pcolor(pat, cols, "edge")
        return col
    if typ == "dots":                           # evenly spaced dots on given rows (scutes, photophores)
        sp = float(pat.get("spacing", 3))
        if not float(pat.get("t_min", 0)) <= t <= float(pat.get("t_max", 1)):
            return None
        for i, r in enumerate(pat["rows"]):
            if abs(n - float(r)) <= max(0.5 / hh, 0.18) and (x - shape.nose_x + i * 1.5) % sp < 1:
                return col
        return None
    raise ValueError(f"unknown pattern type {typ!r}")


def patterns_of(fish):
    pats = fish.get("pattern") or []
    return [pats] if isinstance(pats, dict) else pats


def make_cols(fish, style):
    cols = {k: rgb(v) for k, v in fish["colors"].items()}
    cols.setdefault("belly", shade(cols["back"], 0.45))
    cols.setdefault("fin", shade(cols["back"], -0.1))
    cols.setdefault("accent", shade(cols["back"], -0.4))
    cols.setdefault("eye", rgb(style["eye"]))
    cols.setdefault("iris", shade(cols["eye"], 0.0) if "eye" in fish["colors"] else rgb(style.get("iris", "#d6c98e")))
    return cols


# ----------------------------------------------------------------------------- drawing

class Canvas:
    def __init__(self, size):
        self.size = size
        self.px = {}      # (x, y) -> (r, g, b, a)
        self.kind = {}    # (x, y) -> body | fin | detail

    def put(self, x, y, col, a=255, kind="detail"):
        if 0 <= x < self.size and 0 <= y < self.size:
            self.px[(x, y)] = (*col[:3], a)
            self.kind[(x, y)] = kind

    def has(self, x, y):
        return (x, y) in self.px

    def image(self):
        img = Image.new("RGBA", (self.size, self.size), (0, 0, 0, 0))
        p = img.load()
        for (x, y), c in self.px.items():
            p[x, y] = c
        return img


def outline(cv, style, ramp, fin_edge=None):
    """Selective outline: empty pixels next to the sprite take a darkened neighbour colour."""
    size = cv.size
    adds = {}
    for y in range(size):
        for x in range(size):
            if (x, y) in cv.px:
                continue
            best = None
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                q = (x + dx, y + dy)
                if q in cv.px and (best is None or cv.px[q][3] > cv.px[best][3]):
                    best = q
            if best is None:
                continue
            c = cv.px[best]
            base = c[:3]
            if cv.kind[best] == "fin" and fin_edge is not None:
                col = fin_edge
            else:
                col = ramp(base, -3)
            adds[(x, y)] = (*col, 255 if c[3] > 240 or cv.kind[best] != "fin" else 225)
    for q, c in adds.items():
        cv.px[q] = c
        cv.kind[q] = "line"


def sparkle(cv, fish, cfg, seed):
    size = cv.size
    rar = cfg["rarities"].get(fish.get("rarity"), {})
    sp = int(rar.get("sparkles", 0))
    if not sp:
        return
    sc = rgb(rar.get("sparkle_color", "#ffffff"))
    placed, tries = 0, 0
    while placed < sp and tries < 600:
        tries += 1
        x = int(hash01(seed, "spk", tries, 0) * size)
        y = int(hash01(seed, "spk", tries, 1) * size)
        if any((x + a, y + b) in cv.px for a in (-1, 0, 1) for b in (-1, 0, 1)):
            continue
        if not any((x + a, y + b) in cv.px for a in (-4, 0, 4) for b in (-4, 0, 4)):
            continue
        if any((x + a, y + b) in cv.px and cv.kind[(x + a, y + b)] == "spark" for a in range(-6, 7) for b in range(-6, 7)):
            continue
        cv.put(x, y, sc, 255, "spark")
        placed += 1


def draw_eye(cv, ramp, cols, ex, ey, es):
    """ex, ey = top-left of the eye box of size es. Never an X: a lit iris crescent, a dark
    pupil and a 1 px highlight, so the fish looks alive."""
    eye, iris = cols["eye"], cols["iris"]
    glint = (252, 252, 250)
    pupil = (8, 8, 12)
    ring = ramp(eye, 0)
    if es <= 1:
        cv.put(ex, ey, pupil)
    elif es == 2:
        cv.put(ex, ey, ring)
        cv.put(ex + 1, ey, pupil)
        cv.put(ex, ey + 1, pupil)
        cv.put(ex + 1, ey + 1, pupil)
        cv.put(ex, ey, glint)
        cv.put(ex + 1, ey, ring)
    elif es == 3:
        rows = ("IID", "IPD", "DDD")
        for j, r in enumerate(rows):
            for i, c in enumerate(r):
                cv.put(ex + i, ey + j, {"I": iris, "P": pupil, "D": ring}[c])
        cv.put(ex, ey, glint)
    else:
        rows = (".II.", "IWPI", "IPPI", ".II.")
        for j, r in enumerate(rows):
            for i, c in enumerate(r):
                if c != ".":
                    cv.put(ex + i, ey + j, {"I": iris, "P": pupil, "W": glint}[c])


def draw_fish(fish, cfg):
    size = int(cfg["output"]["sprite_size"])
    style = cfg["style"]
    tpl = deep_merge(cfg["templates"][fish["template"]], fish.get("shape", {}))
    tpl = fit_template(tpl, size, style, fish)
    ramp = Ramp(style)
    cols = make_cols(fish, style)
    seed = fish["id"]
    sh = Shape(tpl, size)
    fins = tpl.get("fins") or {}
    belly_line = float(tpl.get("belly_line", style["belly_line"]))
    blend = float(tpl.get("belly_blend", style.get("belly_blend", 0.3)))
    flank_dither = float(tpl.get("scale_dither", style.get("scale_dither", 0.0)))
    pats = patterns_of(fish)
    cv = Canvas(size)

    # ---- body: mask, then base colour + tone level per pixel
    body = {}
    for y in range(size):
        for x in range(size):
            t = sh.t_of(x + 0.5)
            h = sh.half(t)
            dy = y + 0.5 - (sh.center(t) if h >= 0 else sh.center(0.0))
            if h >= 0 and abs(dy) <= h:
                body[(x, y)] = (t, dy, h)
    for (x, y), (t, dy, h) in body.items():
        n = dy / max(1e-6, h)
        w = max(0.0, min(1.0, (n - belly_line) / blend))
        base = cols["belly"] if w > bayer(x, y) and w > 0 else cols["back"]
        patterned = False
        for p in pats:
            pc = pattern_color(p, x, y, t, dy, h, sh, seed, cols)
            if pc is not None:
                base, patterned = pc, True
        # lighting: dark dorsal band, lit flank, shaded underside
        if n < -0.5:
            v = -1.0 + (n + 1) / 0.5 * 0.8
        elif n < 0.35:
            v = -0.2 + (n + 0.5) / 0.85 * 0.55
        else:
            v = 0.35 - (n - 0.35) / 0.65 * 1.1
        if flank_dither and -0.45 < n < 0.4:
            v += ((x + y) % 2 - 0.5) * flank_dither
        lvl = math.floor(v + 0.5 + (bayer(x, y) - 0.5) * 0.4)
        up, dn = (x, y - 1) in body, (x, y + 1) in body
        if not up:
            lvl = max(lvl, 0) + 2
        elif (x - 1, y) not in body and (x - 1, y - 1) not in body:
            lvl = max(lvl, 0) + 1
        if not dn:
            lvl = min(lvl, -1)
        cv.put(x, y, ramp(base, lvl), 255, "body")

    # ---- vertical fins (dorsal, anal, ventral)
    fin_cols = cols["fin"]
    for y in range(size):
        for x in range(size):
            if (x, y) in body:
                continue
            t = sh.t_of(x + 0.5)
            h = sh.half(t)
            if h < 0:
                continue
            dy = y + 0.5 - sh.center(t)
            for name, below in (("dorsal", False), ("dorsal2", False), ("anal", True), ("ventral", True)):
                fin = fins.get(name)
                hit, d, span = sh.fin_hit(fin, t, dy, h, below)
                if not hit:
                    continue
                lean = float((fin or {}).get("lean", 0.5 if fin.get("profile") == "front" else (-0.6 if fin.get("profile") == "back" else 0.0)))
                if below:
                    lean = -lean
                ray = int(math.floor((x - lean * d) / float(fin.get("ray_width", 2)))) % 2 == 0
                lvl = (-1 if ray else 0) + (1 if d > span * 0.7 and not ray else 0) - (1 if d <= 1 else 0)
                cv.put(x, y, ramp(fin_cols, lvl), 235 if ray else 205, "fin")
                break

    # ---- sparse spines above the dorsal (lionfish, sculpin, redfish ...)
    sp = tpl.get("spines")
    if sp:
        cnt = int(sp["count"])
        for i in range(cnt):
            t = float(sp["start"]) + (float(sp["end"]) - float(sp["start"])) * i / max(1, cnt - 1)
            x = int(sh.nose_x + sh.L * (1 - t))
            top = int(sh.center(t) - sh.half(t))
            ht = max(1, int(round(float(sp["height"]) * (1 - 0.45 * abs(i / max(1, cnt - 1) - 0.4)))))
            lean = float(sp.get("lean", 0.4))
            pts = [(x + int(k * lean), top - k) for k in range(0, ht + 1)]
            for k, (px_, py_) in enumerate(pts):
                if (px_, py_) not in body:
                    sc_ = ramp(cols["accent"], 1) if sp.get("banded") and (k // 2) % 2 else ramp(fin_cols, -1 if k % 2 else 0)
                    cv.put(px_, py_, sc_, 235, "fin")

    # ---- finlets (tuna, mackerel): short spikes above and below the tail
    fl = tpl.get("finlets")
    if fl:
        cnt = int(fl["count"])
        for i in range(cnt):
            t = float(fl["start"]) + (float(fl["end"]) - float(fl["start"])) * i / max(1, cnt - 1)
            x = int(sh.nose_x + sh.L * (1 - t))
            for sgn in (-1, 1):
                edge = sh.center(t) + sgn * sh.half(t)
                for k in range(int(round(float(fl["height"])))):
                    yy = int(math.floor(edge)) + (k if sgn > 0 else -k - 1)
                    if (x, yy) not in body:
                        cv.put(x + (k if sgn < 0 else k), yy, ramp(fin_cols, -1 if k else 0), 235, "fin")

    # ---- tail
    for y in range(size):
        for x in range(size):
            if (x, y) in cv.px:
                continue
            inside, s, r = sh.tail_hit(x + 0.5, y + 0.5)
            if not inside:
                continue
            nr = float(tpl["tail"].get("rays", max(5, sh.tail.get("spread", 4))))
            ray = int(math.floor((r + 1) * nr / 2)) % 2 == 0
            lvl = (-1 if ray else 0) + (1 if s > 0.7 and not ray else 0) - (1 if s < 0.2 else 0)
            cv.put(x, y, ramp(fin_cols, lvl), 235 if ray else 205, "fin")

    # ---- fin spots (sailfish sail, trout tail ...)
    fs = fish.get("fin_spots")
    if fs:
        col = pcolor(fs, cols)
        cell = int(fs.get("cell", 3))
        for (x, y), kd in list(cv.kind.items()):
            if kd != "fin":
                continue
            if sh.t_of(x + 0.5) < 0 and not fs.get("tail", True):
                continue
            if hash01(seed, "fs", x // cell, y // cell) < float(fs.get("density", 0.2)) * cell * cell * 0.4 and \
                    (x + y) % cell == 0:
                cv.put(x, y, ramp(col, 0), 235, "fin")

    # ---- gill line (several slits on sharks)
    gt = tpl.get("gill_t", style["gill_t"])
    if gt:
        for g in range(int(tpl.get("gill_count", 1))):
            gx = sh.nose_x + sh.L * (1 - float(gt)) + g * 1.6
            span = 0.55 if g else 0.8
            for (x, y), (t, dy, h) in body.items():
                n = dy / max(1e-6, h)
                if -span < n < 0.3:
                    if int(math.floor(gx + float(tpl.get("gill_bulge", 1.4)) * (1 - n * n))) == x \
                            and (x, y - 1) in body and (x, y + 1) in body:
                        cv.put(x, y, ramp(cv.px[(x, y)][:3], -2), 255, "body")

    # ---- pectoral fin: rounded wedge behind the gill, dark root edge and rim, light membrane
    pect = tpl.get("pectoral")
    if pect:
        t0 = float(pect["t"])
        x0 = int(sh.nose_x + sh.L * (1 - t0))
        y0 = int(sh.center(t0) + sh.half(t0) * float(pect.get("n", 0.3)))
        ln = max(2, int(round(float(pect.get("length", 4)))))
        wd = float(pect.get("width", ln * 0.42))
        cells = {}
        for i in range(ln):
            top = y0 + (i // 3 if pect.get("slope", True) else 0)
            hgt = max(1, int(round(wd * (1 - (i / ln) ** 1.6) + 0.4)))
            for j in range(hgt):
                cells[(x0 + i, top + j)] = (i, j, hgt)
        for (qx, qy), (i, j, hgt) in cells.items():
            edge = (qx, qy + 1) not in cells or (qx + 1, qy) not in cells
            lvl = -1 if edge else 1
            pc_ = ramp(cols["accent"], 1) if pect.get("banded") and (qx - x0) % 3 == 1 and not edge else ramp(fin_cols, lvl)
            cv.put(qx, qy, pc_, 240, "fin")

    # ---- long dorsal filament (moorish idol)
    fil = tpl.get("filament")
    if fil:
        t0 = float(fil["t"])
        fx = int(sh.nose_x + sh.L * (1 - t0))
        fy = int(sh.center(t0) - sh.half(t0) - float((fins.get("dorsal") or {}).get("height", 0)))
        ln = int(round(float(fil["length"])))
        for i, (px_, py_) in enumerate(bresenham(fx, fy, fx + ln, fy + int(ln * float(fil.get("sag", 0.25))))):
            if (px_, py_) not in body:
                cv.put(px_, py_, ramp(rgb(fil["color"]) if fil.get("color") else cols["accent"], 0), 255, "fin")

    # ---- pelvic fin: small blade under the belly
    pel = tpl.get("pelvic")
    if pel:
        t0 = float(pel["t"])
        x0 = int(sh.nose_x + sh.L * (1 - t0))
        yb = int(math.floor(sh.center(t0) + sh.half(t0)))
        ln = max(2, int(round(float(pel.get("length", 3)))))
        for i in range(ln):
            for j in range(max(1, int(round((ln - i) * 0.7)))):
                if (x0 + i, yb + j) not in body:
                    cv.put(x0 + i, yb + j - 0, ramp(fin_cols, -1 if j else 1), 220, "fin")

    # ---- barbels (catfish, sturgeon, carp): thin curved whiskers from the snout
    bar = tpl.get("barbels")
    if bar:
        tipx = sh.nose_x - sh.S + 0.2
        my = sh.center(1.0) + (sh.sn_dy if sh.S else 0) + 1.0
        bc = ramp(cols["belly"] if bar.get("light") else cols["back"], 0 if bar.get("light") else -2)
        ln = float(bar.get("length", 4))
        for k in range(int(bar.get("count", 2))):
            kk = ln * (1 - 0.3 * (k // 2)) * (1 if k % 2 == 0 else 0.8)
            side = 1 if k % 2 == 0 else -1
            ang = math.radians(float(bar.get("angle", 30)) - 10 * (k // 2))
            ex = tipx - math.cos(ang) * kk
            ey = my + math.sin(ang) * kk * (1 if side > 0 else 0.45) - (0 if side > 0 else 0.6)
            for (px_, py_) in bresenham(int(tipx), int(my), int(round(ex)), int(round(ey))):
                if (px_, py_) not in body:
                    cv.put(px_, py_, bc, 255, "detail")

    # ---- mouth (and teeth)
    if style.get("mouth", True):
        mlen = int(round(float(tpl.get("mouth_len", style.get("mouth_len", 2)))))
        mn = float(tpl.get("mouth_n", style["mouth_n"]))
        if sh.S:
            mx0, my = int(sh.nose_x - sh.S), int(sh.center(1.0) + sh.sn_dy + float(tpl.get('mouth_dy', 0)))
        else:
            mx0, my = int(sh.nose_x + 0.3), int(sh.center(1.0) + sh.half(0.9) * mn)
        for i in range(mlen):
            q = (mx0 + i, my + (1 if i == mlen - 1 and mlen > 2 else 0) * -1)
            if q in cv.px and cv.kind[q] == "body":
                cv.put(q[0], q[1], ramp(cv.px[q][:3], -3), 255, "body")
        td = tpl.get("teeth")
        if td:
            tc = rgb(td.get("color", "#f4f2e8"))
            for i in range(0, int(td.get("count", 3))):
                q = (mx0 + 1 + i * 2, my - 1)
                if q in cv.px:
                    cv.put(q[0], q[1], tc, 255, "body")
                    if td.get("long"):
                        cv.put(q[0], q[1] + 2, tc, 255, "detail")

    # ---- angler lure: stalk arching forward from the head, glowing bulb at the end
    lure = tpl.get("lure")
    if lure:
        t0 = float(lure.get("t", 0.8))
        x0 = int(sh.nose_x + sh.L * (1 - t0))
        y0 = int(sh.center(t0) - sh.half(t0))
        hgt = max(2, int(round(float(lure["height"]))))
        lc = rgb(lure.get("color", "#fff2a0"))
        sc = ramp(cols["back"], 0)
        for k in range(hgt):
            cv.put(x0 - int(k * k / (2.0 * hgt)), y0 - 1 - k, sc, 255, "detail")
        bx, by = x0 - int((hgt - 1) ** 2 / (2.0 * hgt)) - int(lure.get("reach", 3)), y0 - hgt - 1
        for k in range(int(lure.get("reach", 3))):
            cv.put(x0 - int(hgt / 2) - k, by, sc, 255, "detail")
        for i in range(2):
            for j in range(2):
                cv.put(bx + i, by - 1 + j, lc, 255, "detail")
        cv.put(bx, by - 1, (255, 255, 235), 255, "detail")
        for gx_, gy_ in ((bx - 1, by), (bx + 2, by), (bx, by - 2), (bx + 1, by + 1)):
            if (gx_, gy_) not in cv.px:
                cv.put(gx_, gy_, mix(lc, (255, 200, 60), 0.5), 150, "detail")

    # ---- eyes
    eyes = tpl.get("eyes")
    es = int(tpl.get("eye_size", 0)) or (4 if sh.H >= 9 else 3 if sh.H >= 4.2 else 2 if sh.H >= 2 else 1)
    if eyes:
        spots = [(float(a), float(b)) for a, b in eyes]
    else:
        spots = [(float(tpl.get("eye_t", style["eye_t"])), float(tpl.get("eye_n", style["eye_n"])))]
    for et, en in spots:
        cx = sh.nose_x + sh.L * (1 - et)
        cyy = sh.center(et) - max(sh.half(et), 1.0) * en
        draw_eye(cv, ramp, cols, int(round(cx - es / 2.0)), int(round(cyy - es / 2.0)), es)

    outline(cv, style, ramp, rgb(fish["fin_edge"]) if fish.get("fin_edge") else None)
    sparkle(cv, fish, cfg, seed)
    img = cv.image()
    if tpl.get("tilt", style.get("tilt", 0)):
        img = img.rotate(float(tpl.get("tilt", style.get("tilt", 0))), resample=Image.NEAREST)
    if cfg["output"].get("facing", "left") == "right":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img


# ----------------------------------------------------------------------------- rays and skates

def draw_ray(fish, cfg):
    """Top view for rays/skates: a wing disc with a whip tail, eyes and spiracles on top."""
    size = int(cfg["output"]["sprite_size"])
    style = cfg["style"]
    tpl = deep_merge(cfg["templates"][fish["template"]], fish.get("shape", {}))
    r0 = tpl["ray"]
    k = min((size - 2) / (2 * float(r0["half_width"])),
            (size - 2) / (float(r0["half_length"]) * (float(r0.get("nose", 0.9)) + float(r0.get("trail", 0.85)))
                          + float(r0["tail"]) + float(r0.get("head_len", 0))))
    k = min(k, 1.5) * float(fish.get("scale", 1.0))
    r = scale_tpl(tpl, k)["ray"]
    ramp = Ramp(style)
    cols = make_cols(fish, style)
    W, Lh = float(r["half_width"]), float(r["half_length"])
    nose, trail = float(r.get("nose", 0.9)), float(r.get("trail", 0.85))
    head = float(r.get("head_len", 0))
    tail_len = int(round(float(r["tail"])))
    total = Lh * nose + head + Lh * trail + tail_len
    cx = size / 2.0
    top_y = (size - total) / 2.0
    cy = top_y + head + Lh * nose
    seed = fish["id"]
    pats = patterns_of(fish)
    cv = Canvas(size)

    class _S:
        nose_x = cx - W
        L = 2 * W

        @staticmethod
        def center(t):
            return cy

    lead_e, trail_e = float(r.get("lead_exp", 1.3)), float(r.get("trail_exp", 1.2))
    wing = {}
    for y in range(size):
        for x in range(size):
            a = abs(x + 0.5 - cx) / W
            if a > 1:
                continue
            top = cy - Lh * nose * (1 - a ** lead_e) - (head * max(0.0, 1 - a / float(r.get("head_w", 0.2))) if head else 0)
            bot = cy + Lh * trail * (1 - a) ** trail_e
            yy = y + 0.5
            if top <= yy <= bot:
                wing[(x, y)] = (a, (yy - cy) / Lh)
    for (x, y), (a, ny) in wing.items():
        base = cols["back"]
        for p in pats:
            pc = pattern_color(p, x, y, 0.5, (y + 0.5 - cy), Lh * 1.2, _S, seed, cols)
            if pc is not None:
                base = pc
        v = 0.7 - a * 1.5 - max(0.0, ny) * 0.6 + (0.3 if (x, y - 1) not in wing else 0)
        if x == int(cx) and ny > -0.2:
            v -= 0.8
        if (x, y + 1) not in wing or a > 0.9:
            v = min(v, -1.0)
        lvl = math.floor(v + bayer(x, y) * 0.9)
        cv.put(x, y, ramp(base, lvl), 255, "body")
    # whip tail with a barb
    tc = ramp(cols["fin"], -1)
    for i in range(tail_len):
        y = int(round(cy + Lh * trail)) + i - 1
        xx = int(cx)
        if i < max(2, tail_len // 3):
            cv.put(xx - 1, y, ramp(cols["fin"], 0), 255, "body")
        cv.put(xx, y, tc if i % 2 else ramp(cols["fin"], 0), 255, "body")
    # cephalic lobes of mantas
    if r.get("horns"):
        hy = int(round(cy - Lh * nose)) - 1
        for sx in (-1, 1):
            cv.put(int(cx + sx * 2 - (1 if sx < 0 else 0)), hy, ramp(cols["back"], -1), 255, "body")
    # eyes + spiracles
    ey = int(round(cy - Lh * nose * float(r.get("eye_y", 0.45))))
    edx = float(r.get("eye_dx", 2))
    for sx in (-1, 1):
        ex = int(round(cx + sx * edx - (1 if sx < 0 else 0)))
        cv.put(ex, ey, cols["eye"], 255, "detail")
        cv.put(ex + (1 if sx > 0 else -1) * 0, ey + 1, ramp(cols["back"], -2), 255, "detail")
        sx2 = int(round(cx + sx * (edx + 1.5) - (1 if sx < 0 else 0)))
        cv.put(sx2, ey + 2, ramp(cols["back"], -2), 255, "detail")
    if r.get("eye_glint", True):
        for sx in (-1, 1):
            q = (int(round(cx + sx * edx - (1 if sx < 0 else 0))), ey - 1)
            if q in cv.px:
                cv.put(q[0], q[1], ramp(cols["back"], 1), 255, "body")
    outline(cv, style, ramp)
    sparkle(cv, fish, cfg, seed)
    img = cv.image()
    if cfg["output"].get("facing", "left") == "right":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img


# ----------------------------------------------------------------------------- path shapes (seahorse)

def draw_path(fish, cfg):
    """A fish built from a chain of discs `path: [[x, y, r], ...]` with edge lighting."""
    size = int(cfg["output"]["sprite_size"])
    style = cfg["style"]
    tpl = deep_merge(cfg["templates"][fish["template"]], fish.get("shape", {}))
    ramp = Ramp(style)
    cols = make_cols(fish, style)
    seed = fish["id"]
    pats = patterns_of(fish)
    cv = Canvas(size)
    raw = [tuple(map(float, p)) for p in tpl["path"]]
    x_lo, x_hi = min(x - r for x, y, r in raw), max(x + r for x, y, r in raw)
    y_lo, y_hi = min(y - r for x, y, r in raw), max(y + r for x, y, r in raw)
    f = min((size - 3) / (y_hi - y_lo), (size - 3) / (x_hi - x_lo)) * float(fish.get("scale", 1.0))
    ox = (size - (x_hi - x_lo) * f) / 2 - x_lo * f
    oy = (size - (y_hi - y_lo) * f) / 2 - y_lo * f
    pts = [(x * f + ox, y * f + oy, r * f) for x, y, r in raw]
    tx = lambda x, y: (int(x * f + ox), int(y * f + oy))
    discs = []
    for (x0, y0, r0), (x1, y1, r1) in zip(pts, pts[1:]):
        steps = max(1, int(math.hypot(x1 - x0, y1 - y0) * 2))
        for i in range(steps + 1):
            f = i / steps
            discs.append((x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, r0 + (r1 - r0) * f))
    mask = set()
    for y in range(size):
        for x in range(size):
            for (dx, dy, dr) in discs:
                if (x + 0.5 - dx) ** 2 + (y + 0.5 - dy) ** 2 <= dr * dr:
                    mask.add((x, y))
                    break
    # fins first (translucent), body on top
    for (x, y, wd, ht) in tpl.get("fin_rects", []):
        x, y = tx(x, y)
        for j in range(int(ht * f)):
            for i in range(int(wd * f)):
                if (x + i, y + j) not in mask:
                    cv.put(x + i, y + j, ramp(cols["fin"], -1 if (i + j) % 2 else 0), 215, "fin")
    ry0 = min(y for _, y in mask)
    ry1 = max(y for _, y in mask)
    for (x, y) in mask:
        base = cols["belly"] if (x, y) in set(map(tuple, tpl.get("belly", []))) else cols["back"]
        # belly plates: horizontal rings every 2 rows on the front side
        ring = tpl.get("rings")
        lvl = 0
        if (x, y - 1) not in mask or (x - 1, y) not in mask:
            lvl = 2 if (x, y - 1) not in mask else 1
        elif (x + 1, y) not in mask or (x, y + 1) not in mask:
            lvl = -1
        else:
            lvl = -1 if (x + y) % 5 == 0 else (1 if (x + y) % 5 == 3 else 0)
        if ring and (y % int(ring.get("period", 3)) == 0) and y > int(ring.get("y_min", 0)):
            lvl = min(lvl, -1)
        for p in pats:
            pc = pattern_color(p, x, y, 0.5, y + 0.5 - (ry0 + ry1) / 2, (ry1 - ry0) / 2.0, type("S", (), {"nose_x": 0, "L": size, "center": staticmethod(lambda t: 0)}), seed, cols)
            if pc is not None:
                base = pc
        cv.put(x, y, ramp(base, lvl), 255, "body")
    for (ex, ey) in tpl.get("eye_px", []):
        ex, ey = tx(ex, ey)
        for i in range(2):
            for j in range(2):
                cv.put(ex + i, ey + j, cols["eye"], 255, "detail")
    for (gx, gy) in tpl.get("glint_px", []):
        gx, gy = tx(gx, gy)
        cv.put(gx, gy, (250, 250, 250), 255, "detail")
    outline(cv, style, ramp)
    sparkle(cv, fish, cfg, seed)
    img = cv.image()
    if cfg["output"].get("facing", "left") == "right":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img


# ----------------------------------------------------------------------------- items (gemstone, relic, fragment, seed)

def _poly(size, pts):
    """Pixels inside a polygon (list of (x, y) in sprite pixels)."""
    img = Image.new("L", (size, size), 0)
    ImageDraw.Draw(img).polygon([(float(x), float(y)) for x, y in pts], fill=255)
    px = img.load()
    return {(x, y) for y in range(size) for x in range(size) if px[x, y]}


def _ellipse(size, cx, cy, rx, ry):
    return {(x, y) for y in range(size) for x in range(size)
            if ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1.0}


def _paint(cv, ramp, pixels, base, lvl, kind="body", wobble=0.5):
    """Fills pixels with `base` at tone `lvl` (float, ordered-dithered into the ramp). `lvl` may be a callable (x, y)."""
    for (x, y) in pixels:
        v = lvl(x, y) if callable(lvl) else lvl
        cv.put(x, y, ramp(base, math.floor(v + 0.25 + bayer(x, y) * wobble)), 255, kind)


def _dome(cx, cy, r, hx=-0.35, hy=-0.45, peak=1.9, low=-1.7):
    """Tone of a lit sphere / dome: bright toward (hx, hy) of the radius, dark on the far side."""
    def f(x, y):
        d = math.hypot((x + 0.5 - cx) / r - hx, (y + 0.5 - cy) / r - hy)
        return peak + (low - peak) * min(1.0, d / 1.55)
    return f


def _star(cv, cx, cy, arm, col):
    for i in range(-arm, arm + 1):
        cv.put(cx + i, cy, col, 255, "detail")
        cv.put(cx, cy + i, col, 255, "detail")


def _glint(cv, x, y, col=(250, 250, 250)):
    cv.put(x, y, col, 255, "detail")
    cv.put(x + 1, y, col, 255, "detail")
    cv.put(x, y + 1, col, 255, "detail")


def _frame_levels(outer, inner, cx, cy, light=1.4):
    """Quads between two same-length polygons, each with a tone from its direction (light from the top left)."""
    out = []
    n = len(outer)
    for k in range(n):
        quad = [outer[k], outer[(k + 1) % n], inner[(k + 1) % n], inner[k]]
        mx = sum(p[0] for p in quad) / 4 - cx
        my = sum(p[1] for p in quad) / 4 - cy
        d = math.hypot(mx, my) or 1.0
        out.append((quad, -(mx / d * 0.55 + my / d * 0.85) * light + 0.2))
    return out


def _gem(cv, ramp, cols, shape, size, seed):
    b = cols["back"]
    if shape == "brilliant":
        A, B, C, D, E = (4, 12), (10, 4), (22, 4), (28, 12), (16, 29)
        T1, T2 = (11, 12), (21, 12)
        for pts, v in (((A, B, C, D, E), 0.0), ((B, C, T2, T1), 1.9), ((B, T1, A), 0.4), ((C, D, T2), -0.4),
                       ((A, T1, E), -0.7), ((T1, T2, E), 0.9), ((T2, D, E), -1.5)):
            _paint(cv, ramp, _poly(size, pts), b, v, wobble=0.25)
        _glint(cv, 12, 6)
    elif shape == "emerald":
        cx = cy = 16
        def octo(m, w=None):
            w = m if w is None else w
            return [(cx - w + 3 * 0, cy - m), (cx + w, cy - m), (cx + m, cy - w), (cx + m, cy + w),
                    (cx + w, cy + m), (cx - w, cy + m), (cx - m, cy + w), (cx - m, cy - w)]
        o1, o2, o3 = octo(12, 7), octo(8, 4), octo(4, 2)
        _paint(cv, ramp, _poly(size, o1), b, 0.0)
        for quad, v in _frame_levels(o1, o2, cx, cy) + _frame_levels(o2, o3, cx, cy, 1.0):
            _paint(cv, ramp, _poly(size, quad), b, v, wobble=0.2)
        _paint(cv, ramp, _poly(size, o3), b, 1.6, wobble=0.2)
        _glint(cv, 13, 13)
    elif shape == "pear":
        pix = _ellipse(size, 16, 19, 9, 9) | _poly(size, [(16, 2), (8, 16), (24, 16)])
        _paint(cv, ramp, pix, b, _dome(16, 17, 12, peak=1.7, low=-1.6), wobble=0.3)
        for y in range(5, 28):                      # centre cut line
            if (16, y) in pix:
                cv.put(16, y, ramp(b, -1 if y > 12 else 0), 255, "body")
        for (x, y) in ((11, 20), (12, 21), (21, 20), (20, 21)):
            cv.put(x, y, ramp(b, -1), 255, "body")
        _glint(cv, 11, 15)
    elif shape == "cabochon":
        pix = _ellipse(size, 16, 17, 12, 10)
        _paint(cv, ramp, pix, b, _dome(16, 17, 12, hy=-0.5), wobble=0.3)
        for y in range(8, 27):
            for x in range(4, 29):
                if (x, y) in pix and abs((x + 0.5 - 16) / 12) ** 2 + abs((y + 0.5 - 17) / 10) ** 2 > 0.45 and \
                        abs((x + 0.5 - 16) / 12) ** 2 + abs((y + 0.5 - 17) / 10) ** 2 < 0.55:
                    cv.put(x, y, ramp(b, 1), 255, "body")
        _star(cv, 16, 17, 4, cols["accent"])
        _glint(cv, 10, 11)
    elif shape == "pearl":
        pix = _ellipse(size, 16, 17, 11, 11)
        _paint(cv, ramp, pix, b, _dome(16, 17, 11, peak=2.0, low=-1.5), wobble=0.5)
        for (x, y) in pix:                          # oily sheen in the lower right
            if (x - 16) + (y - 17) > 6 and bayer(x + 1, y) > 0.55:
                cv.put(x, y, ramp(cols["accent"], 0 if (x + y) % 3 else 1), 255, "body")
        _glint(cv, 10, 10)
        cv.put(11, 12, (250, 250, 250), 255, "detail")
    elif shape == "cluster":
        rock = _poly(size, [(3, 29), (5, 24), (11, 22), (22, 23), (28, 25), (29, 29)])
        _paint(cv, ramp, rock, cols["fin"], lambda x, y: -0.6 - (y - 23) * 0.08, wobble=0.6)
        for cx, base_y, w, top in ((16, 25, 5, 3), (8, 25, 3, 12), (24, 26, 3, 13)):
            left = _poly(size, [(cx - w, base_y), (cx - w, top + w), (cx, top), (cx, base_y)])
            right = _poly(size, [(cx, base_y), (cx, top), (cx + w, top + w), (cx + w, base_y)])
            tipl = _poly(size, [(cx - w, top + w), (cx, top), (cx, top + w + 1)])
            _paint(cv, ramp, left, b, 0.5, wobble=0.3)
            _paint(cv, ramp, right, b, -0.9, wobble=0.3)
            _paint(cv, ramp, tipl, b, 1.7, wobble=0.2)
            cv.put(cx - w + 1, top + w + 2, ramp(b, 2), 255, "detail")
    else:
        raise ValueError(f"unknown gem shape {shape!r}")


def _relic(cv, ramp, cols, shape, size, seed):
    b, light, dark, acc = cols["back"], cols["belly"], cols["fin"], cols["accent"]
    if shape == "disc":
        cx = cy = 16
        _paint(cv, ramp, _ellipse(size, cx, cy, 13, 13), b, _dome(cx, cy, 13, hy=-0.5, peak=1.3, low=-1.5), wobble=0.4)
        inner = _ellipse(size, cx, cy, 9, 9)
        _paint(cv, ramp, inner, dark, _dome(cx, cy, 9, hx=0.3, hy=0.4, peak=0.6, low=-1.6), wobble=0.4)
        for i in range(12):
            a = i * math.pi / 6
            cv.put(int(cx + math.cos(a) * 11.3 - 0.5 + 0.5), int(cy + math.sin(a) * 11.3), ramp(acc, 0), 255, "detail")
        for i in range(-5, 6):                      # compass / sun glyph
            cv.put(cx + i, cy, ramp(acc, 0 if abs(i) > 1 else 1), 255, "detail")
            cv.put(cx - 1, cy + i, ramp(acc, 0 if abs(i) > 1 else 1), 255, "detail")
        for d in (-3, 3):
            cv.put(cx - 1 + d, cy + d, ramp(acc, -1), 255, "detail")
            cv.put(cx - 1 - d, cy + d, ramp(acc, -1), 255, "detail")
        _glint(cv, 8, 8, ramp(light, 2))
    elif shape == "tablet":
        pix = _poly(size, [(8, 28), (8, 12)] + [(16 - 8 * math.cos(a), 12 - 8 * math.sin(a)) for a in
                                                  [i * math.pi / 8 for i in range(1, 8)]] + [(24, 12), (24, 28)])
        _paint(cv, ramp, pix, b, lambda x, y: 1.0 - (x - 8) * 0.14 - (y - 4) * 0.015, wobble=0.5)
        for row in range(4):                        # carved glyph rows
            y = 11 + row * 4
            for gx in range(10, 22, 3):
                h = hash01(seed, "glyph", row, gx)
                if h < 0.75:
                    for k in range(2 if h > 0.3 else 1):
                        cv.put(gx, y + k, ramp(dark, -1), 255, "detail")
                    cv.put(gx + 1, y + int(h * 3) % 2, ramp(dark, -1), 255, "detail")
        for i in range(7):                          # crack
            cv.put(18 + (i % 2), 19 + i, ramp(dark, -2), 255, "detail")
        cv.put(10, 24, ramp(acc, 0), 255, "detail")
        cv.put(21, 6, ramp(acc, 0), 255, "detail")
    elif shape == "urn":
        prof = [(3, 3.5), (6, 3.5), (8, 2.6), (10, 5.5), (15, 9.5), (20, 10.5), (25, 8), (28, 5.5), (28, 5.5)]

        def radius(y):
            for (y0, r0), (y1, r1) in zip(prof, prof[1:]):
                if y0 <= y <= y1:
                    return r0 if y1 == y0 else r0 + (r1 - r0) * (y - y0) / (y1 - y0)
            return -1
        pix = set()
        for y in range(size):
            r = radius(y + 0.5)
            for x in range(size):
                if r > 0 and abs(x + 0.5 - 16) <= r:
                    pix.add((x, y))
        _paint(cv, ramp, pix, b, lambda x, y: 1.5 - 3.0 * ((x + 0.5 - 16) / max(1.0, radius(y + 0.5)) + 1) / 2, wobble=0.4)
        for (x, y) in pix:
            if y in (12, 13, 24) or (17 <= y <= 19 and (x + y) % 4 < 2):
                cv.put(x, y, ramp(acc, 0 if y != 13 else -1), 255, "body")
        for sx in (-1, 1):                           # handles
            for y in range(8, 15):
                x = int(16 + sx * (radius(y + 0.5) + (1.5 if y in (9, 10, 11, 12) else 0.5))) - (1 if sx < 0 else 0)
                cv.put(x, y, ramp(dark, 0), 255, "body")
        cv.put(13, 14, ramp(light, 2), 255, "detail")
    elif shape == "idol":
        blocks = ((21, 28, 9, 23), (13, 21, 10, 22), (3, 13, 8, 24))
        for i, (y0, y1, x0, x1) in enumerate(blocks):
            pix = {(x, y) for y in range(y0, y1) for x in range(x0, x1)}
            _paint(cv, ramp, pix, b, lambda x, y, x0=x0, x1=x1, y0=y0: 1.1 - (x - x0) / (x1 - x0) * 2.2 + (0.5 if y == y0 else 0), wobble=0.5)
            for (x, y) in pix:
                if hash01(seed, "moss", x // 2, y // 2) > 0.82:
                    cv.put(x, y, ramp(light, -1), 255, "body")
        for ex in (12, 18):                          # glowing eyes and mouth
            cv.put(ex, 7, acc, 255, "detail")
            cv.put(ex + 1, 7, acc, 255, "detail")
            cv.put(ex, 8, ramp(acc, -1), 255, "detail")
            cv.put(ex + 1, 8, ramp(acc, -1), 255, "detail")
        for x in range(12, 20):
            cv.put(x, 11, ramp(dark, -2), 255, "detail")
        for y in (15, 17):
            for x in range(13, 19):
                cv.put(x, y, ramp(dark, -1), 255, "detail")
        for x in range(11, 21, 2):
            cv.put(x, 24, ramp(acc, -1), 255, "detail")
    else:
        raise ValueError(f"unknown relic shape {shape!r}")


def _fragment(cv, ramp, cols, shape, size, seed):
    b, light, dark, acc = cols["back"], cols["belly"], cols["fin"], cols["accent"]
    if shape == "shard":
        base = [(18, 2), (25, 11), (22, 21), (13, 29), (6, 19), (10, 8)]
        pts = [(x + (hash01(seed, "sx", i) - 0.5) * 3, y + (hash01(seed, "sy", i) - 0.5) * 3) for i, (x, y) in enumerate(base)]
        centre = (15.5 + (hash01(seed, "cx") - 0.5) * 3, 15.5)
        _paint(cv, ramp, _poly(size, pts), b, 0.0)
        for i in range(len(pts)):
            tri = [pts[i], pts[(i + 1) % len(pts)], centre]
            mx = (tri[0][0] + tri[1][0]) / 2 - centre[0]
            my = (tri[0][1] + tri[1][1]) / 2 - centre[1]
            d = math.hypot(mx, my) or 1.0
            v = -(mx / d * 0.5 + my / d * 0.85) * 1.5 + (hash01(seed, "f", i) - 0.5) * 0.8
            _paint(cv, ramp, _poly(size, tri), b, v, wobble=0.25)
        for t in (0.0, 0.18, 0.36, 0.54):             # glowing vein
            x = int(centre[0] - 2 + t * 6)
            y = int(centre[1] - 6 + t * 18)
            cv.put(x, y, acc, 255, "detail")
            cv.put(x + 1, y, ramp(acc, -1), 255, "detail")
        cv.put(int(pts[0][0]) - 1, int(pts[0][1]) + 3, ramp(light, 2), 255, "detail")
    elif shape == "chunk":
        pix = {(x, y) for y in range(size) for x in range(size)
               if math.hypot(x + 0.5 - 16, y + 0.5 - 17) <= 10.5 - 3.2 * hash01(seed, "r", int(math.atan2(y - 17, x - 16) * 2))}
        _paint(cv, ramp, pix, b, _dome(16, 17, 11, peak=1.4, low=-1.5), wobble=0.6)
        for (x, y) in pix:
            if hash01(seed, "dark", x // 2, y // 2) > 0.8:
                cv.put(x, y, ramp(dark, 0), 255, "body")
        x, y = 12, 10                                  # glowing crack
        for i in range(12):
            cv.put(x, y, acc, 255, "detail")
            if i % 3 == 1:
                cv.put(x + 1, y, ramp(acc, -1), 255, "detail")
            x += 1 if i % 3 else 0
            y += 1
        for q in ((6, 26), (25, 25), (27, 21)):         # chips
            cv.put(q[0], q[1], ramp(b, -1), 255, "body")
            cv.put(q[0] + 1, q[1], ramp(b, 0), 255, "body")
    else:
        raise ValueError(f"unknown fragment shape {shape!r}")


def _seed(cv, ramp, cols, shape, size, seed):
    b, light, dark, acc = cols["back"], cols["belly"], cols["fin"], cols["accent"]
    if shape == "oval":
        pix = _ellipse(size, 16, 19, 7.5, 10)
        _paint(cv, ramp, pix, b, _dome(16, 19, 10, hx=-0.3, hy=-0.35, peak=1.5, low=-1.6), wobble=0.4)
        for k in (-3, 0, 3):
            for y in range(11, 28):
                x = int(16 + k * math.sqrt(max(0.0, 1 - ((y + 0.5 - 19) / 10) ** 2))) - (1 if k < 0 else 0)
                if (x, y) in pix:
                    cv.put(x, y, ramp(dark, 0 if k else -1), 255, "body")
        for y in range(9, 3, -1):                    # sprout
            cv.put(16 + (9 - y) // 3, y, acc, 255, "detail")
        for (x, y) in ((14, 4), (15, 4), (19, 3), (20, 3), (20, 4)):
            cv.put(x, y, ramp(acc, 1), 255, "detail")
        _glint(cv, 12, 12, ramp(light, 2))
    elif shape == "round":
        pix = _ellipse(size, 16, 18, 10, 10)
        _paint(cv, ramp, pix, b, _dome(16, 18, 10, peak=1.6, low=-1.6), wobble=0.4)
        for (x, y) in pix:
            if hash01(seed, "speck", x, y) > 0.9:
                cv.put(x, y, ramp(light, 0), 255, "body")
        for i in range(24):                          # spiral groove
            a = i * 0.42
            r = 1.5 + i * 0.32
            q = (int(16 + math.cos(a) * r), int(18 + math.sin(a) * r * 0.9))
            if q in pix:
                cv.put(q[0], q[1], ramp(dark, -1), 255, "body")
        for (x, y) in ((16, 6), (17, 5), (18, 5), (18, 4), (14, 5), (13, 5), (13, 4)):
            cv.put(x, y, acc, 255, "detail")
        _glint(cv, 11, 12, ramp(light, 2))
    elif shape == "pod":
        def inside(x, y):
            t = (x + 0.5 - 4) / 24.0
            if not 0 <= t <= 1:
                return None
            cy = 22 - 10 * t - 4 * math.sin(math.pi * t)
            w = 1.2 + 5.2 * math.sin(math.pi * min(1, t * 1.05 + 0.0))
            return (cy, w) if abs(y + 0.5 - cy) <= w else None
        pix = {(x, y) for y in range(size) for x in range(size) if inside(x, y)}
        for (x, y) in pix:
            cy, w = inside(x, y)
            v = 0.9 - 2.0 * (y + 0.5 - cy + w) / (2 * w)
            cv.put(x, y, ramp(b, math.floor(v + 0.2 + bayer(x, y) * 0.5)), 255, "body")
        for (sx, t) in ((10, 0.3), (15, 0.5), (20, 0.7)):   # seeds in the slit
            cy = 22 - 10 * t - 4 * math.sin(math.pi * t)
            for (x, y) in _ellipse(size, sx + 0.5, cy, 2.6, 2.6):
                cv.put(x, int(y), ramp(acc, 1 if (x, y) == (sx - 1, int(cy) - 1) else 0), 255, "detail")
        for i in range(5):                             # stem
            cv.put(26 + i // 2, 8 - i, ramp(dark, 0), 255, "detail")
    else:
        raise ValueError(f"unknown seed shape {shape!r}")


def draw_item(fish, cfg):
    """Gemstone / relic / fragment / seed icon: `kind: item` templates with `item: {type: gem|relic|fragment|seed, shape: ...}`."""
    size = int(cfg["output"]["sprite_size"])
    style = cfg["style"]
    tpl = deep_merge(cfg["templates"][fish["template"]], fish.get("shape", {}))
    spec = tpl["item"]
    ramp = Ramp(style)
    cols = make_cols(fish, style)
    cv = Canvas(size)
    seed = fish["id"]
    {"gem": _gem, "relic": _relic, "fragment": _fragment, "seed": _seed}[spec["type"]](
        cv, ramp, cols, spec["shape"], size, seed)
    outline(cv, style, ramp)
    sparkle(cv, fish, cfg, seed)
    img = cv.image()
    if cfg["output"].get("facing", "left") == "right":
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    return img


# ----------------------------------------------------------------------------- output

def write_fish(fish, img, cfg, pack: Path):
    out = cfg["output"]
    ns = out["namespace"]
    fid = fish["id"]
    tex_ref = f"{ns}:{out['texture_dir']}/{fid}"
    model_ref = f"{ns}:{out['model_dir']}/{fid}"
    tex = pack / "assets" / ns / "textures" / out["texture_dir"] / f"{fid}.png"
    mdl = pack / "assets" / ns / "models" / out["model_dir"] / f"{fid}.json"
    item = pack / "assets" / ns / "items" / out["item_dir"] / f"{fid}.json"
    for p in (tex, mdl, item):
        p.parent.mkdir(parents=True, exist_ok=True)
    img.save(tex, optimize=True)
    mdl.write_text(json.dumps({"parent": out.get("model_parent", "minecraft:item/generated"),
                               "textures": {"layer0": tex_ref}}, indent=2) + "\n")
    item.write_text(json.dumps({"model": {"type": "minecraft:model", "model": model_ref}}, indent=2) + "\n")


def contact_sheet(rows, cfg, path: Path, labels=None):
    sheet = cfg.get("sheet", {})
    scale = int(sheet.get("scale", 4))
    cols_n = int(sheet.get("columns", 15))
    labels = bool(sheet.get("labels", False)) if labels is None else labels
    size = int(cfg["output"]["sprite_size"])
    cell_w, cell_h = size * scale + 8, size * scale + (22 if labels else 8)
    if sheet.get("sort", "id") == "id":
        rows = sorted(rows, key=lambda r: r[0]["id"])
    n = len(rows)
    rws = math.ceil(n / cols_n)
    img = Image.new("RGB", (cols_n * cell_w, rws * cell_h), rgb(sheet.get("background", "#383844")))
    d = ImageDraw.Draw(img)
    for i, (fish, spr) in enumerate(rows):
        x, y = (i % cols_n) * cell_w + 4, (i // cols_n) * cell_h + 4
        big = spr.resize((size * scale, size * scale), Image.NEAREST)
        img.paste(big, (x, y), big)
        if labels:
            rc = rgb(cfg["rarities"].get(fish.get("rarity"), {}).get("label", "#cccccc"))
            d.text((x, y + size * scale + 2), fish["id"][:22], fill=rc)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)


def load_config(path: Path):
    cfg = yaml.safe_load(path.read_text())
    tpls = cfg.get("templates") or {}
    for name in list(tpls):                       # `extends: other` = other's entries, deep-merged under this one
        chain, t = [], tpls[name]
        while isinstance(t, dict) and t.get("extends"):
            chain.append(t)
            t = tpls[t["extends"]]
        for child in reversed(chain):
            merged = deep_merge(tpls[child["extends"]], {k: v for k, v in child.items() if k != "extends"})
            child.clear()
            child.update(merged)
    for key in ("output", "style", "templates", "rarities", "fish"):
        if key not in cfg:
            raise SystemExit(f"{path}: missing top-level key {key!r}")
    ids = set()
    for f in cfg["fish"]:
        for k in ("id", "name", "template", "colors"):
            if k not in f:
                raise SystemExit(f"{path}: fish {f.get('id', '?')} missing {k!r}")
        if f["id"] in ids:
            raise SystemExit(f"{path}: duplicate fish id {f['id']}")
        if f["template"] not in cfg["templates"]:
            raise SystemExit(f"{path}: fish {f['id']} uses unknown template {f['template']!r}")
        if f.get("rarity") not in cfg["rarities"]:
            raise SystemExit(f"{path}: fish {f['id']} has unknown rarity {f.get('rarity')!r}")
        if not all(c.isalnum() and c.islower() or c.isdigit() or c == "_" for c in f["id"]):
            raise SystemExit(f"{path}: fish id {f['id']!r} is not a valid resource location")
        ids.add(f["id"])
    return cfg


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=HERE / "fish.yml")
    ap.add_argument("--pack-dir", type=Path, default=PACK)
    ap.add_argument("--sheet", type=Path, help="also write a contact sheet PNG here")
    ap.add_argument("--only", nargs="*", help="fish ids to draw (default all)")
    ap.add_argument("--labels", action="store_true", help="write fish ids under every sprite of the sheet")
    ap.add_argument("--no-write", action="store_true", help="draw (and sheet) without touching the pack")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    rows = []
    for fish in cfg["fish"]:
        if a.only and fish["id"] not in a.only:
            continue
        shape_kind = cfg["templates"][fish["template"]].get("kind", "fish")
        img = {"ray": draw_ray, "path": draw_path, "item": draw_item}.get(shape_kind, draw_fish)(fish, cfg)
        if not a.no_write:
            write_fish(fish, img, cfg, a.pack_dir)
        rows.append((fish, img))
    if a.sheet:
        contact_sheet(rows, cfg, a.sheet, True if a.labels else None)
    print(f"{len(rows)} fish drawn at {cfg['output']['sprite_size']}px"
          + ("" if a.no_write else f" -> assets/{cfg['output']['namespace']}/textures/{cfg['output']['texture_dir']}/")
          + (f"; sheet {a.sheet}" if a.sheet else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
