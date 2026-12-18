"""Shared materials and texture pattern painters of the Christmas guns (xmas_ak and xmas_lmg in the main pack, xmas_sniper in the Events pack).

Used by xmas_ak.py, xmas_lmg.py and xmas_sniper.py. The approved Blockbench designs were painted with a
world-space painter; gunlib repacks UVs, so the patterns are re-painted here through the gunlib painter hook
(``GunModel.paint_material`` / ``box(painter=)``, see ``gunlib.FacePaint``). Every painter is deterministic
(no random state; hashes of texture/world coordinates only).
"""

from __future__ import annotations

import math
import zlib

import gunlib
from gunlib import Material

# ---------------------------------------------------------------------------- palette
RED = (200, 24, 46)
RED_DARK = (150, 16, 36)
WHITE = (242, 237, 229)
GREEN = (24, 112, 56)
ICING = (246, 242, 234)
GOLD = (222, 172, 58)
INK = (74, 44, 30)
SLOT = (10, 11, 14)

MATERIALS = {
    # metals (darker, bluish, as in the designs)
    "x_steel": Material("#454b58", "metal", 0.06, -0.22, 0.3),
    "x_steel_dark": Material("#22252c", "metal", 0.05, -0.25, 0.25),
    "x_parkerized": Material("#2c2f36", "metal", 0.07, -0.2, 0.2),
    "x_gunmetal": Material("#33363f", "metal", 0.06, -0.2, 0.3),
    "x_shroud": Material("#2b2e36", "metal", 0.05, -0.2, 0.2),
    "x_gold": Material("#d4a537", "brass", 0.05, -0.2, 0.0),
    "x_brass": Material("#c99a3c", "brass", 0.05, -0.2, 0.0),        # cartridges
    "x_copper": Material("#b5693a", "brass", 0.05, -0.2, 0.0),
    "x_scope_brass": Material("#b8963f", "brass", 0.04, -0.18, 0.0),  # sniper scope tube
    "x_glass": Material("#2e638d", "glass", 0.0, 0.0, 0.0),
    # candy
    "x_ginger": Material("#9a5326", "polymer", 0.06, -0.2, 0.0),     # gingerbread
    "x_icing": Material("#efe9de", "polymer", 0.03, -0.12, 0.0),
    "x_mint": Material("#f1ece4", "polymer", 0.03, -0.12, 0.0),      # peppermint (white, red stripes)
    "x_candy": Material("#f3eee6", "polymer", 0.03, -0.12, 0.0),     # candy-cane stock (diagonal stripes)
    "x_cane": Material("#f3eee6", "polymer", 0.03, -0.12, 0.0),      # candy-cane barrel (spiral)
    "x_red": Material("#a3142c", "polymer", 0.04, -0.18, 0.0),
    "x_green": Material("#14652f", "polymer", 0.04, -0.18, 0.0),
    "x_gumred": Material("#c8182e", "polymer", 0.05, -0.15, 0.0),
    "x_gumgreen": Material("#2a9a48", "polymer", 0.05, -0.15, 0.0),
    "x_gumwhite": Material("#f2eef4", "polymer", 0.04, -0.12, 0.0),
    "x_bauble": Material("#b3122c", "polymer", 0.03, -0.15, 0.0),
    "x_string": Material("#e8d592", "cloth", 0.05, -0.1, 0.0),
    # LMG
    "x_polymer": Material("#2b4a32", "polymer", 0.05, -0.18, 0.0),   # green furniture
    "x_polymer_dark": Material("#15261b", "polymer", 0.04, -0.15, 0.0),
    "x_parchment": Material("#efe3bc", "cloth", 0.05, -0.12, 0.0),
    "x_present": Material("#a3112b", "polymer", 0.04, -0.15, 0.0),
    "x_ribbon_green": Material("#13703a", "cloth", 0.05, -0.15, 0.0),
    "x_ribbon_red": Material("#c8182e", "cloth", 0.05, -0.15, 0.0),
    "x_holly": Material("#14602f", "polymer", 0.05, -0.15, 0.0),
    "x_berry": Material("#c91229", "polymer", 0.03, -0.1, 0.0),
}


def register():
    gunlib.MATERIALS.update(MATERIALS)


def _h(*parts):
    """Deterministic hash of coordinates / names."""
    return zlib.crc32(repr(parts).encode())


def _frac(v):
    return v - math.floor(v)


# ---------------------------------------------------------------------------- painters
def diagonal_stripes(pitch=1.25, red=0.32, green=0.08, slope=1.0, colours=(RED, GREEN)):
    """Candy-cane stock: diagonal bands in world space (constant along z + slope*y): a red band of
    `red` * pitch followed by a thin green band. Seen from the right (muzzle right) the bands rise
    toward the muzzle."""
    def paint(fp):
        for x, y in fp.texels():
            p = fp.world(x, y)
            ph = _frac((p[2] + slope * p[1]) / pitch)
            if ph < red:
                fp.set(x, y, colours[0])
            elif colours[1] is not None and ph < red + green:
                fp.set(x, y, colours[1])
    return paint


