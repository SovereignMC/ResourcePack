#!/usr/bin/env python3
"""Generate the held-gun HUD fonts (`sovereignmc:gun_hud`, `sovereignmc:gun_hud/<row>`) for SovereignGuns.

    python3 tools/generate/guns/gun_hud.py [--pack-dir .] [--check]

The HUD is the "Plate" panel pinned to the bottom-right corner through the Tinsel action bar (contract
SovereignTinsel docs/HUD_PIN.md, anchor BOTTOM_SIDE). Vertical placement comes from font ascent only: vanilla draws
the action bar with its baseline 65 GUI px above the bottom edge, so a glyph with ascent A and height h covers
distances 65 + A - h .. 65 + A from the bottom edge (in HUD px once pinned). Every row below has its own ascent.
SovereignGuns `hud/GunHudGlyphs` mirrors every constant here (codepoints, ascents, widths): change both together.

Writes (deterministic, committed; never edit by hand):

  assets/sovereignmc/textures/font/gun_hud/panel.png      8 cells 128x54: dark panel fills, ink width 1,2,4..128
  assets/sovereignmc/textures/font/gun_hud/bar.png        8 cells 128x2: white bar fills, ink width 1..128
  assets/sovereignmc/textures/font/gun_hud/bar_track.png  same, faint white (the empty part of the magazine bar)
  assets/sovereignmc/textures/font/gun_hud/ammo.png       8x8 ammo item icons, one cell per ammo (AMMO order)
  assets/sovereignmc/font/gun_hud.json                    art: panel U+E000+i, track U+E010+i, fill U+E020+i
                                                          (i = log2 width), guns U+E100+gun (gun_preview thumbs,
                                                          previews.py GUNS order), ammo U+E200+ammo
  assets/sovereignmc/font/gun_hud/{name,type,small,reserve,big}.json
                                                          vanilla ascii.png at the row's ascent (big = 2x scale)

Layout, distances from the bottom edge (HUD px): panel 8..62, bar 8..10, picture 18..54 (96x36),
name row top 58, type row top 48, big count top 37 (14 px digits), small "/30" row top 30, reserve row top 20.
"""
import argparse
import io
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))

BASELINE = 65  # vanilla action bar baseline, GUI px above the bottom edge

PANEL_BOTTOM, PANEL_H = 8, 54
BAR_H = 2
GUN_BOTTOM, GUN_H = 18, 36
ICON_H = 8
ROW_TOPS = {"name": 58, "type": 48, "small": 30, "reserve": 20}
BIG_TOP = 37

PANEL_RGBA = (12, 14, 18, 204)
PANEL_TOP_RGBA = (36, 38, 42, 204)  # 1 px highlight along the top edge
TRACK_ALPHA = 46
PIN_ALPHA = 12  # < 25: discarded by the text shader, but counts as ink for the glyph width (as previews.py)

FILL_WIDTHS = [1, 2, 4, 8, 16, 32, 64, 128]
PANEL_BASE, TRACK_BASE, FILL_BASE = 0xE000, 0xE010, 0xE020
GUN_BASE, AMMO_BASE = 0xE100, 0xE200

# gun_preview thumbs, previews.py GUNS order (codepoint = GUN_BASE + index)
GUNS = ["ak47", "m14", "g3", "ppsh41", "uzi", "m3", "dragunov", "ssg69", "remington700", "glock17"]
# (id, source texture under assets/weapons/textures/item/), codepoint = AMMO_BASE + index
AMMO = [("762_ak", "762_ak.png"), ("762_nato", "762_nato.png"), ("45_acp", "45_acp_magazine.png"),
        ("30_06", "30_06_magazine.png"), ("9mm_mag", "9_mm_magazine.png"), ("tokarev_drum", "tokarev_drum.png"),
        ("9mm_rounds", "9mm_rounds.png")]

# vanilla minecraft:font/ascii.png grid (identical in 1.21.8 and 26.3 include/default.json)
ASCII_CHARS = [
    "\u0000" * 16, "\u0000" * 16,
    " !\"#$%&'()*+,-./", "0123456789:;<=>?", "@ABCDEFGHIJKLMNO", "PQRSTUVWXYZ[\\]^_", "`abcdefghijklmno",
    "pqrstuvwxyz{|}~\u0000", "\u0000" * 16,
    "\u0000" * 12 + "£\u0000\u0000ƒ",
    "\u0000" * 6 + "ªº\u0000\u0000¬\u0000\u0000\u0000«»",
    "░▒▓│┤╡╢╖╕╣║╗╝╜╛┐",
    "└┴┬├─┼╞╟╚╔╩╦╠═╬╧",
    "╨╤╥╙╘╒╓╫╪┘┌█▄▌▐▀",
    "\u0000" * 13 + "∅∈\u0000",
    "≡±≥≤⌠⌡÷≈°∙\u0000√ⁿ²■\u0000",
]


def ascent_for(top):
    """Ascent that puts a glyph's top edge `top` HUD px above the bottom edge."""
    return top - BASELINE


