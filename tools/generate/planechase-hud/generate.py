#!/usr/bin/env python3
"""Generates the PlaneChase skinned pilot HUD fonts (textures plus planechase:hud/y010..y250 font JSON).

Run from anywhere: python3 tools/generate/planechase-hud/generate.py. Deterministic and idempotent.
"""
import json
import os
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
TEX = ROOT / "assets" / "planechase" / "textures" / "font" / "hud"
FONT = ROOT / "assets" / "planechase" / "font" / "hud"

MIN_Y, MAX_Y = 10, 250
HEIGHTS = [1, 2, 3, 4, 5, 6, 7, 8, 10, 12, 16, 20, 24, 32, 48, 64]
WIDTHS = [1, 2, 4, 8, 16, 32, 64, 128]
SOLID_BASE, TRANSLUCENT_BASE, SYMBOL_BASE, BIG_BASE = 0xE400, 0xE480, 0xE500, 0xE600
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


def text_png():
    img = Image.new("RGBA", (128, 32), (0, 0, 0, 0))
    for i in range(64):
        rows = GLYPHS[chr(0x20 + i)]
        cx, cy = (i % 16) * 8, (i // 16) * 8
        paint(img, rows, cx, cy)
        img.putpixel((cx + 4, cy + 7), (255, 255, 255, 1))
    return img


def symbols_png():
    img = Image.new("RGBA", (128, 8), (0, 0, 0, 0))
    for i, rows in enumerate(SYMBOLS):
        cx = i * 8
        if rows is None:
            img.putpixel((cx, 3), (255, 255, 255, 255))
        else:
            paint(img, rows, cx, 0)
        img.putpixel((cx + 7, 7), (255, 255, 255, 1))
    return img


def rect_png(h, alpha):
    img = Image.new("RGBA", (128 * 8, h), (0, 0, 0, 0))
    for wi, w in enumerate(WIDTHS):
        for x in range(w):
            for y in range(h):
                img.putpixel((wi * 128 + x, y), (255, 255, 255, alpha))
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
    for suffix, base in (("", SOLID_BASE), ("_t", TRANSLUCENT_BASE)):
        for hi, h in enumerate(HEIGHTS):
            row = "".join(chr(base + hi * 8 + wi) for wi in range(8))
            providers.append(provider(f"planechase:font/hud/rect_{h}{suffix}.png", h, a, [row]))
    sym = "".join(chr(SYMBOL_BASE + i) for i in range(16))
    providers.append(provider("planechase:font/hud/symbols.png", 8, a, [sym]))
    lines = [json.dumps(p, ensure_ascii=True, separators=(",", ":")) for p in providers]
    return '{"providers":[\n' + ",\n".join(lines) + "\n]}\n"


def main():
    write_png(TEX / "text.png", text_png())
    write_png(TEX / "symbols.png", symbols_png())
    for h in HEIGHTS:
        write_png(TEX / f"rect_{h}.png", rect_png(h, 255))
        write_png(TEX / f"rect_{h}_t.png", rect_png(h, TRANSLUCENT_ALPHA))
    FONT.mkdir(parents=True, exist_ok=True)
    wanted = set()
    for y in range(MIN_Y, MAX_Y + 1):
        name = f"y{y:03d}.json"
        wanted.add(name)
        (FONT / name).write_bytes(font_json(y).encode("ascii"))
    for stale in FONT.glob("y*.json"):
        if stale.name not in wanted:
            stale.unlink()
    print(f"wrote {len(wanted)} fonts and {2 + 2 * len(HEIGHTS)} textures")


if __name__ == "__main__":
    sys.exit(main())
