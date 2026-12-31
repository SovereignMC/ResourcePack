#!/usr/bin/env python3
"""Write the Tutorial Book item and the "Open your Tutorial Book" screen prompt of SovereignHelp (see README.md).

    python3 tools/generate/onboarding/tutorial_book.py [--client-jar JAR] [--check]

The client jar is only read for vanilla's ascii.png. Output (committed, never edit by hand):
    assets/minecraft/items/book.json                                  vanilla book + the tutorial book
    assets/sovereignmc/models/item/onboarding/tutorial_book.json      slot icon
    assets/sovereignmc/models/item/onboarding/tutorial_book_held.json 3D book (hand, ground, item frame, head)
    assets/sovereignmc/textures/item/onboarding/tutorial_book.png     16 frames, the globe turns (+ .mcmeta)
    assets/sovereignmc/textures/item/onboarding/tutorial_book_held.png
    assets/sovereignmc/textures/font/onboarding/tutorial_prompt.png   11 glyphs of 148x124
    assets/sovereignmc/font/tutorial_prompt.json
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
NS = "assets/sovereignmc"
ID = "sovereignmc:tutorial_book"  # custom model data string, SovereignHelp TutorialBook
DEFAULT_JAR = Path.home() / ".minecraft/versions/1.21.11/1.21.11.jar"

INK, NAVY, NAVY_HI, NAVY_LO, SPINE = "17181c", "1d3a78", "3358a4", "142852", "274a8f"
GOLD, BRASS = "f7cf52", "b9791f"

LAND = ["....LL......LLL.", "..LLLLL...LLLLLL", "..LLLL....LLLLL.", "...LL......LLLL.",
        "....LL.....LLL..", "....LLL.....L.L.", "....LL......L..L", ".WWWWWW.WWWWWWW."]
SPAN = [(2, 5), (1, 6), (0, 7), (0, 7), (0, 7), (0, 7), (1, 6), (2, 5)]
SEA = {"L": ("62b84a", "3b8038"), "W": ("ffffff", "b9cbe0"), ".": ("3f9be0", "2468b4")}

# prompt glyph: drawn in a SUBTITLE (scale 2, first line at GUI centre + 5 units), so half its size in font units
PW, PH = 148, 124
FONT_HEIGHT = PH // 2
FONT_ASCENT = 48  # top at 72 GUI px above the centre: clears the quest line at 427x240


def rgb(c: str) -> tuple[int, int, int]:
    return int(c[:2], 16), int(c[2:4], 16), int(c[4:], 16)


def dot(im: Image.Image, x: int, y: int, c: str) -> None:
    im.putpixel((x, y), (*rgb(c), 255))


def put(im: Image.Image, x: int, y: int, rows: list[str], pal: dict[str, str]) -> None:
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch != ".":
                dot(im, x + i, y + j, pal[ch])


# ---- the 16x16 icon ----

def icon(turn: int) -> Image.Image:
    im = Image.new("RGBA", (16, 16))
    for y in range(16):
        for x in range(1, 15):
            if not (x in (1, 14) and y in (0, 15)):
                dot(im, x, y, INK)
    for y in range(1, 13):
        dot(im, 2, y, SPINE)
        dot(im, 3, y, NAVY_LO)
        for x in range(4, 14):
            dot(im, x, y, NAVY_HI if y == 1 else NAVY_LO if y == 12 else NAVY)
    dot(im, 2, 13, NAVY_LO)
    for x in range(3, 14):
        dot(im, x, 13, "f4efe0" if x % 3 else "c9c2ae")
    for x in range(2, 14):
        dot(im, x, 14, NAVY_LO)
    for x in (4, 13):
        dot(im, x, 1, GOLD)
        dot(im, x, 12, GOLD)
    for y in (3, 10):
        dot(im, 2, y, GOLD)
        dot(im, 3, y, BRASS)
    put(im, 6, 2, ["G.GG.G", "gGGGGg"], {"G": GOLD, "g": BRASS})
    for y, (a, b) in enumerate(SPAN):
        for x in range(a, b + 1):
            c = LAND[y][(x + turn) % 16]
            glint = c == "." and (x, y) in ((2, 1), (1, 2))
            dot(im, 5 + x, 4 + y, "9ad4ff" if glint else SEA[c][x + y > 9])
    return im


def cover() -> Image.Image:
    """The front cover without its outline and page edge, 12x14."""
    a, f = icon(0), Image.new("RGBA", (12, 14))
    for y, row in enumerate([1, 2, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 11, 12]):
        f.paste(a.crop((2, row, 14, row + 1)), (0, y))
    for x in range(2, 12):
        dot(f, x, 1, NAVY)
    return f


# ---- the held model ----

def held_texture() -> Image.Image:
    """32x32: cover (0,0), plain board (12,0), spine (24,0) 4 wide, page edges (0,16) and (16,16)."""
    im = Image.new("RGBA", (32, 32))
    im.paste(cover(), (0, 0))
    for y in range(14):
        for x in range(12):
            edge = x in (0, 11) or y in (0, 13)
            corner = x in (0, 11) and y in (0, 13)
            dot(im, 12 + x, y, GOLD if corner else NAVY_HI if edge else NAVY)
        for x in range(4):
            dot(im, 24 + x, y, GOLD if y in (3, 10) else SPINE)
    for y in range(13):
        for x in range(4):
            dot(im, x, 16 + y, "f4efe0" if x % 2 else "cfc7b0")  # fore edge
    for y in range(4):
        for x in range(12):
            dot(im, 16 + x, 16 + y, "f4efe0" if y % 2 else "cfc7b0")  # head and tail
    return im


def held_model() -> dict:
    def face(u0: float, v0: float, u1: float, v1: float) -> dict:
        return {"uv": [u0 / 2, v0 / 2, u1 / 2, v1 / 2], "texture": "#book"}

    def board(z: int, outer: str) -> dict:
        inner = "north" if outer == "south" else "south"
        front = face(0, 0, 12, 14) if outer == "south" else face(12, 0, 24, 14)
        return {"from": [2, 1, z], "to": [14, 15, z + 1], "faces": {
            outer: front, inner: face(13, 1, 23, 13),
            "east": face(12, 0, 13, 14), "west": face(24, 0, 25, 14),
            "up": face(12, 0, 24, 1), "down": face(12, 0, 24, 1)}}

    return {
        "textures": {"book": "sovereignmc:item/onboarding/tutorial_book_held", "particle": "#book"},
        "elements": [
            board(9, "south"), board(6, "north"),
            {"from": [2, 1, 7], "to": [3, 15, 9], "faces": {
                "west": face(25, 0, 27, 14), "east": face(13, 1, 15, 13),
                "up": face(13, 0, 14, 1), "down": face(13, 0, 14, 1)}},
            {"from": [3, 1.5, 7], "to": [13.5, 14.5, 9], "faces": {
                "east": face(0, 16, 2, 29), "up": face(16, 16, 27, 18), "down": face(16, 16, 27, 18)}},
        ],
        # item/generated, except the first person: there the cover faces the player
        "display": {
            "ground": {"translation": [0, 2, 0], "scale": [0.5, 0.5, 0.5]},
            "head": {"rotation": [0, 180, 0], "translation": [0, 13, 7]},
            "thirdperson_righthand": {"translation": [0, 3, 1], "scale": [0.55, 0.55, 0.55]},
            "firstperson_righthand": {"rotation": [-5, -20, 5], "translation": [0, 3.5, 1],
                                      "scale": [0.6, 0.6, 0.6]},
            "fixed": {"rotation": [0, 180, 0]},
        },
    }


# ---- the prompt ----

def turn(ax: float, ay: float) -> np.ndarray:
    cx, sx, cy, sy = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay)
    return np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]) @ np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])


def page_colour(x: float, y: float) -> str:
    u, v = int(x + 5), int(y + 6.5)
    if v == 2 and 2 <= u <= 7:
        return NAVY_HI
    if v in (5, 7, 9, 11) and 2 <= u <= (8 if v % 4 == 1 else 6):
        return "b3a684"
    return "fbf5e2"


def book(opened: bool) -> Image.Image:
    """The held book, ray cast at 64x37 (x right, y down, z to the viewer), closed or with the cover swung open."""
    w, h = 64, 37
    scale, swing, ay, cx = (1.95 * 0.97, 105, -20, 5) if opened else (1.95, 0, -28, 0)
    front = np.array(cover())[:, :, :3]
    view = turn(math.radians(-14), math.radians(ay))
    hinge, still = np.array([-6, 0, 1.0]), np.zeros(3)
    boxes = [("back", (-6, -7, -2), (6, 7, -1), np.eye(3), still),
             ("spine", (-6, -7, -1), (-5, 7, 1), np.eye(3), still),
             ("pages", (-5, -6.5, -1), (5.5, 6.5, 1), np.eye(3), still),
             ("cover", (0, -7, 0), (12, 7, 1), turn(0, math.radians(-swing)), hinge)]
    light = np.array([-0.45, -0.6, 0.66])
    out = np.zeros((h, w, 4), np.uint8)
    for py in range(h):
        for px in range(w):
            o = view.T @ np.array([(px + 0.5 - w / 2 - cx) / scale, (py + 0.5 - h / 2) / scale, 50.0])
            d = view.T @ np.array([0, 0, -1.0])
            near, hit = 1e9, None
            for name, lo, hi, m, at in boxes:
                p0, dd = m.T @ (o - at), m.T @ d
                dd = np.where(abs(dd) < 1e-9, 1e-9, dd)
                a, b = (np.array(lo) - p0) / dd, (np.array(hi) - p0) / dd
                enter = np.minimum(a, b)
                t, k = enter.max(), int(enter.argmax())
                if t <= np.maximum(a, b).min() and t < near:
                    n = np.zeros(3)
                    n[k] = -np.sign(dd[k])
                    near, hit = t, (name, p0 + dd * t, k, n, view @ (m @ n))
            if hit is None:
                continue
            name, p, k, n, normal = hit
            if name == "pages":
                c = page_colour(p[0], p[1]) if k == 2 else "f4efe0" if int((p[2] + 1) * 2) % 2 else "cfc7b0"
            elif name == "cover" and k == 2 and n[2] < 0:
                c = "d9cba4" if 0.8 < p[0] < 11.2 and abs(p[1]) < 6.2 else SPINE
            elif k == 1:
                c = NAVY_HI
            else:
                c = GOLD if int(p[1] + 7) in (3, 11) and name != "back" else SPINE
            col = np.array(rgb(c), float)
            if name == "cover" and k == 2 and n[2] > 0:
                col = front[min(13, max(0, int(p[1] + 7))), min(11, max(0, int(p[0])))].astype(float)
            out[py, px] = [*np.clip(col * (0.72 + 0.36 * max(0, normal @ light)), 0, 255), 255]
    return upscale(outline(Image.fromarray(out)), 2)


def upscale(im: Image.Image, k: int) -> Image.Image:
    return im.resize((im.width * k, im.height * k), Image.Resampling.NEAREST)


def outline(im: Image.Image) -> Image.Image:
    a = np.array(im)
    solid = a[:, :, 3] > 0
    padded, grown = np.pad(solid, 1), np.zeros_like(solid)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            grown |= np.roll(padded, (dy, dx), (0, 1))[1:-1, 1:-1]
    a[grown & ~solid] = [*rgb(INK), 255]
    return Image.fromarray(a)


class Text:
    def __init__(self, jar: Path):
        with zipfile.ZipFile(jar) as z:
            self.sheet = np.array(Image.open(io.BytesIO(z.read("assets/minecraft/textures/font/ascii.png")))
                                  .convert("RGBA"))[:, :, 3] > 0

    def draw(self, text: str, top: str = "fbf0d2", low: str | None = None, scale: int = 1, line: bool = True):
        cells, x = [], 0
        for ch in text:
            if ch == " ":
                x += 4
                continue
            r, c = divmod(ord(ch), 16)
            g = self.sheet[r * 8:r * 8 + 8, c * 8:c * 8 + 8]
            cells.append((x, g))
            x += int(np.flatnonzero(g.any(0)).max()) + 2
        im = Image.new("RGBA", (x + 1, 10))
        for x0, g in cells:
            for j, i in zip(*np.nonzero(g)):
                dot(im, x0 + int(i) + 1, int(j) + 1, low if low and j >= 4 else top)
        im = upscale(im, scale)
        return outline(im) if line else im


def key(text: Text, ch: str) -> Image.Image:
    im = Image.new("RGBA", (15, 16))
    for y in range(16):
        for x in range(15):
            if x in (0, 14) and y in (0, 15):
                continue
            edge = x in (0, 14) or y in (0, 15)
            dot(im, x, y, INK if edge else "a9b2bd" if y > 12 else "ffffff" if y == 1 else "e3e8ee")
    g = text.draw(ch, INK, line=False)
    im.alpha_composite(g, (8 - g.width // 2, 3))
    return im


def mouse() -> Image.Image:
    im = Image.new("RGBA", (13, 18))
    put(im, 0, 0, [".###########."] + ["#WWWWW#RRRRR#"] * 6 + ["#############"] + ["#WWWWWWWWWWW#"] * 6
        + ["#gWWWWWWWWWg#", ".#ggggggggg#.", "..#ggggggg#..", "...#######..."],
        {"#": INK, "W": "e3e8ee", "g": "a9b2bd", "R": GOLD})
    return im


def prompts(text: Text) -> Image.Image:
    """U+E001..E009 hold (hotbar slot 1..9), U+E00A right-click, U+E00B find it in the inventory; top to bottom."""
    closed, opened = book(False), book(True)
    small = text.draw("Open your")
    big = text.draw("TUTORIAL BOOK", "ffe9a6", GOLD, 2)
    big = big.crop(big.getbbox())
    assert big.width == PW, big.width
    rows = [(closed, key(text, str(n)), "Hold the book") for n in range(1, 10)]
    rows += [(opened, mouse(), "Right-click to open"), (closed, key(text, "E"), "Find the book")]
    sheet = Image.new("RGBA", (PW, PH * len(rows)))
    for i, (art, button, words) in enumerate(rows):
        im = Image.new("RGBA", (PW, PH))
        label = text.draw(words)

        def centre(part: Image.Image, y: int) -> None:
            im.alpha_composite(part, ((PW - part.width) // 2, y))

        centre(art, 0)
        if art is opened:
            for x, y, r in ((120, 14, 2), (130, 40, 1), (16, 56, 1)):
                for k in range(-r, r + 1):
                    for a, b in ((k, 0), (0, k)):
                        put(im, x + 2 * a, y + 2 * b, ["##", "##"], {"#": "fff0a8" if abs(k) < r else GOLD})
        centre(small, 75)
        centre(big, 86)
        action = Image.new("RGBA", (button.width + 5 + label.width, max(button.height, label.height)))
        action.alpha_composite(button, (0, (action.height - button.height) // 2))
        action.alpha_composite(label, (button.width + 5, (action.height - label.height) // 2))
        centre(action, 106)
        sheet.paste(im, (0, PH * i))
    return sheet


# ---- output ----

def png(im: Image.Image) -> bytes:
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def js(data: dict) -> bytes:
    return (json.dumps(data, indent=2) + "\n").encode()


def build(jar: Path) -> dict[str, bytes]:
    strip = Image.new("RGBA", (16, 256))
    for i in range(16):
        strip.paste(icon(i), (0, 16 * i))
    item = lambda name: {"type": "minecraft:model", "model": name}
    book_json = {"model": {
        "type": "minecraft:select", "property": "minecraft:custom_model_data", "index": 0,
        "cases": [{"when": ID, "model": {
            "type": "minecraft:select", "property": "minecraft:display_context",
            "cases": [{"when": "gui", "model": item("sovereignmc:item/onboarding/tutorial_book")}],
            "fallback": item("sovereignmc:item/onboarding/tutorial_book_held")}}],
        "fallback": item("minecraft:item/book")}}
    font = {"providers": [{"type": "bitmap", "file": "sovereignmc:font/onboarding/tutorial_prompt.png",
                           "height": FONT_HEIGHT, "ascent": FONT_ASCENT,
                           "chars": [chr(0xE001 + i) for i in range(11)]}]}
    textures = f"{NS}/textures/item/onboarding"
    return {
        "assets/minecraft/items/book.json": js(book_json),
        f"{NS}/models/item/onboarding/tutorial_book.json": js({
            "parent": "minecraft:item/generated",
            "textures": {"layer0": "sovereignmc:item/onboarding/tutorial_book"}}),
        f"{NS}/models/item/onboarding/tutorial_book_held.json": js(held_model()),
        f"{textures}/tutorial_book.png": png(strip),
        f"{textures}/tutorial_book.png.mcmeta": js({"animation": {"frametime": 8}}),
        f"{textures}/tutorial_book_held.png": png(held_texture()),
        f"{NS}/textures/font/onboarding/tutorial_prompt.png": png(prompts(Text(jar))),
        f"{NS}/font/tutorial_prompt.json": js(font),
    }


def same(path: Path, data: bytes) -> bool:
    if not path.exists():
        return False
    if path.suffix != ".png":
        return path.read_bytes() == data
    a, b = Image.open(path).convert("RGBA"), Image.open(io.BytesIO(data)).convert("RGBA")
    return a.size == b.size and a.tobytes() == b.tobytes()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--client-jar", type=Path, default=DEFAULT_JAR)
    ap.add_argument("--check", action="store_true", help="only compare with the committed files")
    args = ap.parse_args()
    files = build(args.client_jar)
    stale = [p for p, data in files.items() if not same(ROOT / p, data)]
    for p in stale:
        if args.check:
            print("stale:", p)
        else:
            (ROOT / p).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / p).write_bytes(files[p])
            print("wrote", p)
    return 1 if args.check and stale else 0


if __name__ == "__main__":
    sys.exit(main())
