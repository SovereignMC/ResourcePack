#!/usr/bin/env python3
"""Generates the fishing reel minigame HUD ("Tide Window") font `sovereignmc:fishing/reel` and its textures.

Contract: tools/generate/fishing/REEL_HUD.md (code points, cells, ascents, colours; change both together).
Usage: python3 tools/generate/fishing/reel_hud.py [--pack-dir .] [--preview PNG]. Deterministic and idempotent.

Every cell carries an alpha-1 width-pin pixel in its last column, bottom row, so a glyph's advance is its cell
width + 1 whatever the ink. Same-size cells share one sheet (one provider), so the font has 11 providers.
"""
import argparse
import json
import sys
from pathlib import Path

from PIL import Image

WHITE = (255, 255, 255, 255)
PIN = (255, 255, 255, 1)
JUMP_RIGHT_BASE, JUMP_LEFT_BASE, BAND_PX = 0xE700, 0xE740, 1024

RIM = (0xCF, 0xE6, 0xF2, 255)
WATER, WATER_TOP, SEABED = (0x12, 0x3E, 0x66, 255), (0x1A, 0x52, 0x85, 255), (0x0C, 0x2C, 0x48, 255)
WEED, SPARKLE = (0x2E, 0x7A, 0x4A, 255), (0x6F, 0xB0, 0xE0, 255)
FISH_IN = ((0xF5, 0x9A, 0x3C, 255), (0xC9, 0x70, 0x2A, 255))
FISH_OUT = ((0xFF, 0x5A, 0x4A, 255), (0xB8, 0x3A, 0x30, 255))
EYE = (0x10, 0x14, 0x18, 255)
BUBBLE = (0x9F, 0xD8, 0xF5, 255)
MESH_ALPHA = 140
CLEAT = (0x9A, 0xA3, 0xAD, 255)
ROPE_CALM, ROPE_FRAY, ROPE_BREAK = (0xE8, 0xE2, 0xD0, 255), (0xE6, 0xC2, 0x3C, 255), (0xFF, 0x5A, 0x4A, 255)
BUCKET, BUCKET_IN = (0x8A, 0x92, 0x9C, 255), (0x2B, 0x31, 0x38, 255)
BUCKET_WATER, BUCKET_SURFACE = (0x3D, 0x8F, 0xD0, 255), (0x8C, 0xC8, 0xF0, 255)

PORT_W, PORT_H = 154, 20
FISH_W, FISH_H = 13, 7
MESH_WIDTHS = [1, 2, 4, 8, 16, 32, 64]

FISH_BODY = [
    "....XXXX.....",
    "X..XXXXXXX...",
    "XX.XXXXXXXXX.",
    "XXXXXXXXXOXXX",
    "XX.XXXXXXXXX.",
    "X..XXXXXXX...",
    "....XXXX.....",
]
WEEDS = [(20, 4), (22, 6), (106, 3), (135, 5)]  # interior x, height


def pin(img, ox, oy, w, h):
    img.putpixel((ox + w - 1, oy + h - 1), PIN) if img.getpixel((ox + w - 1, oy + h - 1))[3] == 0 else None


def porthole(frame):
    img = Image.new("RGBA", (PORT_W, PORT_H), (0, 0, 0, 0))
    for y in range(PORT_H):
        for x in range(PORT_W):
            img.putpixel((x, y), RIM)
    for x, y in ((0, 0), (1, 0), (0, 1)):  # stepped 2 px corners, mirrored to all four
        for cx in (x, PORT_W - 1 - x):
            for cy in (y, PORT_H - 1 - y):
                img.putpixel((cx, cy), (0, 0, 0, 0))
    for y in range(16):
        c = WATER_TOP if y < 5 else SEABED if y >= 14 else WATER
        for x in range(150):
            img.putpixel((2 + x, 2 + y), c)
    for wx, wh in WEEDS:
        for k in range(wh):
            img.putpixel((2 + wx, 2 + 13 - k), WEED)
    for x in range(150):  # surface sparkle: 3 on / 3 off, moved 2 px per frame
        if (x + 2 * frame) % 6 < 3:
            img.putpixel((2 + x, 2), SPARKLE)
    pin(img, 0, 0, PORT_W, PORT_H)
    return img