def spiral(axis=(0.0, 0.0), pitch=1.6, red=0.42):
    """Candy-cane barrel: a red spiral about a Z axis through (x, y) = axis, `pitch` px per turn."""
    def paint(fp):
        for x, y in fp.texels():
            p = fp.world(x, y)
            a = math.atan2(p[1] - axis[1], p[0] - axis[0]) / (2 * math.pi)
            if _frac(p[2] / pitch + a) < red:
                fp.set(x, y, RED)
    return paint


def peppermint(pitch=0.55, red=0.45):
    """Peppermint stick: red/white diagonal stripes (constant along y - z)."""
    def paint(fp):
        for x, y in fp.texels():
            p = fp.world(x, y)
            if _frac((p[1] - p[2]) / pitch) < red:
                fp.set(x, y, RED)
    return paint


def icing(fp):
    """Gingerbread: piped icing, a white zig-zag running along both long edges of every face that is at
    least 5 texels across (2-texel amplitude from 10 texels), the middle stays bare."""
    x1, y1, x2, y2 = fp.rect
    w, h = x2 - x1, y2 - y1
    along_u = w >= h
    n_across = h if along_u else w
    if n_across < 5 or max(w, h) < 4:
        return
    tri = (0, 1, 2, 1) if n_across >= 10 else (0, 0, 1, 1)
    for x, y in fp.texels():
        i, j = x - x1, y - y1
        along, across = (i, j) if along_u else (j, i)
        zig = tri[along % 4]
        if across == zig or across == n_across - 1 - tri[(along + 2) % 4]:
            fp.set(x, y, ICING, keep_shading=False)


def shroud_slots(z_pitch=0.7, z_len=0.32, across=0.36):
    """Perforated barrel shroud: a dark slot on the middle of every side face every z_pitch px (at least
    one texel across, so the thin faces of an octagonal shroud get slots too)."""
    def paint(fp):
        if fp.face in ("north", "south"):
            return
        x1, y1, x2, y2 = fp.rect
        ew = fp.face in ("east", "west")             # faces run along Z: across = v (east/west) or u
        n = (y2 - y1) if ew else (x2 - x1)
        half = max(across / 2, 0.5 / n + 1e-6)
        # neighbouring faces of the octagon (45 degree steps) alternate by half a pitch: rows of dashes
        k = int(round(math.atan2(fp.normal[1], fp.normal[0]) / (math.pi / 4)))
        shift = 0.5 * (k % 2)
        for x, y in fp.texels():
            p = fp.world(x, y)
            u, v = fp.uv01(x, y)
            if abs((v if ew else u) - 0.5) <= half and _frac(p[2] / z_pitch + shift) < z_len / z_pitch:
                fp.set(x, y, SLOT, keep_shading=False)
    return paint


def present_dots(fp):
    """Wrapping paper: gold and white 1-texel dots, about one per 3x3 texel cell (jittered)."""
    for x, y in fp.texels():
        gx, gy = x // 3, y // 3
        hh = _h(fp.cube.name, fp.face, gx, gy)
        if hh % 4 == 0:
            continue
        if (x % 3, y % 3) == ((hh >> 4) % 3, (hh >> 8) % 3):
            fp.set(x, y, GOLD if (hh >> 12) % 3 else (236, 232, 236), keep_shading=False)


def scroll_ink(fp):
    """Parchment: short ink lines (writing) on the big side faces, a red seal dot."""
    x1, y1, x2, y2 = fp.rect
    w, h = x2 - x1, y2 - y1
    if w < 4 or h < 4:
        return
    for x, y in fp.texels():
        i, j = x - x1, y - y1
        if 1 <= i < w - 1 and j % 2 == 1 and 1 <= j < h - 1:
            hh = _h(fp.cube.name, fp.face, j, i // 3)
            if hh % 4 != 0:
                fp.set(x, y, INK, keep_shading=False)
    fp.set(x2 - 2, y2 - 2, RED, keep_shading=False)


def bauble(fp):
    """Ornament ball: a white highlight in the upper corner of the face, darker lower edge."""
    x1, y1, x2, y2 = fp.rect
    for x, y in fp.texels():
        u, v = fp.uv01(x, y)
        if fp.face != "down" and u < 0.4 and v < 0.4:
            fp.set(x, y, (250, 236, 236))
        elif v > 0.8 and fp.face not in ("up", "down"):
            fp.set(x, y, RED_DARK)


def sugar(fp):
    """Gumdrop sugar: sparse light speckles."""
    for x, y in fp.texels():
        if _h("sugar", x, y) % 5 == 0:
            r, g, b, _ = fp.px[x, y]
            fp.px[x, y] = (min(255, r + 60), min(255, g + 60), min(255, b + 60), 255)


def ribbon_edge(fp):
    """Ribbon: a darker fold line along the middle of each long face."""
    x1, y1, x2, y2 = fp.rect
    w, h = x2 - x1, y2 - y1
    if min(w, h) < 3:
        return
    for x, y in fp.texels():
        i, j = x - x1, y - y1
        if (w >= h and j == h // 2) or (w < h and i == w // 2):
            r, g, b, _ = fp.px[x, y]
            fp.px[x, y] = (int(r * 0.8), int(g * 0.8), int(b * 0.8), 255)
