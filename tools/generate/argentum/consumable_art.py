#!/usr/bin/env python3
"""Generate the Argentum reinforced (t3-t4) and quantum (t5) consumable item art.

Every upgraded icon is its t1-t2 sibling with only the working part (bit, disc,
blade, rod, bucket body, electrode head) recoloured, the way the hand-made
reinforced_drill_bit / quantum_drill_bit were: each masked pixel keeps its HLS
lightness, takes the tier hue (reinforced teal-blue, quantum purple) and has its
saturation multiplied by 4 (floor 0.30, cap 1). Frames, handles, wires and the
outline stay byte-identical to the base icon. The drill bits are hand-finished
and are not written here.

Reads (relative to --pack-dir, assets/argentum/textures/item/components/):
    grindstone_core.png  mixing_blade.png  sawmill_blade.png  welding_rod.png
    industrial_bucket.png
    and tools/art/items/electrode_base.png (the untinted titanium electrode)

Writes (same folder), plus a matching assets/argentum/items/<id>.json and
assets/argentum/models/item/<id>.json for each:
    reinforced_grindstone.png         quantum_grindstone.png
    reinforced_mixing_blade.png       quantum_mixing_blade.png
    reinforced_sawmill_blade.png      quantum_sawmill_blade.png
    reinforced_welding_rod.png        quantum_welding_rod.png
    reinforced_industrial_bucket.png  quantum_industrial_bucket.png
    titanium_electrode.png            quantum_electrode.png
                                      (both from tools/art/items/electrode_base.png)

Deterministic: masks are literal tables below; no RNG, no time, no network. A
rerun on unchanged base icons rewrites byte-identical files. Rerun it after
redrawing a base icon; edit a mask if the base silhouette moves.

Example:
    python3 tools/generate/argentum/consumable_art.py --pack-dir .
"""
from __future__ import annotations

import argparse
import colorsys
import json
import os

from PIL import Image

HUES = {"reinforced": 0.465, "quantum": 0.77}  # sampled from the drill bit set
HUES["titanium"] = HUES["reinforced"]  # the t3 electrode is titanium_electrode
SAT_GAIN = 4.0
SAT_FLOOR = 0.30  # neutral-grey bases (saturation ~0) still pick up the tier hue

# Masks: "#" = recoloured, "." = kept as drawn. One per base silhouette.
MASKS = {
    "grindstone_core": (
        "................",
        ".......###......",
        ".....#######....",
        "...##########...",
        "..#############.",
        "..#############.",
        ".#############..",
        ".######..#####..",
        ".######..####...",
        ".############...",
        "..#########.....",
        "..###########...",
        "...#########....",
        ".....#####......",
        "................",
        "................",
    ),
    "mixing_blade": (
        "................",
        "................",
        "................",
        "................",
        "..........####..",
        "........######..",
        ".......######...",
        ".......######...",
        "........####....",
        "........#.##....",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
    ),
    "sawmill_blade": (
        "................",
        "......#....#....",
        ".....##...##....",
        ".....##.###.....",
        ".##.########....",
        "..####....####..",
        "...##......####.",
        "...##......#....",
        "....#......##...",
        ".####......##...",
        "..####....####..",
        "....########.##.",
        ".....###.##.....",
        "....##...##.....",
        "....#....#......",
        "................",
    ),
    "welding_rod": (
        "................",
        "..........##....",
        ".........###....",
        "........#####...",
        ".......######...",
        "......######....",
        ".......######...",
        "....##..#####...",
        "....###..###....",
        ".....###..#.....",
        "....#####.......",
        ".....####.......",
        ".....###........",
        "......#.........",
        "................",
        "................",
    ),
    "industrial_bucket": (
        ".....######.....",
        "...##########...",
        "..############..",
        ".#############..",
        ".#############..",
        ".#############..",
        ".#############..",
        ".#############..",
        ".#############..",
        ".##########.##..",
        "..#########.##..",
        ".#.#######.###..",
        ".##..###..####..",
        "...##...#####...",
        ".....######.....",
        "................",
    ),
    "electrode": (
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "........###.....",
        "........####....",
        ".......#####.#..",
        "......#########.",
        "......##########",
        ".......#.##.##.#",
        "........#######.",
        ".......#########",
        "........##.#####",
        ".............##.",
    ),
}

