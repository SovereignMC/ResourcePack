#!/usr/bin/env python3
"""Write the spawn globe of SovereignHelp: a voxel sphere and a slim ring (see README.md beside this file).

    python3 tools/generate/onboarding/globe_model.py [--check]

The sphere is at most 160 cube elements inside -16..32 (48 units = 3 blocks before the display's scale). Every
exposed element face gets its own rectangle of one atlas, and every texel is sampled from the Earth in the
direction of that texel from the centre, so the map is not stretched. Source: the same crop as the scene font.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scene_texture import H, SOURCE, W, reproject, surface  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
MODEL = "assets/sovereignmc/models/item/onboarding/globe.json"
RING = "assets/sovereignmc/models/item/onboarding/globe_ring.json"
ITEM = "assets/sovereignmc/items/onboarding/globe.json"
RING_ITEM = "assets/sovereignmc/items/onboarding/globe_ring.json"
TEXTURE = "assets/sovereignmc/textures/item/onboarding/globe.png"
RING_TEXTURE = "assets/sovereignmc/textures/item/onboarding/globe_ring.png"

N = 16            # voxels per axis
V = 3             # model units per voxel
LOW = -16         # model coordinate of voxel 0
DENSITY = 1       # texels per model unit
ATLAS = 512
MAX_ELEMENTS = 160


def sphere() -> np.ndarray:
    c = (np.arange(N) + 0.5) - N / 2
    x, y, z = np.meshgrid(c, c, c, indexing="ij")
    return x * x + y * y + z * z <= (N / 2) ** 2 + 0.6


def surface_voxels(solid: np.ndarray) -> np.ndarray:
    pad = np.pad(solid, 1)
    inner = pad[1:-1, 1:-1, 1:-1].copy()
    for axis in range(3):
        for step in (-1, 1):
            inner &= np.roll(pad, step, axis=axis)[1:-1, 1:-1, 1:-1]
    return solid & ~inner


def boxes(solid: np.ndarray) -> list[tuple[int, int, int, int, int, int]]:
    """Greedy cover of the surface voxels by boxes inside the sphere (hidden interior may overlap)."""
    todo = surface_voxels(solid)
    spans = [(a, b) for a in range(N) for b in range(a + 1, N + 1)]
    out = []

    def table(a: np.ndarray) -> np.ndarray:
        s = np.zeros((N + 1,) * 3, dtype=np.int32)
        s[1:, 1:, 1:] = a.cumsum(0).cumsum(1).cumsum(2)
        return s

    lo = np.array([a for a, _ in spans])
    hi = np.array([b for _, b in spans])
    length = hi - lo
    volume = length[:, None, None] * length[None, :, None] * length[None, None, :]

    def sums(s: np.ndarray) -> np.ndarray:
        d = s[hi] - s[lo]
        d = d[:, hi] - d[:, lo]
        return d[:, :, hi] - d[:, :, lo]

    inside = sums(table(solid)) == volume
    while todo.any():
        gain = np.where(inside, sums(table(todo)) * 1000 - volume, -1)
        i, j, k = np.unravel_index(int(gain.argmax()), gain.shape)
        box = (spans[i][0], spans[j][0], spans[k][0], spans[i][1], spans[j][1], spans[k][1])
        out.append(box)
        todo[box[0]:box[3], box[1]:box[4], box[2]:box[5]] = False
    return out


# face name -> (normal axis, sign). u/v run as Minecraft maps a face's uv rectangle onto the cube.
FACES = {"down": (1, -1), "up": (1, 1), "north": (2, -1), "south": (2, 1), "west": (0, -1), "east": (0, 1)}


def point(face: str, lo, hi, u: float, v: float) -> tuple[float, float, float]:
    """The model-space point at fraction (u, v) of a face's uv rectangle."""
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    ax = x0 + (x1 - x0) * u
    az = z0 + (z1 - z0) * u
    down = y1 - (y1 - y0) * v
    if face == "up":
        return ax, y1, z0 + (z1 - z0) * v
    if face == "down":
        return ax, y0, z1 - (z1 - z0) * v
    if face == "south":
        return ax, down, z1
    if face == "north":
        return x1 - (x1 - x0) * u, down, z0
    if face == "west":
        return x0, down, az
    return x1, down, z1 - (z1 - z0) * u


def exposed(solid: np.ndarray, box, face: str) -> bool:
    axis, sign = FACES[face]
    layer = box[axis + 3] if sign > 0 else box[axis] - 1
    if not 0 <= layer < N:
        return True
    index = [slice(box[i], box[i + 3]) for i in range(3)]
    index[axis] = layer
    return not solid[tuple(index)].all()


def earth() -> np.ndarray:
    src = np.asarray(Image.open(SOURCE).convert("RGB"))
    rgb, lat = reproject(src)
    day, _ = surface(rgb, lat)
    return day


def sample(day: np.ndarray, x: float, y: float, z: float) -> np.ndarray:
    c = LOW + N * V / 2
    x, y, z = x - c, y - c, z - c
    r = math.sqrt(x * x + y * y + z * z) or 1.0
    lat = math.asin(max(-1.0, min(1.0, y / r)))
    lon = math.atan2(x, z)  # 0 faces south (+z), east to the right seen from outside
    px = int((lon / (2 * math.pi) + 0.5) * W) % W
    py = min(H - 1, max(0, int((0.5 - lat / math.pi) * H)))
    # average a small patch: one texel covers several source pixels
    return day[max(0, py - 1):py + 2, np.arange(px - 1, px + 2) % W].reshape(-1, 3).mean(axis=0)


