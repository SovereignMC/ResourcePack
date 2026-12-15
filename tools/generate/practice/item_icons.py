#!/usr/bin/env python3
"""Generate the `sovereignmc:item_icons` font (real 16x16 Minecraft item icons) for the SovereignPractice duel dialog.

    python3 tools/generate/practice/item_icons.py [--pack-dir .] [--client-jar ~/.minecraft/versions/1.21.8/1.21.8.jar]
                                                  [--check] [--practice-dir DIR | --no-copy]

Reads every assets/minecraft/textures/item/*.png that is exactly 16x16 straight out of the client jar (nothing is
extracted to disk) plus a `shield` icon cut from entity/shield_base_nopattern.png (front face, 12x22 at (1,1),
nearest-neighbour to 9x16, centred). Writes

  assets/sovereignmc/textures/font/item_icons/atlas.png   16x16 cells, 32 columns, sorted by name
  assets/sovereignmc/font/item_icons.json                 ONE bitmap provider, height 16, ascent 6
  tools/generate/practice/item_icons_manifest.json        item -> layers, read by SovereignPractice

and copies the manifest to ../SovereignPractice/src/main/resources/item_icons_manifest.json when that checkout exists.
Codepoint = U+E000 + cell index (row-major); unused trailing cells are U+0000 in the grid.

Advance (client rule, scale = height / cell height = 1): rightmost non-transparent column + 1, plus 1, i.e.
rightmost + 2 (a fully 16 px wide icon advances 17). It is recorded per layer in the manifest as `advance`; the dialog
places every glyph with its own advance and negative space. Atlas cells are NOT pinned.

Manifest items: every texture is an item entry (id = texture stem, one layer, tint none), including texture-only parts
such as *_overlay; layered items override that: potions (potion_overlay tinted `potion` under the bottle), tipped_arrow,
leather armour / horse armour / wolf_armor (base tinted `dye` under the *_overlay when it exists), and aliases
crossbow, clock, compass, recovery_compass, light (to crossbow_standby, clock_00, compass_16, recovery_compass_16,
light_15 when present). Layers are listed bottom to top. Deterministic; `--check` exits 1 when outputs are stale.
"""
import argparse
import io
import json
import os
import sys
import zipfile

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
FONT_ID = "sovereignmc:item_icons"
CELL, COLS, BASE = 16, 32, 0xE000
ITEM_DIR = "assets/minecraft/textures/item/"
SHIELD_SRC = "assets/minecraft/textures/entity/shield_base_nopattern.png"
PRACTICE_RES = os.path.join(ROOT, "..", "SovereignPractice", "src", "main", "resources")
ALIASES = {"crossbow": "crossbow_standby", "clock": "clock_00", "compass": "compass_16",
           "recovery_compass": "recovery_compass_16", "light": "light_15"}
DYED = ["leather_helmet", "leather_chestplate", "leather_leggings", "leather_boots", "leather_horse_armor",
        "wolf_armor"]


def log(msg):
    print("item_icons.py: " + msg, file=sys.stderr)


