#!/usr/bin/env python3
"""Generates the starter protection HUD ("Fuse") font `sovereignmc:protection/fuse` and its textures.

Contract: tools/generate/protection/FUSE_HUD.md (code points, cells, ascents, colours; change both together).
Usage: python3 tools/generate/protection/fuse_hud.py [--pack-dir .] [--preview PNG]. Deterministic and idempotent.

Every cell advances by its width + 1: transparent cells carry an alpha-1 width-pin pixel in their last column,
bottom row, and the rope cells are fully opaque. All rope widths cut the same 64 px strip (one wave period),
so their seven providers share rope.png.
"""
import argparse
import json
import math
import sys
from pathlib import Path

from PIL import Image

CLEAR = (0, 0, 0, 0)
PIN = (255, 255, 255, 1)
JUMP_RIGHT_BASE, JUMP_LEFT_BASE, BAND_PX = 0xE700, 0xE740, 1024

RIM = (0xCF, 0xE6, 0xF2, 255)
DARK, FLOOR = (0x1B, 0x23, 0x2C, 255), (0x11, 0x16, 0x1C, 255)
ASH = (0x57, 0x50, 0x4A, 255)
STRAND, ROPE_LIGHT, ROPE_UNDER = (0x8A, 0x6A, 0x3C, 255), (0xE8, 0xD2, 0xA0, 255), (0xB8, 0x96, 0x5A, 255)
SPARK_RED, SPARK_ORANGE = (0xFF, 0x5A, 0x4A, 255), (0xF5, 0x9A, 0x3C, 255)
SPARK_CORE, EMBER = (0xFF, 0xF3, 0xC0, 255), (0xFF, 0xE2, 0x7A, 255)

FRAME_W, FRAME_H = 154, 20
TRACK_W, TRACK_H = 150, 16
ROPE_TOP, ROPE_H, PERIOD = 7, 4, 64
ROPE_WIDTHS = [1, 2, 4, 8, 16, 32, 64]
ROPE_BASE, ROPE_BLOCK = 0xE100, 0x80
SPARK_SIZE, SPARK_C = 13, 6

KEG = [
    "................",
    "...HHHHHHHHHH...",
    "..WWWWWWWWWWWW..",
    "..IIIIIIIIIIII..",
    ".WWWWWWWWWWWWWW.",
    ".WWVWWWWWWWVWWW.",
    ".WWVWWKKKKWVWWW.",
    ".WWVWKKKKKKVWWW.",
    ".WWVWKOKKOKVWWW.",
    ".WWVWKKKKKKVWWW.",
    ".WWVWWKKKKWVWWW.",
    ".WWWWWWWWWWWWWW.",
    "..IIIIIIIIIIII..",
    "..WWWWWWWWWWWW..",
    "...HHHHHHHHHH...",
    "................",
]
KEG_PALETTE = {"H": (0x5A, 0x3A, 0x1E, 255), "W": (0xA8, 0x68, 0x3A, 255), "V": (0x7A, 0x4A, 0x26, 255),
               "I": (0x8A, 0x92, 0x9C, 255), "K": (0x1B, 0x15, 0x12, 255), "O": SPARK_RED}
KEG_GLOW_PALETTE = {**KEG_PALETTE, "H": (0xC9, 0x70, 0x2A, 255), "I": SPARK_ORANGE,
                    "K": (0x7A, 0x2A, 0x14, 255), "O": SPARK_CORE}

SHIELD = [
    "..SSSSSSSSSSSS..",
    ".SLLLLLLDDDDDDS.",
    ".SLLLLLLDDDDDDS.",
    ".SLLLLLLDDDDDDS.",
    ".SLLLLLLDDDDDDS.",
    ".SLLLLLLDDDDDDS.",
    ".SLLLLLLDDDDDDS.",
    ".SDDDDDDLLLLLLS.",
    ".SDDDDDDLLLLLLS.",
    "..SDDDDDLLLLLS..",
    "..SDDDDDLLLLLS..",
    "...SDDDDLLLLS...",
    "....SDDDLLLS....",
    ".....SDDLLS.....",
    "......SDLS......",
    ".......SS.......",
]
SHIELD_PALETTE = {"S": RIM, "L": (0x6F, 0xB0, 0xE0, 255), "D": (0x1A, 0x52, 0x85, 255)}


