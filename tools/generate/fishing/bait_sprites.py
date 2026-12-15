#!/usr/bin/env python3
"""Bait item icons (16x16 RGBA) for the ArgentumRevamped fishing baits.

Writes, per bait id in BAITS:
  assets/argentum/textures/item/bait/<id>.png
  assets/argentum/models/item/bait/<id>.json      (minecraft:item/generated)
  assets/argentum/items/bait/<id>.json            (item model argentum:item/bait/<id>)
Deterministic; run: uv run --no-project --with pillow python tools/generate/fishing/bait_sprites.py [--pack-dir .]
The plugin registers the matching items (item_model argentum:bait/<id>), see ArgentumRevamped BaitItems.
"""
import argparse, json, math, os
from PIL import Image

W = 16
OUTLINE = (24, 18, 20, 255)


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c[:3]) + (255,)


class Canvas:
    def __init__(self):
        self.px = {}

    def blob(self, cx, cy, rx, ry, base, light=1.25, dark=0.7):
        for y in range(W):
            for x in range(W):
                d = ((x + .5 - cx) / rx) ** 2 + ((y + .5 - cy) / ry) ** 2
                if d <= 1:
                    t = (y + .5 - cy) / ry
                    f = light if t < -0.35 else (dark if t > 0.45 else 1.0)
                    self.px[(x, y)] = shade(base, f)

    def dot(self, x, y, c):
        if 0 <= x < W and 0 <= y < W:
            self.px[(x, y)] = c if len(c) == 4 else c + (255,)

    def line_blobs(self, pts, r, base):
        for i, (x, y) in enumerate(pts):
            self.blob(x, y, r, r, base)

    def image(self, outline=True):
        img = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        solid = {k for k, v in self.px.items() if v[3] == 255}
        if outline:
            for (x, y) in list(solid):
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    n = (x + dx, y + dy)
                    if 0 <= n[0] < W and 0 <= n[1] < W and n not in self.px:
                        img.putpixel(n, OUTLINE)
        for k, v in self.px.items():
            img.putpixel(k, v)
        return img


def worm(c):
    pts = [(3.5 + i * 1.3, 8 + 3.2 * math.sin(i * 0.9)) for i in range(9)]
    c.line_blobs(pts, 1.6, (214, 128, 128))
    for i in range(1, 9, 2):
        x, y = pts[i]
        c.dot(int(x), int(y), (176, 92, 100))
    c.dot(int(pts[-1][0]), int(pts[-1][1]) - 1, (30, 20, 20))


def shrimp(c):
    pts = [(11 - 7 * math.sin(i * 0.35), 3 + i * 1.1) for i in range(9)]
    for i, (x, y) in enumerate(pts):
        c.blob(x, y, 2.4 - i * 0.12, 1.9 - i * 0.07, (240, 140, 90))
    c.blob(13, 3, 1.6, 1.6, (250, 160, 100))
    c.dot(13, 2, (20, 20, 24))
    for x, y in ((3, 12), (4, 13), (5, 12)):
        c.dot(x, y, (200, 90, 60))
    c.dot(14, 1, (230, 120, 80)); c.dot(15, 0, (230, 120, 80))


def leech(c):
    pts = [(2.5 + i * 1.4, 8.5 + 2.2 * math.sin(i * 0.7 + 1)) for i in range(9)]
    c.line_blobs(pts, 1.9, (52, 70, 44))
    for i, (x, y) in enumerate(pts):
        c.dot(int(x), int(y) + 1, (96, 112, 60))
        if i % 2 == 0:
            c.dot(int(x), int(y) - 1, (30, 40, 28))
    c.dot(int(pts[-1][0]) + 1, int(pts[-1][1]), (170, 40, 40))


def squid(c):
    c.blob(8, 5, 4.4, 3.6, (186, 120, 214))
    c.blob(8, 7.5, 3.8, 2.0, (150, 90, 190))
    for x in (4, 6, 8, 10, 12):
        for y in range(9, 14):
            c.dot(x + (1 if y % 2 else 0) - (x > 8) * 0, y, (210, 170, 235) if (x + y) % 2 else (170, 110, 205))
    c.dot(6, 6, (255, 255, 255)); c.dot(10, 6, (255, 255, 255))
    c.dot(6, 7, (20, 10, 30)); c.dot(10, 7, (20, 10, 30))


