#!/usr/bin/env python3
"""Write the glyph pages of the "Signal" opening screens (see README.md beside this file).

    python3 tools/generate/onboarding/signal_texture.py [--check]

Input: tools/art/onboarding/signal/ (flat SVG art, Barlow Condensed under the OFL) and the water mask of
scene_texture.py. Needs numpy, Pillow and rsvg-convert.
Output (committed, never edit by hand): assets/sovereignmc/textures/font/onboarding/signal_*.png, 256x256.

Every plane holds signed distance fields: 128 is the edge, SPREAD texels map to 0 or 255, inside is bright.
The rows used here are repeated in boundary_shaders.py (SG_FS); change both together.
"""
from __future__ import annotations

import argparse
import io
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import scene_texture

ROOT = Path(__file__).resolve().parents[3]
ART = ROOT / "tools/art/onboarding/signal"
OUT = ROOT / scene_texture.TEXTURES

MAGIC = (0xC3, 0x5A, 0x9F, 0xFF)  # one off the scene page's
SPREAD = 4
SS = 8  # supersampling of the shapes before the distance transform
PAD = 4  # texels between a cell's edge and its text
CHUNK = 248  # a string wider than the page continues in the next cell, which repeats the last 8 texels

INK, WHITE = (0x0E, 0x0B, 0x16), (255, 255, 255)
BLACK_ITALIC, SEMIBOLD = "BarlowCondensed-BlackItalic.ttf", "BarlowCondensed-SemiBold.ttf"

# Strings must match SovereignHelp's TradeText: name, hint, what you do, what you get.
TRADES = [
    ("craftbuilder", (0x2B, 0x2B, 0xFF), "Ships and vehicles", "Build ships and trucks, then drive them.",
     "You get a cap, building stock and money."),
    ("fisherman", (0x00, 0xC4, 0xA7), "Catch and sell", "Fish the seas and sell the catch.",
     "You get bait, money and an angler title."),
    ("gunslinger", (0xFF, 0x3B, 0x1F), "Guns and fights", "Shoot, race and hold your ground.",
     "You get ammo, money and an SMG."),
    ("engineer", (0xD9, 0xF2, 0x1C), "Factories and power", "Run mines, furnaces and power plants.",
     "You get iron, steel, parts and money."),
]
# the SVGs are drawn in a 900 px box; the crop keeps the muzzle flash left of x = 0
VIEW = (-45, 0, 930, 640)
ART_ROWS = 176


def reach(inside: np.ndarray) -> np.ndarray:
    """Distance of every pixel to the nearest True pixel, in pixels, capped just above SPREAD texels."""
    n = SPREAD * SS + 1
    cap = float((n + 1) ** 2)
    row = np.where(inside, 0.0, cap).astype(np.float32)
    best = row.copy()
    for d in range(1, n + 1):
        best[:, d:] = np.minimum(best[:, d:], row[:, :-d] + d * d)
        best[:, :-d] = np.minimum(best[:, :-d], row[:, d:] + d * d)
    out = best.copy()
    for d in range(1, n + 1):
        out[d:] = np.minimum(out[d:], best[:-d] + d * d)
        out[:-d] = np.minimum(out[:-d], best[d:] + d * d)
    return np.sqrt(np.minimum(out, cap))


