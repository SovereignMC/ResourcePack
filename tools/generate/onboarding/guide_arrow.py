#!/usr/bin/env python3
"""Write the guide arrow of SovereignHelp: shaft, two barbs and a mitred tip (see README.md beside this file).

    python3 tools/generate/onboarding/guide_arrow.py [--check]

The tip points to model +Z: the client turns every item display by 180 degrees, so on the display it points to -Z,
away from the viewer. The barbs are turned by 45 degrees, an angle every client from 1.21.8 on accepts, and butt
against each other at a right angle, so no two faces share a plane and nothing flickers.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
MODEL = "assets/sovereignmc/models/item/onboarding/guide_arrow.json"
ITEM = "assets/sovereignmc/items/onboarding/guide_arrow.json"
TEXTURE = "assets/sovereignmc/textures/item/onboarding/guide_arrow.png"

C = 8.0          # centre of the model
TIP = 21.0       # z of the point
WIDE = 5.0       # width of a barb
LONG = 15.0      # outer length of a barb
HEAD = (5.5, 10.5)     # y of the barbs
SHAFT = (6.0, 10.0)    # y of the shaft, inset so it never shares a plane with the head
HALF = 2.5       # half the width of the shaft
TAIL = -5.0      # z of the shaft's end

TOP, EDGE = (255, 214, 92), (255, 240, 178)
SIDE, LINE = (226, 150, 30), (168, 98, 14)
UNDER, DARK = (196, 122, 20), (140, 80, 12)


def texture() -> Image.Image:
    """32x32: three 16x8 plates, each a fill with a one texel rim: top, side, underside."""
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    for row, (fill, rim) in enumerate(((TOP, EDGE), (SIDE, LINE), (UNDER, DARK))):
        for y in range(8):
            for x in range(16):
                on_rim = x in (0, 15) or y in (0, 7)
                img.putpixel((x, row * 8 + y), (*(rim if on_rim else fill), 255))
    return img


def faces(long_axis: str) -> dict:
    """UVs are in 16ths of the 32 texel sheet: a plate is 8x4."""
    top, side, under = [0, 0, 8, 4], [0, 4, 8, 8], [0, 8, 8, 12]
    turn = {"rotation": 90} if long_axis == "z" else {}
    out = {"up": {"uv": top, "texture": "#0", **turn}, "down": {"uv": under, "texture": "#0", **turn}}
    for name in ("north", "south", "east", "west"):
        out[name] = {"uv": side, "texture": "#0"}
    return out


def element(name, low, high, long_axis, angle=None):
    out = {"name": name, "from": low, "to": high}
    if angle is not None:
        out["rotation"] = {"angle": angle, "axis": "y", "origin": [C, C, TIP]}
    out["faces"] = faces(long_axis)
    return out


def model() -> dict:
    # Before its turn each barb runs back (-z) from the tip, on the inner side of its outer edge. The second one starts
    # WIDE further back: the first one already fills that corner.
    first = element("barb_west", [C, HEAD[0], TIP - LONG], [C + WIDE, HEAD[1], TIP], "z", 45)
    second = element("barb_east", [C - WIDE, HEAD[0], TIP - LONG], [C, HEAD[1], TIP - WIDE], "z", -45)
    shaft = element("shaft", [C - HALF, SHAFT[0], TAIL], [C + HALF, SHAFT[1], TIP - WIDE * math.sqrt(2)], "z")
    return {
        "credit": "SovereignHelp guide arrow, tools/generate/onboarding/guide_arrow.py",
        "textures": {"0": "sovereignmc:item/onboarding/guide_arrow",
                     "particle": "sovereignmc:item/onboarding/guide_arrow"},
        "elements": [first, second, shaft],
    }


def main() -> int:
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--check", action="store_true", help="only compare with the committed files")
    check = args.parse_args().check
    png = io.BytesIO()
    texture().save(png, "PNG", optimize=True)
    item = {"model": {"type": "minecraft:model", "model": "sovereignmc:item/onboarding/guide_arrow"}}
    files = {MODEL: (json.dumps(model(), indent=1) + "\n").encode(),
             ITEM: (json.dumps(item, indent=2) + "\n").encode(), TEXTURE: png.getvalue()}
    stale = []
    for name, data in files.items():
        path = ROOT / name
        if check:
            if not path.is_file() or path.read_bytes() != data:
                stale.append(name)
        else:
            path.write_bytes(data)
            print("wrote", name)
    if stale:
        print("stale:", *stale, file=sys.stderr)
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
