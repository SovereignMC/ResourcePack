#!/usr/bin/env python3
"""Write the onboarding scene font and its textures (see README.md beside this file).

    python3 tools/generate/onboarding/scene_texture.py [--check]

Input: tools/art/onboarding/earth_source.png, the server's own world map (840x484 crop, Miller cylindrical).
Output (committed, never edit by hand):
    assets/sovereignmc/textures/font/onboarding/scene.png    256x256
    assets/sovereignmc/textures/font/onboarding/anchor.png   1x1, transparent
    assets/sovereignmc/font/onboarding/scene.json
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "tools/art/onboarding/earth_source.png"
TEXTURES = "assets/sovereignmc/textures/font/onboarding"
FONT = "assets/sovereignmc/font/onboarding/scene.json"

# the shader recognises the scene page by this texel (boundary_shaders.py SC_MAGIC)
MAGIC = (0xC3, 0x5A, 0x9E, 0xFF)
SEED = 20261227

# Miller cylindrical fit of the source image, in source px
MILLER_EQUATOR_Y = 263.0
MILLER_CENTRE_X = 420.0

W, H = 1024, 512  # work size, 4x the final 256x128


def reproject(src: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Miller -> equirectangular. Returns (rgb, latitude per pixel); rows outside the source are NaN."""
    sh, sw = src.shape[:2]
    lon = (np.arange(W) + 0.5) / W * 360.0 - 180.0
    lat = 90.0 - (np.arange(H) + 0.5) / H * 180.0
    x = (MILLER_CENTRE_X + lon * sw / 360.0) % sw
    r = sw / (2.0 * np.pi)
    y = MILLER_EQUATOR_Y - 1.25 * r * np.log(np.tan(np.radians(45.0 + 0.4 * lat)))
    xi = np.clip(x.astype(int), 0, sw - 1)
    yi = np.clip(y.astype(int), 0, sh - 1)
    rgb = src[yi][:, xi].astype(np.float64)
    rgb[(y < 0) | (y >= sh - 3)] = np.nan
    return rgb, np.repeat(lat[:, None], W, axis=1)


def blur(a: np.ndarray, radius: float) -> np.ndarray:
    """Gaussian blur of a 0..1 plane, wrapping in x."""
    pad = int(radius * 3) + 1
    wide = np.concatenate([a[:, -pad:], a, a[:, :pad]], axis=1)
    img = Image.fromarray(np.clip(wide * 255.0 + 0.5, 0, 255).astype(np.uint8))
    out = np.asarray(img.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float64) / 255.0
    return out[:, pad:-pad]