# id stem -> (base icon, mask, tiers, lightness cap, saturation gain). The cap
# pulls pure-white highlights down far enough to carry the hue (white has no hue
# to keep); titanium's head is already blue-tinted, so it takes a gentler gain.
# The electrode tiers share the untinted titanium icon kept outside the shipped
# assets, so regenerating never tints an already-tinted file.
ELECTRODE_BASE = "tools/art/items/electrode_base.png"

ITEMS = {
    "grindstone": ("grindstone_core", "grindstone_core", ("reinforced", "quantum"), 1.0, SAT_GAIN),
    "mixing_blade": ("mixing_blade", "mixing_blade", ("reinforced", "quantum"), 0.86, SAT_GAIN),
    "sawmill_blade": ("sawmill_blade", "sawmill_blade", ("reinforced", "quantum"), 1.0, SAT_GAIN),
    "welding_rod": ("welding_rod", "welding_rod", ("reinforced", "quantum"), 1.0, SAT_GAIN),
    "industrial_bucket": ("industrial_bucket", "industrial_bucket", ("reinforced", "quantum"), 1.0, SAT_GAIN),
    "electrode": (ELECTRODE_BASE, "electrode", ("titanium", "quantum"), 1.0, 2.0),
}


def mask_of(rows: tuple[str, ...]) -> set[tuple[int, int]]:
    assert len(rows) == 16 and all(len(row) == 16 for row in rows)
    return {(x, y) for y, row in enumerate(rows) for x, char in enumerate(row) if char == "#"}


def tint(
    base: Image.Image, mask: set[tuple[int, int]], hue: float, cap: float, gain: float
) -> Image.Image:
    img = base.convert("RGBA").copy()
    for x, y in sorted(mask):
        r, g, b, a = img.getpixel((x, y))
        if a == 0:
            continue
        _, light, sat = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
        nr, ng, nb = colorsys.hls_to_rgb(
            hue, min(light, cap), min(1.0, max(sat * gain, SAT_FLOOR))
        )
        img.putpixel((x, y), (round(nr * 255), round(ng * 255), round(nb * 255), a))
    return img


def item_model(identifier: str) -> dict:
    return {"model": {"type": "minecraft:model", "model": f"argentum:item/{identifier}"}}


def flat_model(identifier: str) -> dict:
    return {
        "parent": "item/generated",
        "textures": {"layer0": f"argentum:item/components/{identifier}"},
    }


def write_json(path: str, data: dict) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pack-dir", default=".")
    args = parser.parse_args()

    texture_dir = os.path.join(args.pack_dir, "assets/argentum/textures/item/components")
    item_dir = os.path.join(args.pack_dir, "assets/argentum/items")
    model_dir = os.path.join(args.pack_dir, "assets/argentum/models/item")
    for directory in (item_dir, model_dir):
        os.makedirs(directory, exist_ok=True)

    for stem, (base_name, mask_name, tiers, cap, gain) in ITEMS.items():
        base_path = (
            os.path.join(args.pack_dir, base_name)
            if base_name.endswith(".png")
            else os.path.join(texture_dir, base_name + ".png")
        )
        base = Image.open(base_path)
        mask = mask_of(MASKS[mask_name])
        for tier in tiers:
            identifier = f"{tier}_{stem}"
            path = os.path.join(texture_dir, identifier + ".png")
            tint(base, mask, HUES[tier], cap, gain).save(path)
            print(f"{path} (16x16)")
            write_json(os.path.join(item_dir, identifier + ".json"), item_model(identifier))
            write_json(os.path.join(model_dir, identifier + ".json"), flat_model(identifier))


if __name__ == "__main__":
    main()