def wave(x):
    v = 2 * math.sin(2 * math.pi * x / PERIOD)
    return int(math.copysign(math.floor(abs(v) + 0.5), v))


def pin(img):
    corner = (img.width - 1, img.height - 1)
    if img.getpixel(corner)[3] == 0:
        img.putpixel(corner, PIN)
    return img


def art(rows, palette):
    img = Image.new("RGBA", (len(rows[0]), len(rows)), CLEAR)
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                img.putpixel((x, y), palette[ch])
    return pin(img)


def frame():
    img = Image.new("RGBA", (FRAME_W, FRAME_H), RIM)
    for x, y in ((0, 0), (1, 0), (0, 1)):  # stepped 2 px corners, mirrored to all four
        for cx in (x, FRAME_W - 1 - x):
            for cy in (y, FRAME_H - 1 - y):
                img.putpixel((cx, cy), CLEAR)
    for y in range(TRACK_H):
        for x in range(TRACK_W):
            img.putpixel((2 + x, 2 + y), FLOOR if y == TRACK_H - 1 else DARK)
    for x in range(TRACK_W):
        if x % 3:
            img.putpixel((2 + x, 2 + ROPE_TOP + wave(x) + 1 + x % 2), ASH)
    return pin(img)


def rope_strip():
    """One wave period of burning-side rope on an opaque track background; every rope cell is a slice of it."""
    img = Image.new("RGBA", (PERIOD, TRACK_H), DARK)
    for x in range(PERIOD):
        img.putpixel((x, TRACK_H - 1), FLOOR)
        for j in range(ROPE_H):
            c = STRAND if (x + j) % 4 == 0 else ROPE_UNDER if j == ROPE_H - 1 else ROPE_LIGHT
            img.putpixel((x, ROPE_TOP + wave(x) + j), c)
    return img


def spark(n):
    img = Image.new("RGBA", (SPARK_SIZE, SPARK_SIZE), CLEAR)
    c = SPARK_C
    img.paste(SPARK_RED, (c - 2, c - 1, c + 3, c + 3))
    img.paste(SPARK_ORANGE, (c - 1, c - 2, c + 2, c + 4))
    img.paste(SPARK_CORE, (c, c, c + 2, c + 2))
    for i in range(5):  # embers circle the body, one radian per frame
        a = i * 1.7 + n
        img.putpixel((c + round(math.cos(a) * (4 + i % 2)), c + round(math.sin(a) * 5)), EMBER)
    return pin(img)


def sheet(cells):
    """cells: list of equal-size RGBA images -> one horizontal sheet."""
    w, h = cells[0].size
    img = Image.new("RGBA", (w * len(cells), h), CLEAR)
    for i, c in enumerate(cells):
        assert c.size == (w, h)
        img.paste(c, (i * w, 0))
    return img