def fills_png(height, rgba, top_rgba=None):
    im = Image.new("RGBA", (128, height * len(FILL_WIDTHS)), (0, 0, 0, 0))
    for i, w in enumerate(FILL_WIDTHS):
        for y in range(height):
            colour = top_rgba if (top_rgba is not None and y == 0) else rgba
            for x in range(w):
                im.putpixel((x, i * height + y), colour)
    return im


def ammo_png(pack):
    im = Image.new("RGBA", (ICON_H, ICON_H * len(AMMO)), (0, 0, 0, 0))
    for i, (_, src) in enumerate(AMMO):
        icon = Image.open(os.path.join(pack, "assets", "weapons", "textures", "item", src)).convert("RGBA")
        icon = icon.resize((ICON_H, ICON_H), Image.Resampling.BOX)
        # hard alpha: the text shader discards alpha < 0.1 and blends the rest, keep edges crisp
        px = icon.load()
        for y in range(ICON_H):
            for x in range(ICON_H):
                r, g, b, a = px[x, y]
                px[x, y] = (r, g, b, 255 if a >= 128 else 0)
        # glyph width = rightmost non-transparent column: pin the last column (alpha below the text shader's
        # discard threshold) so every icon advances exactly ICON_H + 1
        if all(px[ICON_H - 1, y][3] == 0 for y in range(ICON_H)):
            px[ICON_H - 1, 0] = (0, 0, 0, PIN_ALPHA)
        im.paste(icon, (0, i * ICON_H))
    return im


def png_bytes(im):
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def text_font(ascent, height=None):
    bitmap = {"type": "bitmap", "file": "minecraft:font/ascii.png", "ascent": ascent, "chars": ASCII_CHARS}
    if height is not None:
        bitmap = {"type": "bitmap", "file": "minecraft:font/ascii.png", "ascent": ascent, "height": height,
                  "chars": ASCII_CHARS}
    space = 4 if height is None else 4 * height // 8
    return {"providers": [{"type": "space", "advances": {" ": space}}, bitmap]}


def art_font():
    providers = []
    cells = lambda base: [chr(base + i) for i in range(len(FILL_WIDTHS))]
    providers.append({"type": "bitmap", "file": "sovereignmc:font/gun_hud/panel.png",
                      "ascent": ascent_for(PANEL_BOTTOM + PANEL_H), "height": PANEL_H, "chars": cells(PANEL_BASE)})
    for name, base in (("bar_track", TRACK_BASE), ("bar", FILL_BASE)):
        providers.append({"type": "bitmap", "file": "sovereignmc:font/gun_hud/%s.png" % name,
                          "ascent": ascent_for(PANEL_BOTTOM + BAR_H), "height": BAR_H, "chars": cells(base)})
    for i, gun in enumerate(GUNS):
        providers.append({"type": "bitmap", "file": "sovereignmc:font/gun_preview/%s_thumb.png" % gun,
                          "ascent": ascent_for(GUN_BOTTOM + GUN_H), "height": GUN_H, "chars": [chr(GUN_BASE + i)]})
    providers.append({"type": "bitmap", "file": "sovereignmc:font/gun_hud/ammo.png",
                      "ascent": ascent_for(ROW_TOPS["reserve"]), "height": ICON_H,
                      "chars": [chr(AMMO_BASE + i) for i in range(len(AMMO))]})
    return {"providers": providers}


def outputs(pack):
    tex = "assets/sovereignmc/textures/font/gun_hud/"
    font = "assets/sovereignmc/font/"
    out = {
        tex + "panel.png": png_bytes(fills_png(PANEL_H, PANEL_RGBA, PANEL_TOP_RGBA)),
        tex + "bar.png": png_bytes(fills_png(BAR_H, (255, 255, 255, 255))),
        tex + "bar_track.png": png_bytes(fills_png(BAR_H, (255, 255, 255, TRACK_ALPHA))),
        tex + "ammo.png": png_bytes(ammo_png(pack)),
        font + "gun_hud.json": art_font(),
        font + "gun_hud/big.json": text_font(ascent_for(BIG_TOP), 16),
    }
    for row, top in ROW_TOPS.items():
        out[font + "gun_hud/%s.json" % row] = text_font(ascent_for(top))
    for path, data in list(out.items()):
        if isinstance(data, dict):
            out[path] = (json.dumps(data, indent=2, ensure_ascii=True) + "\n").encode()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack-dir", default=ROOT)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 when the outputs are stale")
    args = ap.parse_args()
    pack = os.path.abspath(args.pack_dir)
    for gun in GUNS:
        thumb = os.path.join(pack, "assets/sovereignmc/textures/font/gun_preview/%s_thumb.png" % gun)
        if Image.open(thumb).size != (96, GUN_H):
            sys.exit("gun_hud.py: %s is not 96x%d (run previews.py first)" % (thumb, GUN_H))
    stale = []
    for rel, data in outputs(pack).items():
        path = os.path.join(pack, rel)
        old = open(path, "rb").read() if os.path.exists(path) else None
        if old == data:
            continue
        stale.append(rel)
        if not args.check:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
    for rel in stale:
        print(("stale: " if args.check else "wrote ") + rel, file=sys.stderr)
    if args.check and stale:
        sys.exit(1)


if __name__ == "__main__":
    main()