def value_noise(rng: np.random.Generator, cells_x: int, cells_y: int, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Value noise on a grid periodic in x; x, y in 0..1."""
    grid = rng.random((cells_y + 2, cells_x))
    gx = x * cells_x
    gy = np.clip(y, 0.0, 1.0) * cells_y
    ix = np.floor(gx).astype(int)
    iy = np.clip(np.floor(gy).astype(int), 0, cells_y)
    fx = gx - ix
    fy = gy - iy
    fx = fx * fx * (3 - 2 * fx)
    fy = fy * fy * (3 - 2 * fy)
    a = grid[iy, ix % cells_x]
    b = grid[iy, (ix + 1) % cells_x]
    c = grid[iy + 1, ix % cells_x]
    d = grid[iy + 1, (ix + 1) % cells_x]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def shrink(a: np.ndarray) -> np.ndarray:
    """4x4 box filter down to 256x128."""
    return a.reshape(128, 4, 256, 4, *a.shape[2:]).mean(axis=(1, 3))


def surface(rgb: np.ndarray, lat: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The day map with a calm ocean, and the water mask."""
    missing = np.isnan(rgb[..., 0])
    rgb = np.where(missing[..., None], 0.0, rgb)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    water = (b > r + 40) & (b > g - 12) & (r < 130) & ~missing
    # beyond the source: sea ice in the north, the ice sheet in the south
    south = missing & (lat < 0)
    north = missing & (lat > 0)
    water = water | north
    land = (~water).astype(np.float64)
    shelf = np.clip(blur(land, 5.0) * 2.2, 0.0, 1.0)[..., None]
    deep = np.array([12.0, 34.0, 74.0])
    shallow = np.array([30.0, 92.0, 128.0])
    sea = deep + (shallow - deep) * shelf
    # keep a trace of the map's own ocean bands
    lum = rgb @ np.array([0.3, 0.55, 0.15])
    sea = sea + np.clip(lum - 80.0, -30.0, 30.0)[..., None] * 0.22 * (~north)[..., None]
    polar = np.clip((np.abs(lat) - 68.0) / 18.0, 0.0, 1.0)[..., None]
    sea = sea + (np.array([150.0, 172.0, 196.0]) - sea) * polar * 0.55
    # land: a touch warmer and brighter than the in-game palette
    ground = np.clip((rgb - 90.0) * 1.08 + 98.0, 0, 255) * np.array([1.04, 1.0, 0.96])
    out = np.where(water[..., None], sea, ground)
    out = np.where(south[..., None], np.array([226.0, 233.0, 242.0]), out)
    return np.clip(out, 0, 255), water.astype(np.float64)


def clouds(rng: np.random.Generator, lat: np.ndarray) -> np.ndarray:
    x = np.repeat(((np.arange(W) + 0.5) / W)[None, :], H, axis=0)
    y = np.repeat(((np.arange(H) + 0.5) / H)[:, None], W, axis=1)
    wx = x + 0.05 * (value_noise(rng, 8, 6, x, y) - 0.5) + 0.02 * (value_noise(rng, 24, 16, x, y) - 0.5)
    wy = y + 0.10 * (value_noise(rng, 7, 5, x, y) - 0.5)
    n = np.zeros_like(x)
    amp, total = 1.0, 0.0
    for octave in range(5):
        k = 2 ** octave
        n += amp * value_noise(rng, 10 * k, 9 * k, wx % 1.0, wy)
        total += amp
        amp *= 0.55
    n /= total
    # storm belts at the equator and the mid latitudes, clearer subtropics
    belts = 0.06 * np.cos(np.radians(lat) * 6.0) - 0.01
    c = np.clip((n + belts - 0.50) / 0.24, 0.0, 1.0)
    return c * c * (3 - 2 * c)


def city_lights(rng: np.random.Generator, water: np.ndarray, lat: np.ndarray) -> np.ndarray:
    land = 1.0 - shrink(water)
    llat = shrink(lat)
    coast = np.clip(1.0 - np.abs(blur(land, 2.0) - 0.55) * 2.0, 0.0, 1.0)
    band = np.exp(-(((llat - 35.0) / 22.0) ** 2)) + 0.45 * np.exp(-(((llat + 15.0) / 22.0) ** 2))
    weight = ((land > 0.5) * (0.15 + coast) * band).ravel()
    weight /= weight.sum()
    out = np.zeros(128 * 256)
    centres = rng.choice(weight.size, size=240, replace=False, p=weight)
    for c in centres:
        cy, cx = divmod(int(c), 256)
        out[c] = max(out[c], 0.65 + 0.35 * rng.random())
        for _ in range(int(rng.integers(0, 14))):
            x = (cx + int(round(rng.normal(0.0, 2.2)))) % 256
            y = min(127, max(0, cy + int(round(rng.normal(0.0, 1.5)))))
            if land[y, x] > 0.5:
                out[y * 256 + x] = max(out[y * 256 + x], 0.2 + 0.5 * rng.random())
    return out.reshape(128, 256)


def texture() -> Image.Image:
    src = np.asarray(Image.open(SOURCE).convert("RGB"))
    rgb, lat = reproject(src)
    day, water = surface(rgb, lat)
    rng = np.random.default_rng(SEED)
    cloud = clouds(rng, lat)
    lights = city_lights(rng, water, lat)
    top = Image.fromarray(np.clip(shrink(day) + 0.5, 0, 255).astype(np.uint8), "RGB")
    top = top.filter(ImageFilter.UnsharpMask(radius=0.8, percent=60, threshold=2))
    low = np.stack([shrink(cloud), lights, shrink(water)], axis=-1)
    out = np.full((256, 256, 4), 255, dtype=np.uint8)
    out[:128, :, :3] = np.asarray(top)
    out[128:, :, :3] = np.clip(low * 255.0 + 0.5, 0, 255).astype(np.uint8)
    out[255, 255] = MAGIC
    return Image.fromarray(out, "RGBA")


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def font() -> str:
    providers = [
        # the scene glyph: its own 256x256 atlas page, top of the quad at GUI y 0 in a dialog title
        {"type": "bitmap", "file": "sovereignmc:font/onboarding/scene.png",
         "height": 256, "ascent": 18, "chars": ["\ue000"]},
        # transparent bounds anchors, placed far off screen (README.md, "Layering")
        {"type": "bitmap", "file": "sovereignmc:font/onboarding/anchor.png",
         "height": 1, "ascent": 1, "chars": ["\ue002"]},
        {"type": "bitmap", "file": "sovereignmc:font/onboarding/anchor.png",
         "height": 1, "ascent": -4078, "chars": ["\ue003"]},
        # Signal pages (signal_texture.py), same quad as the scene glyph
        *({"type": "bitmap", "file": f"sovereignmc:font/onboarding/signal_{name}.png",
           "height": 256, "ascent": 18, "chars": [char]}
          for name, char in (("title", "\ue004"), ("craftbuilder", "\ue005"), ("fisherman", "\ue006"),
                             ("gunslinger", "\ue007"), ("engineer", "\ue008"))),
        {"type": "space", "advances": {
            "\ue001": -257,   # cancels U+E000 exactly
            "\ue010": -2048,  # to the top-left anchor
            "\ue011": 4095,   # on to the bottom-right anchor
            "\ue012": -2049,  # back: E010 E002 E011 E003 E012 has zero net advance
        }},
    ]
    return json.dumps({"providers": providers}, indent=2, ensure_ascii=True) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; fail when committed files differ")
    args = ap.parse_args()
    scene = texture()
    files = {
        f"{TEXTURES}/scene.png": png(scene),
        f"{TEXTURES}/anchor.png": png(Image.new("RGBA", (1, 1), (0, 0, 0, 0))),
        FONT: font().encode(),
    }
    stale = []
    for rel, data in files.items():
        path = ROOT / rel
        if args.check:
            if not path.is_file():
                stale.append(rel)
            elif rel.endswith(".png"):
                # compare pixels: PNG bytes depend on the zlib build
                if Image.open(path).convert("RGBA").tobytes() != Image.open(io.BytesIO(data)).tobytes():
                    stale.append(rel)
            elif path.read_bytes() != data:
                stale.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"wrote {rel}")
    for rel in stale:
        print(f"onboarding-scene: {rel} is stale", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
