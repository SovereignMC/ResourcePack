#!/usr/bin/env python3
"""Draw the per-server icons TAB puts in front of every name in the proxy tablist.

Font sovereignmc:tab_server (one 7x7 GUI px icon per Velocity server, 2 texels per GUI px,
ascent 7 so it lines up with default-font capitals):
    U+E000  nations     gold crown
    U+E001  creative    crossed swords (the Creative/Practice server)
    U+E002  events      magenta star
    U+E003  nationsdev  amber gear
    U+E004  lobby       green house
    " "     2 px space between the icon and the rank tag

Each icon is 12x12 texels of art (left half mirrored where it is symmetric), centred in a
14x14 cell and outlined in dark slate, so it reads on the tablist's dark background.

The proxy's TAB config picks the icon with a chain of conditions on %server%
(plugins/tab/config.yml `conditions.server-icon*`) and groups.yml _DEFAULT_ starts with:
    tabprefix: "<!shadow><font:sovereignmc:tab_server>%condition:server-icon%<font:sovereignmc:tab_small>%luckperms-prefix%"
Nothing is closed (see tablist.py for why).

Writes (relative to --pack-dir):
    assets/sovereignmc/textures/font/tab/servers.png
    assets/sovereignmc/font/tab_server.json
    and with --preview PATH, an 8x zoomed preview of the icons on the tablist background.

    python3 tools/generate/gui/tab_servers.py --pack-dir . [--preview /tmp/servers.png]
"""
from __future__ import annotations

import argparse
import json
import os

from PIL import Image

CELL = 14           # texels per icon side (7 GUI px at 2 texels per GUI px)
ART = 12            # art area inside the 1-texel outline
OUTLINE = (18, 22, 26, 255)


def mirror(rows: list[str]) -> list[str]:
    return [r + r[::-1] for r in rows]


# (name, codepoint, art rows, palette)
ICONS = [
    ("nations", "", mirror([
        "1.....",
        "1....1",
        "12..12",
        "122.12",
        "122212",
        "222222",
        "22r22b",
        "222222",
        "111111",
        "333333",
    ]), {"1": (255, 236, 160), "2": (232, 190, 84), "3": (170, 124, 40),
         "r": (214, 72, 72), "b": (92, 168, 230)}),
    ("creative", "", mirror([
        "12....",
        ".12...",
        "..12..",
        "...12.",
        "....12",
        ".....1",
        "....21",
        ".g.21.",
        "..gg..",
        ".h..g.",
        "p.....",
    ]), {"1": (226, 238, 245), "2": (130, 160, 180), "g": (232, 190, 84),
         "h": (130, 86, 52), "p": (232, 190, 84)}),
    ("events", "", mirror([
        ".....1",
        "....11",
        "....12",
        "111112",
        ".11122",
        "..1122",
        "...122",
        "..1222",
        "..122.",
        ".122..",
        ".2....",
    ]), {"1": (246, 196, 252), "2": (206, 110, 224)}),
    ("nationsdev", "", mirror([
        "....11",
        ".11.11",
        ".11111",
        "..1112",
        "11112.",
        "1112..",
        "1112..",
        "11112.",
        "..2223",
        ".22222",
        ".22.22",
        "....22",
    ]), {"1": (255, 206, 140), "2": (232, 148, 64), "3": (176, 100, 36)}),
    ("lobby", "", mirror([
        ".....r",
        "....rr",
        "...rrr",
        "..rrrR",
        ".rrrRR",
        "RRRRRR",
        ".wwwww",
        ".wbbwd",
        ".wbbwd",
        ".wwwwd",
        ".WWWWd",
    ]), {"r": (150, 222, 160), "R": (86, 168, 104), "w": (226, 232, 236),
         "W": (176, 186, 194), "b": (120, 190, 230), "d": (120, 84, 56)}),
]


def draw(rows: list[str], palette: dict[str, tuple[int, int, int]]) -> Image.Image:
    if len(rows) > ART or any(len(r) != ART for r in rows):
        raise SystemExit(f"art must be at most {ART} rows of {ART} columns")
    top = 1 + (ART - len(rows)) // 2
    img = Image.new("RGBA", (CELL, CELL), (0, 0, 0, 0))
    ink = set()
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch != ".":
                img.putpixel((1 + x, top + y), palette[ch] + (255,))
                ink.add((1 + x, top + y))
    for x, y in ink:
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            p = (x + dx, y + dy)
            if p not in ink:
                img.putpixel(p, OUTLINE)
    return img


def preview(sheet: Image.Image, path: str) -> None:
    """Icons at 8x on the tablist's dark background, one per row with a fake name strip."""
    zoom, pad = 8, 6
    bg = (40, 44, 48, 255)
    out = Image.new("RGBA", ((CELL + pad * 2) * zoom, (CELL + pad) * len(ICONS) * zoom + pad * zoom), bg)
    for i in range(len(ICONS)):
        icon = sheet.crop((i * CELL, 0, (i + 1) * CELL, CELL)).resize((CELL * zoom, CELL * zoom), Image.NEAREST)
        out.alpha_composite(icon, (pad * zoom, (pad + i * (CELL + pad)) * zoom))
    out.save(path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--pack-dir", default=".")
    parser.add_argument("--preview")
    args = parser.parse_args()

    sheet = Image.new("RGBA", (CELL * len(ICONS), CELL), (0, 0, 0, 0))
    for i, (_, _, rows, palette) in enumerate(ICONS):
        sheet.paste(draw(rows, palette), (i * CELL, 0))
    tex_dir = os.path.join(args.pack_dir, "assets/sovereignmc/textures/font/tab")
    os.makedirs(tex_dir, exist_ok=True)
    sheet.save(os.path.join(tex_dir, "servers.png"), optimize=True)

    font = {"providers": [
        {"type": "space", "advances": {" ": 2}},
        {"type": "bitmap", "file": "sovereignmc:font/tab/servers.png",
         "ascent": 7, "height": 7, "chars": ["".join(cp for _, cp, _, _ in ICONS)]},
    ]}
    with open(os.path.join(args.pack_dir, "assets/sovereignmc/font/tab_server.json"), "w",
              encoding="utf-8") as handle:
        json.dump(font, handle, indent=2)
        handle.write("\n")
    if args.preview:
        preview(sheet, args.preview)
    print(", ".join(f"{name} U+{ord(cp):04X}" for name, cp, _, _ in ICONS))


if __name__ == "__main__":
    main()