def build():
    """Returns [(file name, sheet image, cell height, ascent, chars, tile images)] in provider order."""
    strip = rope_strip()
    groups = [
        ("frame", [frame()], -111, [0xE000]),
        ("keg", [art(KEG, KEG_PALETTE), art(KEG, KEG_GLOW_PALETTE)], -113, [0xE010, 0xE011]),
        ("shield", [art(SHIELD, SHIELD_PALETTE)], -113, [0xE020]),
        ("spark", [spark(n) for n in range(4)], -113, [0xE030 + n for n in range(4)]),
    ]
    for k, w in enumerate(ROPE_WIDTHS):
        cells = [strip.crop((i * w, 0, (i + 1) * w, TRACK_H)) for i in range(PERIOD // w)]
        groups.append(("rope", cells, -113, [ROPE_BASE + ROPE_BLOCK * k + i for i in range(len(cells))]))
    out = []
    for name, cells, ascent, cps in groups:
        assert len(cells) == len(cps)
        out.append((f"{name}.png", sheet(cells), cells[0].size[1], ascent, "".join(map(chr, cps)), cells))
    return out


def font_json(groups):
    providers = [{"type": "bitmap", "file": f"sovereignmc:font/protection/fuse/{n}", "ascent": a, "height": h,
                  "chars": [chars]} for n, _, h, a, chars, _ in groups]
    adv = {}
    for b in range(1, 16):
        adv[chr(JUMP_RIGHT_BASE + b)] = BAND_PX * b
        adv[chr(JUMP_LEFT_BASE + b)] = -BAND_PX * b
    providers.append({"type": "space", "advances": adv})
    lines = [json.dumps(p, ensure_ascii=True, separators=(",", ":")) for p in providers]
    return '{"providers":[\n' + ",\n".join(lines) + "\n]}\n"


def preview(groups, path):
    """All glyphs, then composed bars following the contract's drawing rules (without the text label)."""
    S = 4
    tiles = {}
    for _, _, _, _, chars, cells in groups:
        for ch, im in zip(chars, cells):
            tiles[ord(ch)] = im
    bg = (0x28, 0x30, 0x3A, 255)
    left, first_top, width, height = -97, 118, 194, 22

    def compose(p, tick, glow):
        img = Image.new("RGBA", (width, height), bg)

        def put(cp, x, top):
            img.alpha_composite(tiles[cp], (x - left, top - first_top))

        e = math.ceil(max(0.0, min(1.0, p)) * TRACK_W)
        put(0xE000, -77, 118)
        start = 0
        for k, w in reversed(list(enumerate(ROPE_WIDTHS))):
            while e - start >= w:
                put(ROPE_BASE + ROPE_BLOCK * k + start % PERIOD // w, -75 + start, 120)
                start += w
        c = max(2, min(TRACK_W - 3, e))
        put(0xE030 + tick // 4 % 4, -75 + c - SPARK_C, 120 + 2 + wave(c))
        put(0xE011 if glow else 0xE010, -97, 120)
        put(0xE020, 81, 120)
        return img.resize((width * S, height * S), Image.NEAREST)

    bars = [compose(*a) for a in ((1.0, 0, False), (0.585, 4, False), (0.4, 8, False), (0.015, 12, True),
                                  (0.001, 0, True))]
    W, x, y, rowh = max(bars[0].width + 8, 900), 4, 4, 0
    glyphs = Image.new("RGBA", (W, 2400), bg)
    for cp in sorted(tiles):
        im = tiles[cp].resize((tiles[cp].width * S, tiles[cp].height * S), Image.NEAREST)
        if x + im.width + 8 > W:
            x, y, rowh = 4, y + rowh + 8, 0
        glyphs.alpha_composite(im, (x, y))
        x += im.width + 8
        rowh = max(rowh, im.height)
    glyphs = glyphs.crop((0, 0, W, y + rowh + 8))
    out = Image.new("RGBA", (W, glyphs.height + len(bars) * (bars[0].height + 8) + 8), bg)
    out.alpha_composite(glyphs, (0, 0))
    for i, bar in enumerate(bars):
        out.alpha_composite(bar, (4, glyphs.height + 8 + i * (bar.height + 8)))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack-dir", default=".")
    ap.add_argument("--preview")
    args = ap.parse_args()
    root = Path(args.pack_dir)
    tex = root / "assets/sovereignmc/textures/font/protection/fuse"
    groups = build()
    tex.mkdir(parents=True, exist_ok=True)
    names = set()
    for n, img, *_ in groups:
        img.save(tex / n, optimize=False, compress_level=9)
        names.add(n)
    for stale in tex.glob("*.png"):
        if stale.name not in names:
            stale.unlink()
    font = root / "assets/sovereignmc/font/protection/fuse.json"
    font.parent.mkdir(parents=True, exist_ok=True)
    font.write_bytes(font_json(groups).encode("ascii"))
    if args.preview:
        preview(groups, args.preview)
    print(f"wrote {len(groups) + 1} providers, {len(names)} textures")


if __name__ == "__main__":
    sys.exit(main())
