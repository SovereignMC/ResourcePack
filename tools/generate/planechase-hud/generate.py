#!/usr/bin/env python3
"""Generates the PlaneChase skinned pilot HUD fonts (textures plus planechase:hud/y010, y074, y138, y202 font JSON), including the dashboard dial art of dial.py.

Run from anywhere: python3 tools/generate/planechase-hud/generate.py. Deterministic and idempotent. Needs Pillow and
numpy.
"""
import json
import math
import os
import sys
from pathlib import Path

from PIL import Image

import dial

ROOT = Path(__file__).resolve().parents[3]
TEX = ROOT / "assets" / "planechase" / "textures" / "font" / "hud"
FONT = ROOT / "assets" / "planechase" / "font" / "hud"

MIN_Y, MAX_Y, ROW_STEP = 10, 258, 64
JUMP_RIGHT_BASE, JUMP_LEFT_BASE, BAND_PX = 0xE700, 0xE740, 1024
TEXT_CELL, BIG_SCALE, SYMBOL_CELL = 8, 2, 8
HEIGHTS = [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 32, 48, 64]
WIDTHS = [1, 2, 4, 8, 16, 32, 64, 128]
SOLID_BASE, TRANSLUCENT_BASE, SYMBOL_BASE, BIG_BASE = 0xE400, 0xE480, 0xE500, 0xE600
BIG_SYMBOL_BASE, STRIPE_BASE = 0xE510, 0xE580
STRIPE_ON, STRIPE_OFF = (255, 255, 255, 153), (0, 0, 0, 89)
TRANSLUCENT_ALPHA = 160

# Movecraft craft icons (contract with SovereignSvs): index order, big U+E790 + i (32x32 cells, advance 33),
# small U+E780 + i (16x16 cells, advance 17). Sources are 32x48 white/grey silhouettes with all ink in the top 32 rows.
ICON_SRC = ROOT / "assets" / "sovereignmc" / "textures" / "font" / "plate"
ICON_NAMES = ["generic", "corvette", "destroyer", "light_cruiser", "heavy_cruiser", "battlecruiser", "battleship",
              "freighter", "ifv", "mbt", "truck", "train", "shipyard", "turret", "fighter", "cargoplane"]
ICON_SMALL_BASE, ICON_BIG_BASE = 0xE780, 0xE790
ICON_BIG_CELL, ICON_SMALL_CELL = 32, 16