def glowing(c):
    for r, a in ((7.0, 40), (5.8, 70)):
        for y in range(W):
            for x in range(W):
                if (x + .5 - 8) ** 2 + (y + .5 - 8) ** 2 <= r * r:
                    c.px[(x, y)] = (120, 255, 150, a)
    c.blob(8, 8, 3.6, 3.6, (170, 255, 120))
    c.blob(8, 8, 2.0, 2.0, (240, 255, 190))
    c.dot(7, 7, (255, 255, 255))


def magma(c):
    c.blob(8, 8.5, 5.6, 5.0, (70, 34, 28))
    for (x, y) in ((5, 6), (8, 5), (10, 8), (6, 10), (9, 11), (7, 8), (11, 6), (4, 9)):
        c.dot(x, y, (255, 140, 30))
    for (x, y) in ((8, 6), (7, 9), (10, 10), (5, 8)):
        c.dot(x, y, (255, 220, 80))
    c.dot(12, 3, (255, 140, 30)); c.dot(3, 4, (255, 90, 20))


def golden(c):
    pts = [(3.5 + i * 1.3, 8.5 + 3.0 * math.sin(i * 0.9)) for i in range(9)]
    c.line_blobs(pts, 1.6, (240, 196, 60))
    for i in range(0, 9, 2):
        x, y = pts[i]
        c.dot(int(x), int(y) - 1, (255, 240, 150))
    for x, y in ((2, 2), (13, 3), (12, 13)):
        c.dot(x, y, (255, 255, 200)); c.dot(x + 1, y, (255, 230, 120)); c.dot(x - 1, y, (255, 230, 120))
        c.dot(x, y + 1, (255, 230, 120)); c.dot(x, y - 1, (255, 230, 120))


def prismatic(c):
    cols = [(255, 90, 120), (255, 190, 80), (120, 230, 120), (90, 190, 255), (170, 120, 255)]
    for y in range(W):
        for x in range(W):
            if abs(x + .5 - 8) / 5.6 + abs(y + .5 - 8) / 7.2 <= 1:
                i = (x + y) * len(cols) // 24 % len(cols)
                f = 1.2 if y < 7 else (0.75 if y > 10 else 1.0)
                c.px[(x, y)] = shade(cols[i], f)
    c.dot(6, 5, (255, 255, 255)); c.dot(7, 4, (255, 255, 255))


BAITS = {
    "worm_bait": worm, "shrimp_bait": shrimp, "leech_bait": leech, "squid_bait": squid,
    "glowing_bait": glowing, "magma_bait": magma, "golden_bait": golden, "prismatic_bait": prismatic,
}


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=2)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack-dir", default=".")
    ap.add_argument("--sheet", help="write a 8x contact sheet PNG")
    a = ap.parse_args()
    a_dir = os.path.join(a.pack_dir, "assets/argentum")
    sheet = Image.new("RGBA", (W * len(BAITS) * 8, W * 8), (60, 60, 70, 255))
    for n, (bid, fn) in enumerate(BAITS.items()):
        c = Canvas()
        fn(c)
        img = c.image()
        tex = os.path.join(a_dir, "textures/item/bait", bid + ".png")
        os.makedirs(os.path.dirname(tex), exist_ok=True)
        img.save(tex, optimize=False)
        write_json(os.path.join(a_dir, "models/item/bait", bid + ".json"),
                   {"parent": "minecraft:item/generated", "textures": {"layer0": "argentum:item/bait/" + bid}})
        write_json(os.path.join(a_dir, "items/bait", bid + ".json"),
                   {"model": {"type": "minecraft:model", "model": "argentum:item/bait/" + bid}})
        sheet.alpha_composite(img.resize((W * 8, W * 8), Image.NEAREST), (n * W * 8, 0))
    if a.sheet:
        sheet.save(a.sheet)
    print(len(BAITS), "baits")


if __name__ == "__main__":
    main()