def fish(palette, left, tail_b):
    body, shade = palette
    img = Image.new("RGBA", (FISH_W, FISH_H), (0, 0, 0, 0))
    for y, row in enumerate(FISH_BODY):
        for x, ch in enumerate(row):
            if ch == ".":
                continue
            if tail_b and x == 0 and y in (1, 5):
                continue
            c = EYE if ch == "O" else shade if (y >= 5 or (x == 0)) else body
            img.putpixel((x, y), c)
    if left:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    pin(img, 0, 0, FISH_W, FISH_H)
    return img


def post():
    img = Image.new("RGBA", (2, 16), WHITE)
    return img


def mesh(w):
    img = Image.new("RGBA", (w, 16), (0, 0, 0, 0))
    for y in range(16):
        for x in range(w):
            if y == 0:
                img.putpixel((x, y), WHITE)
            elif (x + y) % 4 == 0 or (x - y) % 4 == 0:
                img.putpixel((x, y), (255, 255, 255, MESH_ALPHA))
    pin(img, 0, 0, w, 16)
    return img


def bubble():
    img = Image.new("RGBA", (3, 3), (0, 0, 0, 0))
    for y in range(3):
        for x in range(3):
            if (x, y) != (1, 1):
                img.putpixel((x, y), BUBBLE)
    pin(img, 0, 0, 3, 3)
    return img


def rope(state):
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    col = (ROPE_CALM, ROPE_FRAY, ROPE_BREAK)[state]
    thin = {7, 8} if state == 2 else set()  # visible thin section of a breaking rope
    for i in range(12):  # bottom-left (2,13) to top-right (13,2)
        x, y = 2 + i, 13 - i
        img.putpixel((x, y), col)
        if i not in thin:
            img.putpixel((x + 1, y), col)
    for x, y in ((1, 1), (2, 1), (3, 1), (1, 2), (2, 2), (3, 2), (2, 3)):  # cleat, top-left
        img.putpixel((x, y), CLEAT)
    strays = [(5, 6), (10, 9)] if state == 1 else [(4, 6), (9, 10), (7, 4), (11, 7), (6, 9)] if state == 2 else []
    for x, y in strays:
        img.putpixel((x, y), col)
    pin(img, 0, 0, 16, 16)
    return img


def bucket(level):
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for x in range(2, 14):
        img.putpixel((x, 3), BUCKET)
        img.putpixel((x, 14), BUCKET)
    for y in range(3, 15):
        img.putpixel((2, y), BUCKET)
        img.putpixel((13, y), BUCKET)
    for y in range(4, 14):
        for x in range(3, 13):
            img.putpixel((x, y), BUCKET_IN)
    for k in range(level):
        y = 13 - k
        for x in range(3, 13):
            img.putpixel((x, y), BUCKET_SURFACE if k == level - 1 else BUCKET_WATER)
    if level == 10:  # fish tail sticking out of the top
        o, d = FISH_IN
        for x, y, c in ((6, 2, o), (7, 2, o), (5, 1, o), (8, 1, o), (4, 0, o), (9, 0, d), (6, 1, d), (7, 1, d)):
            img.putpixel((x, y), c)
    pin(img, 0, 0, 16, 16)
    return img


def sheet(cells):
    """cells: list of equal-size RGBA images -> one horizontal sheet."""
    w, h = cells[0].size
    img = Image.new("RGBA", (w * len(cells), h), (0, 0, 0, 0))
    for i, c in enumerate(cells):
        assert c.size == (w, h)
        img.paste(c, (i * w, 0))
    return img


def build():
    """Returns [(file name, sheet image, cell height, ascent, chars, tile images)] in provider order."""
    out = []
    fishes = [fish(p, left, b) for p in (FISH_IN, FISH_OUT) for left in (False, True) for b in (False, True)]
    # E010..E013 right-A, right-B, left-A, left-B (in-zone), E014..E017 the same, red; that is the loop order above
    groups = [
        ("porthole", [porthole(f) for f in range(3)], -12, [0xE000 + i for i in range(3)]),
        ("fish", fishes, -18, [0xE010 + i for i in range(4)] + [0xE014 + i for i in range(4)]),
        ("w2", [post(), post(), mesh(2)], -14, [0xE020, 0xE021, 0xE031]),
        ("mesh1", [mesh(1)], -14, [0xE030]),
        ("mesh4", [mesh(4)], -14, [0xE032]),
        ("mesh8", [mesh(8)], -14, [0xE033]),
        ("icons", [rope(s) for s in range(3)] + [bucket(n) for n in range(11)] + [mesh(16)], -14,
         [0xE050 + i for i in range(3)] + [0xE060 + i for i in range(11)] + [0xE034]),
        ("mesh32", [mesh(32)], -14, [0xE035]),
        ("mesh64", [mesh(64)], -14, [0xE036]),
        ("bubble", [bubble()], -14, [0xE040]),
    ]
    for name, cells, ascent, cps in groups:
        assert len(cells) == len(cps)
        out.append((f"{name}.png", sheet(cells), cells[0].size[1], ascent, "".join(map(chr, cps)), cells))
    return out