GLYPHS = {
    " ": ["     "] * 7,
    "!": ["  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "     ", "  #  "],
    '"': [" # # ", " # # ", " # # ", "     ", "     ", "     ", "     "],
    "#": [" # # ", " # # ", "#####", " # # ", "#####", " # # ", " # # "],
    "$": ["  #  ", " ####", "# #  ", " ### ", "  # #", "#### ", "  #  "],
    "%": ["##   ", "##  #", "   # ", "  #  ", " #   ", "#  ##", "   ##"],
    "&": [" ##  ", "#  # ", "# #  ", " #   ", "# # #", "#  # ", " ## #"],
    "'": ["  #  ", "  #  ", " #   ", "     ", "     ", "     ", "     "],
    "(": ["   # ", "  #  ", " #   ", " #   ", " #   ", "  #  ", "   # "],
    ")": [" #   ", "  #  ", "   # ", "   # ", "   # ", "  #  ", " #   "],
    "*": ["     ", "# # #", " ### ", "#####", " ### ", "# # #", "     "],
    "+": ["     ", "  #  ", "  #  ", "#####", "  #  ", "  #  ", "     "],
    ",": ["     ", "     ", "     ", "     ", " ##  ", "  #  ", " #   "],
    "-": ["     ", "     ", "     ", "#####", "     ", "     ", "     "],
    ".": ["     ", "     ", "     ", "     ", "     ", " ##  ", " ##  "],
    "/": ["    #", "    #", "   # ", "  #  ", " #   ", "#    ", "#    "],
    "0": [" ### ", "#   #", "#  ##", "# # #", "##  #", "#   #", " ### "],
    "1": ["  #  ", " ##  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "2": [" ### ", "#   #", "    #", "   # ", "  #  ", " #   ", "#####"],
    "3": ["#####", "   # ", "  #  ", "   # ", "    #", "#   #", " ### "],
    "4": ["   # ", "  ## ", " # # ", "#  # ", "#####", "   # ", "   # "],
    "5": ["#####", "#    ", "#### ", "    #", "    #", "#   #", " ### "],
    "6": ["  ## ", " #   ", "#    ", "#### ", "#   #", "#   #", " ### "],
    "7": ["#####", "    #", "   # ", "  #  ", " #   ", " #   ", " #   "],
    "8": [" ### ", "#   #", "#   #", " ### ", "#   #", "#   #", " ### "],
    "9": [" ### ", "#   #", "#   #", " ####", "    #", "   # ", " ##  "],
    ":": ["     ", " ##  ", " ##  ", "     ", " ##  ", " ##  ", "     "],
    ";": ["     ", " ##  ", " ##  ", "     ", " ##  ", "  #  ", " #   "],
    "<": ["   # ", "  #  ", " #   ", "#    ", " #   ", "  #  ", "   # "],
    "=": ["     ", "     ", "#####", "     ", "#####", "     ", "     "],
    ">": [" #   ", "  #  ", "   # ", "    #", "   # ", "  #  ", " #   "],
    "?": [" ### ", "#   #", "    #", "   # ", "  #  ", "     ", "  #  "],
    "@": [" ### ", "#   #", "# ###", "# # #", "# ## ", "#    ", " ### "],
    "A": [" ### ", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "B": ["#### ", "#   #", "#   #", "#### ", "#   #", "#   #", "#### "],
    "C": [" ### ", "#   #", "#    ", "#    ", "#    ", "#   #", " ### "],
    "D": ["#### ", "#   #", "#   #", "#   #", "#   #", "#   #", "#### "],
    "E": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#####"],
    "F": ["#####", "#    ", "#    ", "#### ", "#    ", "#    ", "#    "],
    "G": [" ### ", "#   #", "#    ", "# ###", "#   #", "#   #", " ####"],
    "H": ["#   #", "#   #", "#   #", "#####", "#   #", "#   #", "#   #"],
    "I": [" ### ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", " ### "],
    "J": ["  ###", "   # ", "   # ", "   # ", "   # ", "#  # ", " ##  "],
    "K": ["#   #", "#  # ", "# #  ", "##   ", "# #  ", "#  # ", "#   #"],
    "L": ["#    ", "#    ", "#    ", "#    ", "#    ", "#    ", "#####"],
    "M": ["#   #", "## ##", "# # #", "# # #", "#   #", "#   #", "#   #"],
    "N": ["#   #", "##  #", "# # #", "#  ##", "#   #", "#   #", "#   #"],
    "O": [" ### ", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "P": ["#### ", "#   #", "#   #", "#### ", "#    ", "#    ", "#    "],
    "Q": [" ### ", "#   #", "#   #", "#   #", "# # #", "#  # ", " ## #"],
    "R": ["#### ", "#   #", "#   #", "#### ", "# #  ", "#  # ", "#   #"],
    "S": [" ####", "#    ", "#    ", " ### ", "    #", "    #", "#### "],
    "T": ["#####", "  #  ", "  #  ", "  #  ", "  #  ", "  #  ", "  #  "],
    "U": ["#   #", "#   #", "#   #", "#   #", "#   #", "#   #", " ### "],
    "V": ["#   #", "#   #", "#   #", "#   #", "#   #", " # # ", "  #  "],
    "W": ["#   #", "#   #", "#   #", "# # #", "# # #", "## ##", "#   #"],
    "X": ["#   #", "#   #", " # # ", "  #  ", " # # ", "#   #", "#   #"],
    "Y": ["#   #", "#   #", " # # ", "  #  ", "  #  ", "  #  ", "  #  "],
    "Z": ["#####", "    #", "   # ", "  #  ", " #   ", "#    ", "#####"],
    "[": [" ### ", " #   ", " #   ", " #   ", " #   ", " #   ", " ### "],
    "\\": ["#    ", "#    ", " #   ", "  #  ", "   # ", "    #", "    #"],
    "]": [" ### ", "   # ", "   # ", "   # ", "   # ", "   # ", " ### "],
    "^": ["  #  ", " ### ", "#####", "     ", "     ", "     ", "     "],
    "_": ["     ", "     ", "     ", "     ", "     ", "     ", "#####"],
}

SYMBOLS = [
    ["#######", " ##### ", "  ###  ", "   #   "],
    ["   #   ", "  ###  ", " ##### ", "#######"],
    ["#   ", "##  ", "### ", "####", "### ", "##  ", "#   "],
    ["   #", "  ##", " ###", "####", " ###", "  ##", "   #"],
    ["  #  ", " ### ", "#####", " ### ", "  #  "],
    [" # ", "# #", " # "],
    None,
    ["#####", " ### ", "  #  "],
    ["  #  ", " ### ", "#####"],
    ["#", "#", "#", "#"],
    ["#", "#", "#", "#", "#", "#", "#"],
    [" ##### ", "#     #", "#     #", "#     #", "#     #", "#     #", " ##### "],
    [" ### ", "#####", "#####", "#####", " ### "],
    [],
    [],
    [],
]


def paint(img, rows, ox, oy, color=(255, 255, 255, 255)):
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch == "#":
                img.putpixel((ox + x, oy + y), color)


def write_png(path, img):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=False, compress_level=9)


def text_png(cell=TEXT_CELL, scale=1):
    """Text sheet, 16 x 4 cells. At scale 2 every glyph pixel is drawn 2x2 and the alpha-1 width pin sits at column
    10, so the big glyphs load at provider height 16 with a client scale of 1 and an advance of 11 + 1 = 12 (drawing
    the 8 px sheet at height 16 instead doubles only the ink: 5 x 2 + 1 = 11)."""
    img = Image.new("RGBA", (128 * scale, 4 * cell * scale), (0, 0, 0, 0))
    for i in range(64):
        rows = GLYPHS[chr(0x20 + i)]
        cx, cy = (i % 16) * 8 * scale, (i // 16) * cell * scale
        paint(img, scaled(rows, scale), cx, cy)
        img.putpixel((cx + 5 * scale, cy + 8 * scale - 1) if scale > 1 else (cx + 4, cy + 7), (255, 255, 255, 1))
    return img


def symbols_png(cell=SYMBOL_CELL, scale=1):
    """Symbol strip, 16 cells. At scale 2 the cells are 18 px wide with the width pin at column 16, so the big symbols
    load at height 16 with a client scale of 1 and an advance of 17 + 1 = 18."""
    width = 8 if scale == 1 else 18
    img = Image.new("RGBA", (16 * width, cell * scale), (0, 0, 0, 0))
    for i, rows in enumerate(SYMBOLS):
        cx = i * width
        if rows is None:
            rows = ["", "", "", "#"]
        paint(img, scaled(rows, scale), cx, 0)
        img.putpixel((cx + 8 * scale - 1 + (scale > 1), 8 * scale - 1), (255, 255, 255, 1))
    return img


def scaled(rows, scale):
    return [row.replace("#", "#" * scale).replace(".", "." * scale).replace(" ", " " * scale)
            for row in rows for _ in range(scale)]


NARROW = [w for w in WIDTHS if w <= 8]
WIDE = [w for w in WIDTHS if w > 8]
KINDS = (("solid", SOLID_BASE), ("translucent", TRANSLUCENT_BASE), ("stripe", STRIPE_BASE))


def fill(img, ox, oy, w, h, kind):
    """Paints one rect glyph's ink at (ox, oy), w x h image pixels, left-aligned in its cell."""
    for x in range(w):
        for y in range(h):
            if kind == "solid":
                c = (255, 255, 255, 255)
            elif kind == "translucent":
                c = (255, 255, 255, TRANSLUCENT_ALPHA)
            else:
                c = STRIPE_ON if ((x + y) // 2) % 2 == 0 else STRIPE_OFF
            img.putpixel((ox + x, oy + y), c)


def rect_sheets(h):
    """The three rect sheets of one height h, as (texture name, image, provider height, chars row).

    A bitmap provider costs the client a fixed chunk of Java heap (its own code point map) whatever its size, and
    every provider is loaded once per y font (4 times), so the rects share as few providers as possible: one per
    height and group instead of one per glyph. The client takes a glyph's advance from its ink width in the cell
    times the provider scale (provider height / cell height), plus 1, so left-aligned ink in a wider cell keeps the
    contract's W + 1.

    - n: widths 1..8 of all three kinds, 8 x h cells at scale 1.
    - w: widths 16..128, solid then translucent, single colour so drawn scaled: with g = gcd(h, 16) the cells are
      (128/g) x (h/g) and the provider height h gives scale g (every wide W is a multiple of 16, so W/g is whole).
    - s: stripe widths 16..128, 128 x h cells at scale 1 (the bands must stay 1:1).
    """
    hi = HEIGHTS.index(h)
    narrow = [(kind, base, w) for kind, base in KINDS for w in NARROW]
    img = Image.new("RGBA", (8 * len(narrow), h), (0, 0, 0, 0))
    for i, (kind, _, w) in enumerate(narrow):
        fill(img, i * 8, 0, w, h, kind)
    sheets = [(f"rect_{h}_n.png", img, h, "".join(chr(base + hi * 8 + WIDTHS.index(w)) for _, base, w in narrow))]

    g = math.gcd(h, 16)
    wide = [(kind, base, w) for kind, base in KINDS[:2] for w in WIDE]
    cw, ch = 128 // g, h // g
    img = Image.new("RGBA", (cw * len(wide), ch), (0, 0, 0, 0))
    for i, (kind, _, w) in enumerate(wide):
        fill(img, i * cw, 0, w // g, ch, kind)
    sheets.append((f"rect_{h}_w.png", img, h, "".join(chr(base + hi * 8 + WIDTHS.index(w)) for _, base, w in wide)))

    img = Image.new("RGBA", (128 * len(WIDE), h), (0, 0, 0, 0))
    for i, w in enumerate(WIDE):
        fill(img, i * 128, 0, w, h, "stripe")
    sheets.append((f"rect_{h}_s.png", img, h, "".join(chr(STRIPE_BASE + hi * 8 + WIDTHS.index(w)) for w in WIDE)))
    return sheets


def icon_source(name):
    path = ICON_SRC / ("generic.png" if name == "generic" else f"craft_{name}.png")
    img = Image.open(path).convert("RGBA")
    assert img.size == (32, 48), f"{path}: expected 32x48, got {img.size}"
    assert img.crop((0, ICON_BIG_CELL, 32, 48)).getchannel("A").getbbox() is None, f"{path}: ink below row 32"
    return img.crop((0, 0, ICON_BIG_CELL, ICON_BIG_CELL))


def big_cell(name):
    """The top 32 rows of the source with hard alpha (0 or 255) and the alpha-1 width pin at column 31, row 31 (the row
    is empty in every source), so the advance is 32 + 1 = 33 whatever the ink width."""
    src = icon_source(name)
    cell = Image.new("RGBA", src.size, (0, 0, 0, 0))
    for y in range(src.height):
        for x in range(src.width):
            r, g, b, a = src.getpixel((x, y))
            if a >= 128:
                cell.putpixel((x, y), (r, g, b, 255))
    assert cell.getpixel((31, 31))[3] == 0, f"{name}: pin pixel is on ink"
    cell.putpixel((31, 31), (255, 255, 255, 1))
    return cell


def small_cell(big):
    """2x downscale of a big cell: a pixel is on when any of its 2x2 box is (keeps thin hulls and masts), taking the
    brightest colour of the box; the width pin sits at column 15, row 15 (advance 16 + 1 = 17)."""
    cell = Image.new("RGBA", (ICON_SMALL_CELL, ICON_SMALL_CELL), (0, 0, 0, 0))
    for y in range(ICON_SMALL_CELL):
        for x in range(ICON_SMALL_CELL):
            box = [big.getpixel((2 * x + dx, 2 * y + dy)) for dy in (0, 1) for dx in (0, 1)]
            box = [p for p in box if p[3] == 255]
            if box:
                cell.putpixel((x, y), max(box))
    assert cell.getpixel((15, 15))[3] == 0, "small icon: pin pixel is on ink"
    cell.putpixel((15, 15), (255, 255, 255, 1))
    return cell


def icon_sheets():
    """(big sheet 512x32, small sheet 256x16), one cell per icon in ICON_NAMES order."""
    big = Image.new("RGBA", (ICON_BIG_CELL * len(ICON_NAMES), ICON_BIG_CELL), (0, 0, 0, 0))
    small = Image.new("RGBA", (ICON_SMALL_CELL * len(ICON_NAMES), ICON_SMALL_CELL), (0, 0, 0, 0))
    for i, name in enumerate(ICON_NAMES):
        cell = big_cell(name)
        big.paste(cell, (i * ICON_BIG_CELL, 0))
        small.paste(small_cell(cell), (i * ICON_SMALL_CELL, 0))
    return big, small


SHEETS = {h: rect_sheets(h) for h in HEIGHTS}


def provider(file, height, ascent, chars):
    return {"type": "bitmap", "file": file, "ascent": ascent, "height": height, "chars": chars}


def font_json(y):
    a = 10 - y
    text_rows = ["".join(chr(0x20 + r * 16 + c) for c in range(16)) for r in range(4)]
    big_rows = ["".join(chr(BIG_BASE + r * 16 + c) for c in range(16)) for r in range(4)]
    providers = [
        provider("planechase:font/hud/text.png", 8, a, text_rows),
        provider("planechase:font/hud/text_big.png", 16, a, big_rows),
    ]
    for h in HEIGHTS:
        for name, _, height, chars in SHEETS[h]:
            providers.append(provider(f"planechase:font/hud/{name}", height, a, [chars]))
    for file, height, base in (("craft_icons.png", ICON_BIG_CELL, ICON_BIG_BASE),
                               ("craft_icons_small.png", ICON_SMALL_CELL, ICON_SMALL_BASE)):
        providers.append(provider(f"planechase:font/hud/{file}", height, a,
                                  ["".join(chr(base + i) for i in range(len(ICON_NAMES)))]))
    if y in dial.FONT_ROWS:
        providers.append(provider("planechase:font/hud/dial.png", dial.HEIGHT, a, dial.dial_chars()))
    providers.append(provider("planechase:font/hud/hub.png", dial.HUB, a, [chr(dial.HUB_RING) + chr(dial.HUB_DISC)]))
    sym = "".join(chr(SYMBOL_BASE + i) for i in range(16))
    providers.append(provider("planechase:font/hud/symbols.png", 8, a, [sym]))
    big_sym = "".join(chr(BIG_SYMBOL_BASE + i) for i in range(16))
    providers.append(provider("planechase:font/hud/symbols_big.png", 16, a, [big_sym]))
    advances = {}
    for b in range(1, 64):
        advances[chr(JUMP_RIGHT_BASE + b)] = BAND_PX * b
        advances[chr(JUMP_LEFT_BASE + b)] = -BAND_PX * b
    providers.append({"type": "space", "advances": advances})
    lines = [json.dumps(p, ensure_ascii=True, separators=(",", ":")) for p in providers]
    return '{"providers":[\n' + ",\n".join(lines) + "\n]}\n"


def main():
    write_png(TEX / "text.png", text_png())
    write_png(TEX / "symbols.png", symbols_png())
    write_png(TEX / "text_big.png", text_png(scale=BIG_SCALE))
    write_png(TEX / "symbols_big.png", symbols_png(scale=BIG_SCALE))
    textures = {"text.png", "symbols.png", "text_big.png", "symbols_big.png"}
    for h in HEIGHTS:
        for name, img, _, _ in SHEETS[h]:
            write_png(TEX / name, img)
            textures.add(name)
    big, small = icon_sheets()
    write_png(TEX / "craft_icons.png", big)
    write_png(TEX / "craft_icons_small.png", small)
    write_png(TEX / "dial.png", dial.dial_sheet())
    write_png(TEX / "hub.png", dial.hub_sheet())
    textures |= {"craft_icons.png", "craft_icons_small.png", "dial.png", "hub.png"}
    FONT.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for y in range(MIN_Y, MAX_Y + 1, ROW_STEP):
        name = f"y{y:03d}.json"
        wanted.add(name)
        (FONT / name).write_bytes(font_json(y).encode("ascii"))
    for stale in list(FONT.glob("y*.json")) + list(FONT.glob("u*.json")):
        if stale.name not in wanted:
            stale.unlink()
    for stale in TEX.glob("*.png"):
        if stale.name not in textures:
            stale.unlink()
    print(f"wrote {len(wanted)} fonts and {len(textures)} textures")


if __name__ == "__main__":
    sys.exit(main())