def pack(sizes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Shelf packing, tallest first; positions in the order of the input."""
    order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0], i))
    out = [(0, 0)] * len(sizes)
    x = y = shelf = 0
    for i in order:
        w, h = sizes[i]
        if x + w > ATLAS:
            x, y, shelf = 0, y + shelf, 0
        if y + h > ATLAS:
            raise SystemExit("globe atlas is full; lower DENSITY")
        out[i] = (x, y)
        x += w
        shelf = max(shelf, h)
    return out


def globe() -> tuple[dict, Image.Image]:
    solid = sphere()
    cover = boxes(solid)
    if len(cover) > MAX_ELEMENTS:
        raise SystemExit(f"{len(cover)} elements, more than {MAX_ELEMENTS}")
    faces = []
    for n, box in enumerate(cover):
        lo = [LOW + box[i] * V for i in range(3)]
        hi = [LOW + box[i + 3] * V for i in range(3)]
        for face, (axis, _) in FACES.items():
            if exposed(solid, box, face):
                a, b = [i for i in range(3) if i != axis]
                if face in ("west", "east"):
                    a, b = 2, 1
                elif face in ("north", "south"):
                    a, b = 0, 1
                else:
                    a, b = 0, 2
                faces.append((n, face, lo, hi, (hi[a] - lo[a]) * DENSITY, (hi[b] - lo[b]) * DENSITY))
    spots = pack([(f[4], f[5]) for f in faces])
    day = earth()
    atlas = np.zeros((ATLAS, ATLAS, 4), dtype=np.uint8)
    elements = [{"from": [LOW + b[i] * V for i in range(3)], "to": [LOW + b[i + 3] * V for i in range(3)],
                 "faces": {}} for b in cover]
    for (n, face, lo, hi, w, h), (ox, oy) in zip(faces, spots):
        for j in range(h):
            for i in range(w):
                colour = sample(day, *point(face, lo, hi, (i + 0.5) / w, (j + 0.5) / h))
                atlas[oy + j, ox + i] = [*np.clip(colour + 0.5, 0, 255).astype(np.uint8), 255]
        k = 16 / ATLAS
        elements[n]["faces"][face] = {"uv": [ox * k, oy * k, (ox + w) * k, (oy + h) * k], "texture": "#0"}
    model = {"textures": {"0": "sovereignmc:item/onboarding/globe",
                          "particle": "sovereignmc:item/onboarding/globe"},
             "elements": elements}
    return model, Image.fromarray(atlas, "RGBA")


def ring() -> tuple[dict, Image.Image]:
    """16 short bars: a slim brass circle in the equator plane, the full 48 units wide."""
    elements = []
    # 1.21.8 only allows element rotations in 22.5 degree steps up to 45, so every bar is the north bar turned by
    # whole quarter turns done on its coordinates plus the remainder as the element rotation
    for i in range(16):
        angle = i * 22.5
        quarter = int((angle + 45) // 90) % 4
        rest = ((angle + 45) % 90) - 45
        bar = [[3.3, 7.6, -16.0], [12.7, 8.4, -15.2]]
        corners = []
        for x, y, z in bar:
            dx, dz = x - 8, z - 8
            for _ in range(quarter):
                dx, dz = dz, -dx
            corners.append((dx + 8, y, dz + 8))
        lo = [round(min(c[k] for c in corners), 4) for k in range(3)]
        hi = [round(max(c[k] for c in corners), 4) for k in range(3)]
        element = {"from": lo, "to": hi,
                   "faces": {f: {"uv": [0, 0, 16, 16], "texture": "#0"} for f in FACES}}
        if rest:
            element["rotation"] = {"origin": [8, 8, 8], "axis": "y", "angle": rest}
        elements.append(element)
    model = {"textures": {"0": "sovereignmc:item/onboarding/globe_ring",
                          "particle": "sovereignmc:item/onboarding/globe_ring"},
             "elements": elements}
    return model, Image.new("RGBA", (4, 4), (214, 170, 84, 255))


def png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def item(model: str) -> bytes:
    return (json.dumps({"model": {"type": "minecraft:model", "model": model}}, indent=2) + "\n").encode()


def files() -> dict[str, bytes]:
    sphere_model, atlas = globe()
    ring_model, gold = ring()
    return {
        MODEL: (json.dumps(sphere_model, separators=(",", ":")) + "\n").encode(),
        RING: (json.dumps(ring_model, separators=(",", ":")) + "\n").encode(),
        ITEM: item("sovereignmc:item/onboarding/globe"),
        RING_ITEM: item("sovereignmc:item/onboarding/globe_ring"),
        TEXTURE: png(atlas),
        RING_TEXTURE: png(gold),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="write nothing; fail when committed files differ")
    args = ap.parse_args()
    stale = []
    for rel, data in files().items():
        path = ROOT / rel
        if args.check:
            if not path.is_file():
                stale.append(rel)
            elif rel.endswith(".png"):
                if Image.open(path).convert("RGBA").tobytes() != Image.open(io.BytesIO(data)).convert("RGBA").tobytes():
                    stale.append(rel)
            elif path.read_bytes() != data:
                stale.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            print(f"wrote {rel}")
    for rel in stale:
        print(f"globe-model: {rel} is stale", file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