def font_json(groups):
    providers = [{"type": "bitmap", "file": f"sovereignmc:font/fishing/reel/{n}", "ascent": a, "height": h,
                  "chars": [chars]} for n, _, h, a, chars, _ in groups]
    adv = {}
    for b in range(1, 16):
        adv[chr(JUMP_RIGHT_BASE + b)] = BAND_PX * b
        adv[chr(JUMP_LEFT_BASE + b)] = -BAND_PX * b
    providers.append({"type": "space", "advances": adv})
    lines = [json.dumps(p, ensure_ascii=True, separators=(",", ":")) for p in providers]
    return '{"providers":[\n' + ",\n".join(lines) + "\n]}\n"


def preview(groups, path):
    S = 4
    tiles = {}
    for _, _, _, _, chars, cells in groups:
        for ch, im in zip(chars, cells):
            tiles[ord(ch)] = im
    bg = (40, 44, 52, 255)
    cps = sorted(tiles)
    W, y, x, rowh = 1000, 4, 4, 0
    sheet_img = Image.new("RGBA", (W, 2400), bg)
    for cp in cps:
        im = tiles[cp].resize((tiles[cp].width * S, tiles[cp].height * S), Image.NEAREST)
        if x + im.width + 8 > W:
            x, y, rowh = 4, y + rowh + 8, 0
        sheet_img.alpha_composite(im, (x, y))
        x += im.width + 8
        rowh = max(rowh, im.height)
    sheet_img = sheet_img.crop((0, 0, W, y + rowh + 8))
    # composed frame, HUD px with x from the left edge (-97) and y from top 19
    frame = Image.new("RGBA", (194, 24), bg)

    def put(cp, x, top, tint=None):
        im = tiles[cp].copy()
        if tint:
            px = im.load()
            for j in range(im.height):
                for i in range(im.width):
                    r, g, b, a = px[i, j]
                    if a > 1:
                        px[i, j] = (r * tint[0] // 255, g * tint[1] // 255, b * tint[2] // 255, a)
        frame.alpha_composite(im, (x + 97, top - 19))

    put(0xE000, -77, 19)
    zx, zw = -75 + 40, 60
    rem, x0 = zw, zx
    for w, cp in sorted(zip(MESH_WIDTHS, range(0xE030, 0xE037)), reverse=True):
        while rem >= w:
            put(cp, x0, 21, (0xF4, 0xEE, 0xDC))
            x0, rem = x0 + w, rem - w
    put(0xE020, zx, 21, (0xF4, 0xEE, 0xDC))
    put(0xE021, zx + zw - 2, 21, (0xF4, 0xEE, 0xDC))
    for bx, by in ((-55, 2), (-3, 6), (49, 10)):
        put(0xE040, bx, 21 + by)
    put(0xE010, zx + 20, 25)
    put(0xE014, -75 + 100, 25)
    put(0xE051, -97, 21)
    put(0xE066, 81, 21)
    frame = frame.resize((194 * S, 24 * S), Image.NEAREST)
    out = Image.new("RGBA", (max(W, frame.width) + 8, sheet_img.height + frame.height + 24), bg)
    out.alpha_composite(sheet_img, (0, 0))
    out.alpha_composite(frame, (4, sheet_img.height + 8))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    out.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack-dir", default=".")
    ap.add_argument("--preview")
    args = ap.parse_args()
    root = Path(args.pack_dir)
    tex = root / "assets/sovereignmc/textures/font/fishing/reel"
    groups = build()
    tex.mkdir(parents=True, exist_ok=True)
    names = set()
    for n, img, *_ in groups:
        img.save(tex / n, optimize=False, compress_level=9)
        names.add(n)
    for stale in tex.glob("*.png"):
        if stale.name not in names:
            stale.unlink()
    font = root / "assets/sovereignmc/font/fishing/reel.json"
    font.parent.mkdir(parents=True, exist_ok=True)
    font.write_bytes(font_json(groups).encode("ascii"))
    if args.preview:
        preview(groups, args.preview)
    print(f"wrote {len(groups) + 1} providers, {len(names)} textures")


if __name__ == "__main__":
    sys.exit(main())
