#!/usr/bin/env python3
"""Generate the `sovereignmc:arena_preview` font (isometric arena pictures) for the SovereignPractice duel dialog.

    python3 tools/generate/practice/arena_previews.py [--pack-dir .] [--check] [--practice-dir DIR | --no-copy]

Reads the committed isometric renders tools/generate/practice/arenas/<id>.png (RGBA, transparent background; made once
by arenas/render.py, which this script does NOT run), scales each to fit ("contain", aspect kept, centred, LANCZOS)
into a thumb and a hero canvas and cuts both into one column of 9 px tall tiles (same scheme as
tools/generate/guns/previews.py). Writes

  assets/sovereignmc/textures/font/arena_preview/<id>_{thumb,hero}.png
  assets/sovereignmc/font/arena_preview.json
  tools/generate/practice/arena_preview_manifest.json   glyph manifest read by SovereignPractice

and copies the manifest to ../SovereignPractice/src/main/resources/arena_preview_manifest.json when that checkout
exists (--no-copy skips it, --practice-dir picks another resources directory).

Canvases: thumb 84x45 (content fitted into 84x42; the canvas is padded to a multiple of 9 so every tile is a full
9 px, content centred vertically), hero 252x126. Codepoints (slots reserved even for empty tiles):
thumb U+E000 + arena*0x10 + tile, hero U+E200 + arena*0x20 + tile; arena index = ARENAS order.
Deterministic; `--check` writes nothing and exits 1 when the committed outputs are stale.
"""
import argparse
import io
import json
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
FONT_ID = "sovereignmc:arena_preview"
ARENAS = ["corals", "siege", "fort_vengeance", "town", "trench"]
TILE_H = 9
PIN_ALPHA = 12  # < 25: discarded by the text shader, but non-transparent for the advance
# (fit box, canvas): the canvas height is a multiple of TILE_H
THUMB = ((84, 42), (84, 45))
HERO = ((252, 126), (252, 126))
THUMB_BASE, THUMB_STRIDE = 0xE000, 0x10
HERO_BASE, HERO_STRIDE = 0xE200, 0x20
PRACTICE_RES = os.path.join(ROOT, "..", "SovereignPractice", "src", "main", "resources")


def log(msg):
    print("arena_previews.py: " + msg, file=sys.stderr)


def fit(src, box, canvas):
    k = min(box[0] / src.width, box[1] / src.height)
    w, h = max(1, round(src.width * k)), max(1, round(src.height * k))
    small = src.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", canvas, (0, 0, 0, 0))
    out.alpha_composite(small, ((canvas[0] - w) // 2, (canvas[1] - h) // 2))
    return out


def cut(img):
    """One column of TILE_H tall tiles; the top-right texel of each kept tile is pinned (advance = width + 1)."""
    if img.height % TILE_H:
        raise SystemExit("image height %d is not a multiple of %d" % (img.height, TILE_H))
    sheet = img.copy()
    rows, tiles = [], []
    for r in range(img.height // TILE_H):
        y = r * TILE_H
        if img.crop((0, y, img.width, y + TILE_H)).getbbox() is None:
            rows.append(False)
            continue
        if sheet.getpixel((img.width - 1, y))[3] == 0:
            sheet.putpixel((img.width - 1, y), (0, 0, 0, PIN_ALPHA))
        rows.append(True)
        tiles.append((r, 0, y, img.width, TILE_H))
    return sheet, rows, tiles


def esc(s):
    return "".join("\\u%04X" % ord(ch) for ch in s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack-dir", default=ROOT)
    ap.add_argument("--check", action="store_true", help="write nothing; exit 1 if the outputs are stale")
    ap.add_argument("--practice-dir", default=os.path.normpath(PRACTICE_RES),
                    help="SovereignPractice resources dir that gets a copy of the manifest (when it exists)")
    ap.add_argument("--no-copy", action="store_true", help="do not copy the manifest to SovereignPractice")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.pack_dir)
    tex_dir = os.path.join(root, "assets", "sovereignmc", "textures", "font", "arena_preview")
    font_path = os.path.join(root, "assets", "sovereignmc", "font", "arena_preview.json")
    man_path = os.path.join(HERE, "arena_preview_manifest.json")

    manifest = {"version": 1, "font": FONT_ID,
                "thumb": {"width": THUMB[1][0], "height": THUMB[1][1]},
                "hero": {"width": HERO[1][0], "height": HERO[1][1]}, "arenas": {}}
    outputs, providers = {}, []
    for ai, aid in enumerate(ARENAS):
        src = Image.open(os.path.join(HERE, "arenas", aid + ".png")).convert("RGBA")
        entry = {}
        for kind, (box, canvas), base, stride in (("thumb", THUMB, THUMB_BASE, THUMB_STRIDE),
                                                  ("hero", HERO, HERO_BASE, HERO_STRIDE)):
            sheet, rows, tiles = cut(fit(src, box, canvas))
            first = base + ai * stride
            if len(rows) > stride:
                raise SystemExit("%s %s needs more than %d tiles" % (aid, kind, stride))
            chars = [chr(first + r) if ok else "\0" for r, ok in enumerate(rows)]
            entry[kind] = [{"glyph": chr(first + r), "x": x, "y": y, "width": w, "height": h}
                           for r, x, y, w, h in tiles]
            name = "%s_%s" % (aid, kind)
            outputs[name + ".png"] = sheet
            providers.append((first, name, chars))
        manifest["arenas"][aid] = entry

    providers.sort()
    lines = ['    {"type":"bitmap","file":"sovereignmc:font/arena_preview/%s.png","ascent":7,"height":%d,"chars":[%s]}'
             % (name, TILE_H, ",".join('"%s"' % esc(r) for r in chars)) for _, name, chars in providers]
    font_text = '{\n  "providers": [\n' + ",\n".join(lines) + "\n  ]\n}\n"
    man_text = json.dumps(manifest, indent=2) + "\n"
    blobs = {}
    for fn, img in outputs.items():
        buf = io.BytesIO()
        img.save(buf, "PNG", optimize=False, compress_level=9)
        blobs[fn] = buf.getvalue()

    def read(path):
        try:
            with open(path, "rb") as f:
                return f.read()
        except OSError:
            return None

    if a.check:
        bad = [fn for fn, d in blobs.items() if read(os.path.join(tex_dir, fn)) != d]
        for fn in os.listdir(tex_dir) if os.path.isdir(tex_dir) else []:
            if fn.endswith(".png") and fn not in blobs:
                bad.append(fn + " (stale)")
        if read(font_path) != font_text.encode("utf-8"):
            bad.append("arena_preview.json")
        if read(man_path) != man_text.encode("utf-8"):
            bad.append("arena_preview_manifest.json")
        if bad:
            log("OUT OF DATE: " + ", ".join(bad))
            sys.exit(1)
        log("up to date")
        return
    os.makedirs(tex_dir, exist_ok=True)
    for fn in os.listdir(tex_dir):
        if fn.endswith(".png") and fn not in blobs:
            os.remove(os.path.join(tex_dir, fn))
    for fn, data in blobs.items():
        with open(os.path.join(tex_dir, fn), "wb") as f:
            f.write(data)
    with open(font_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(font_text)
    with open(man_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(man_text)
    msg = "wrote %d PNGs, %d font providers" % (len(outputs), len(providers))
    if not a.no_copy and os.path.isdir(a.practice_dir):
        with open(os.path.join(a.practice_dir, "arena_preview_manifest.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(man_text)
        msg += "; manifest copied to " + os.path.normpath(a.practice_dir)
    log(msg)


if __name__ == "__main__":
    main()