def field(mask: np.ndarray) -> np.ndarray:
    """A supersampled mask -> its distance field as bytes, one texel per SS pixels."""
    d = np.where(mask, reach(~mask) - 0.5, 0.5 - reach(mask)) / SS
    h, w = mask.shape
    d = d.reshape(h // SS, SS, w // SS, SS).mean(axis=(1, 3))
    return np.clip(128.0 + d / SPREAD * 127.0 + 0.5, 0, 255).astype(np.uint8)


def write(plane: np.ndarray, row: int, height: int, text: str, font: str, em: int, chunks: int = 1) -> None:
    """`text` with its left edge at x = PAD and its baseline where line boxes put it, over `chunks` cells."""
    width = 256 + CHUNK * (chunks - 1)
    img = Image.new("L", (width * SS, height * SS), 0)
    face = ImageFont.truetype(str(ART / font), em * SS, layout_engine=ImageFont.Layout.BASIC)
    left, top, right, bottom = face.getbbox(text, anchor="ls")
    baseline = (height - PAD) * SS - max(bottom, int(0.20 * em * SS) if font == SEMIBOLD else 0)
    if right - left > (width - 2 * PAD) * SS or baseline + top < PAD * SS // 2:
        raise SystemExit(f"signal: {text!r} does not fit ({(right - left) / SS:.0f}x{(bottom - top) / SS:.0f})")
    ImageDraw.Draw(img).text((PAD * SS - left, baseline), text, font=face, fill=255, anchor="ls")
    cells = field(np.asarray(img) > 127)
    for i in range(chunks):
        plane[row + i * height:row + (i + 1) * height] = cells[:, i * CHUNK:i * CHUNK + 256]


def finish(planes: list[np.ndarray]) -> Image.Image:
    out = np.full((256, 256, 4), 255, dtype=np.uint8)
    out[..., :3] = np.stack(planes, axis=-1)
    out[255, 255] = MAGIC
    return Image.fromarray(out, "RGBA")


def title() -> Image.Image:
    r, g, b = (np.zeros((256, 256), dtype=np.uint8) for _ in range(3))
    water = np.asarray(scene_texture.texture().convert("RGB"))[128:, :, 2].copy()
    water[127, 255] = water[127, 254]  # the scene page's own magic texel
    r[:128] = 255 - water
    write(r, 128, 38, "One map of the whole Earth.", SEMIBOLD, 24)
    write(r, 166, 36, "Build towns, sail ships, fish and run factories.", SEMIBOLD, 25, 2)
    write(g, 0, 128, "SOVEREIGN", BLACK_ITALIC, 122, 2)
    write(b, 0, 80, "Start", BLACK_ITALIC, 90)
    return finish([r, g, b])


def poster(index: int) -> Image.Image:
    name, ground, hint, does, gets = TRADES[index]
    r, g, b = (np.zeros((256, 256), dtype=np.uint8) for _ in range(3))
    svg = (ART / f"{name}.svg").read_text()
    head, body = svg.split(">", 1)
    body = body.rsplit("</svg>", 1)[0]
    w, h = 256 * SS, ART_ROWS * SS
    x, y, vw, _ = VIEW
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
           f'viewBox="{x} {y} {vw} {vw * ART_ROWS / 256}">{body}</svg>')
    png = subprocess.run(["rsvg-convert", "-b", "#%02x%02x%02x" % ground], input=svg.encode(),
                         stdout=subprocess.PIPE, check=True).stdout
    rgb = np.asarray(Image.open(io.BytesIO(png)).convert("RGB")).astype(int)
    near = np.stack([np.abs(rgb - np.array(c)).sum(axis=-1) for c in (ground, INK, WHITE)]).argmin(axis=0)
    r[:ART_ROWS] = field(near != 0)
    g[:ART_ROWS] = field(near == 2)
    write(r, 176, 36, "Finished", SEMIBOLD, 26)
    write(g, 176, 36, "Not available now", SEMIBOLD, 26)
    if index == 0:
        write(r, 212, 43, "PICK YOUR TRADE", BLACK_ITALIC, 38)
        write(g, 212, 43, "You can learn the others later.", SEMIBOLD, 23)
    write(b, 0, 60, name.upper(), BLACK_ITALIC, 45)
    write(b, 60, 36, hint, SEMIBOLD, 26)
    write(b, 96, 38, does, SEMIBOLD, 28, 2)
    write(b, 172, 38, gets, SEMIBOLD, 28, 2)
    return finish([r, g, b])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; fail when committed files differ")
    args = ap.parse_args()
    pages = {"signal_title": title()} | {f"signal_{t[0]}": poster(i) for i, t in enumerate(TRADES)}
    stale = 0
    for name, img in pages.items():
        path = OUT / f"{name}.png"
        if not args.check:
            path.write_bytes(scene_texture.png(img))
            print(f"wrote {path.relative_to(ROOT)}")
        elif not path.is_file() or Image.open(path).convert("RGBA").tobytes() != img.tobytes():
            print(f"onboarding-signal: {path.relative_to(ROOT)} is stale", file=sys.stderr)
            stale = 1
    return stale


if __name__ == "__main__":
    sys.exit(main())
