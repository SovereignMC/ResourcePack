#!/usr/bin/env python3
"""Generates the PlaneChase skinned pilot HUD fonts (textures plus planechase:hud/y010..y258 font JSON).

Run from anywhere: python3 tools/generate/planechase-hud/generate.py. Deterministic and idempotent.
"""
import json
import math
import os
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
TEX = ROOT / "assets" / "planechase" / "textures" / "font" / "hud"
FONT = ROOT / "assets" / "planechase" / "font" / "hud"

MIN_Y, MAX_Y = 10, 258
TEXT_CELL, BIG_SCALE, SYMBOL_CELL = 8, 2, 8
HEIGHTS = [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 32, 48, 64]
WIDTHS = [1, 2, 4, 8, 16, 32, 64, 128]
SOLID_BASE, TRANSLUCENT_BASE, SYMBOL_BASE, BIG_BASE = 0xE400, 0xE480, 0xE500, 0xE600
BIG_SYMBOL_BASE, STRIPE_BASE = 0xE510, 0xE580
STRIPE_ON, STRIPE_OFF = (255, 255, 255, 153), (0, 0, 0, 89)
TRANSLUCENT_ALPHA = 160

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


def text_png(cell=TEXT_CELL):
    img = Image.new("RGBA", (128, 4 * cell), (0, 0, 0, 0))
    for i in range(64):
        rows = GLYPHS[chr(0x20 + i)]
        cx, cy = (i % 16) * 8, (i // 16) * cell
        paint(img, rows, cx, cy)
        img.putpixel((cx + 4, cy + 7), (255, 255, 255, 1))
    return img


def symbols_png(cell=SYMBOL_CELL):
    img = Image.new("RGBA", (128, cell), (0, 0, 0, 0))
    for i, rows in enumerate(SYMBOLS):
        cx = i * 8
        if rows is None:
            img.putpixel((cx, 3), (255, 255, 255, 255))
        else:
            paint(img, rows, cx, 0)
        img.putpixel((cx + 7, 7), (255, 255, 255, 1))
    return img


def rect_png(w, h, alpha):
    """Single-colour rect, drawn scaled: (w/s) x (h/s) fully filled with s = gcd(w, h); the provider height h
    makes the client scale it back up by s (advance = w / s * s + 1, ink w x h)."""
    s = math.gcd(w, h)
    return Image.new("RGBA", (w // s, h // s), (255, 255, 255, alpha))


def stripe_png(w, h):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    for x in range(w):
        for y in range(h):
            img.putpixel((x, y), STRIPE_ON if ((x + y) // 2) % 2 == 0 else STRIPE_OFF)
    return img


def provider(file, height, ascent, chars):
    return {"type": "bitmap", "file": file, "ascent": ascent, "height": height, "chars": chars}


def font_json(y):
    a = 10 - y
    text_rows = ["".join(chr(0x20 + r * 16 + c) for c in range(16)) for r in range(4)]
    big_rows = ["".join(chr(BIG_BASE + r * 16 + c) for c in range(16)) for r in range(4)]
    providers = [
        provider("planechase:font/hud/text.png", 8, a, text_rows),
        provider("planechase:font/hud/text.png", 16, a, big_rows),
    ]
    for suffix, base in (("", SOLID_BASE), ("_t", TRANSLUCENT_BASE), ("_s", STRIPE_BASE)):
        for hi, h in enumerate(HEIGHTS):
            for wi, w in enumerate(WIDTHS):
                providers.append(provider(f"planechase:font/hud/rect_{h}_{w}{suffix}.png", h, a, [chr(base + hi * 8 + wi)]))
    sym = "".join(chr(SYMBOL_BASE + i) for i in range(16))
    providers.append(provider("planechase:font/hud/symbols.png", 8, a, [sym]))
    big_sym = "".join(chr(BIG_SYMBOL_BASE + i) for i in range(16))
    providers.append(provider("planechase:font/hud/symbols.png", 16, a, [big_sym]))
    lines = [json.dumps(p, ensure_ascii=True, separators=(",", ":")) for p in providers]
    return '{"providers":[\n' + ",\n".join(lines) + "\n]}\n"


def main():
    write_png(TEX / "text.png", text_png())
    write_png(TEX / "symbols.png", symbols_png())
    textures = {"text.png", "symbols.png"}
    for h in HEIGHTS:
        for w in WIDTHS:
            for sfx, img in (("", rect_png(w, h, 255)), ("_t", rect_png(w, h, TRANSLUCENT_ALPHA)), ("_s", stripe_png(w, h))):
                name = f"rect_{h}_{w}{sfx}.png"
                write_png(TEX / name, img)
                textures.add(name)
    FONT.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for y in range(MIN_Y, MAX_Y + 1):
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