def load_icons(jar_path):
    if not os.path.isfile(jar_path):
        raise SystemExit("client jar not found: %s (use --client-jar)" % jar_path)
    icons = {}
    with zipfile.ZipFile(jar_path) as z:
        for n in sorted(z.namelist()):
            if n.startswith(ITEM_DIR) and n.endswith(".png") and "/" not in n[len(ITEM_DIR):]:
                img = Image.open(io.BytesIO(z.read(n))).convert("RGBA")
                if img.size == (CELL, CELL):
                    icons[n[len(ITEM_DIR):-4]] = img
        try:
            sh = Image.open(io.BytesIO(z.read(SHIELD_SRC))).convert("RGBA")
        except KeyError:
            raise SystemExit("%s missing from %s" % (SHIELD_SRC, jar_path))
    face = sh.crop((1, 1, 13, 23)).resize((9, 16), Image.NEAREST)
    icon = Image.new("RGBA", (CELL, CELL), (0, 0, 0, 0))
    icon.paste(face, ((CELL - 9) // 2, 0))
    icons["shield"] = icon
    return icons


def advance(img):
    box = img.getchannel("A").point(lambda v: 255 if v else 0).getbbox()
    if box is None:
        return None
    return box[2] + 1  # rightmost column (box[2] - 1) + 1, plus 1


def esc(s):
    return "".join("\\u%04X" % ord(ch) for ch in s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack-dir", default=ROOT)
    ap.add_argument("--client-jar", default=os.path.expanduser("~/.minecraft/versions/1.21.8/1.21.8.jar"))
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if the outputs are stale")
    ap.add_argument("--practice-dir", default=os.path.normpath(PRACTICE_RES),
                    help="SovereignPractice resources dir that gets a copy of the manifest (when it exists)")
    ap.add_argument("--no-copy", action="store_true", help="do not copy the manifest to SovereignPractice")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.pack_dir)
    atlas_path = os.path.join(root, "assets", "sovereignmc", "textures", "font", "item_icons", "atlas.png")
    font_path = os.path.join(root, "assets", "sovereignmc", "font", "item_icons.json")
    man_path = os.path.join(HERE, "item_icons_manifest.json")

    icons = load_icons(a.client_jar)
    names = sorted(i for i in icons if advance(icons[i]) is not None)
    glyph = {n: chr(BASE + i) for i, n in enumerate(names)}
    rows = (len(names) + COLS - 1) // COLS
    atlas = Image.new("RGBA", (COLS * CELL, rows * CELL), (0, 0, 0, 0))
    for i, n in enumerate(names):
        atlas.paste(icons[n], ((i % COLS) * CELL, (i // COLS) * CELL))
    chars = []
    for r in range(rows):
        chars.append("".join(glyph[names[i]] if i < len(names) else "\0"
                             for i in range(r * COLS, (r + 1) * COLS)))

    def layer(n, tint):
        return {"glyph": glyph[n], "advance": advance(icons[n]), "tint": tint}

    items = {n: [layer(n, "none")] for n in names}
    for k, v in ALIASES.items():
        if v in glyph:
            items[k] = [layer(v, "none")]
    for p, bottle in (("potion", "potion"), ("splash_potion", "splash_potion"), ("lingering_potion", "lingering_potion")):
        if "potion_overlay" in glyph and bottle in glyph:
            items[p] = [layer("potion_overlay", "potion"), layer(bottle, "none")]
    if "tipped_arrow_head" in glyph and "tipped_arrow_base" in glyph:
        items["tipped_arrow"] = [layer("tipped_arrow_head", "potion"), layer("tipped_arrow_base", "none")]
    for d in DYED:
        if d in glyph:
            items[d] = [layer(d, "dye")] + ([layer(d + "_overlay", "none")] if d + "_overlay" in glyph else [])
    items = {k: items[k] for k in sorted(items)}

    manifest = {"version": 1, "font": FONT_ID, "size": CELL, "items": items}
    font_text = ('{\n  "providers": [\n    {"type":"bitmap","file":"sovereignmc:font/item_icons/atlas.png",'
                 '"ascent":6,"height":%d,"chars":[%s]}\n  ]\n}\n') % (CELL, ",".join('"%s"' % esc(r) for r in chars))
    man_text = json.dumps(manifest, indent=2) + "\n"
    buf = io.BytesIO()
    atlas.save(buf, "PNG", optimize=False, compress_level=9)
    blob = buf.getvalue()

    def read(path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    if a.check:
        bad = []
        if read(atlas_path) != blob:
            bad.append("atlas.png")
        if read(font_path) != font_text.encode("utf-8"):
            bad.append("item_icons.json")
        if read(man_path) != man_text.encode("utf-8"):
            bad.append("item_icons_manifest.json")
        if bad:
            log("OUT OF DATE: " + ", ".join(bad))
            sys.exit(1)
        log("up to date")
        return
    os.makedirs(os.path.dirname(atlas_path), exist_ok=True)
    with open(atlas_path, "wb") as f:
        f.write(blob)
    with open(font_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(font_text)
    with open(man_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(man_text)
    msg = "wrote atlas %dx%d (%d icons), %d item entries" % (atlas.width, atlas.height, len(names), len(items))
    if not a.no_copy and os.path.isdir(a.practice_dir):
        with open(os.path.join(a.practice_dir, "item_icons_manifest.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(man_text)
        msg += "; manifest copied to " + os.path.normpath(a.practice_dir)
    log(msg)


if __name__ == "__main__":
    main()
