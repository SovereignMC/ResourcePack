#!/usr/bin/env python3
"""Generate the `sovereignmc:gun_preview` font (side-view gun pictures) from the gun scripts.

    python3 tools/generate/guns/previews.py [--pack-dir .] [--check] [--practice-dir DIR | --no-copy]

Loads every gun script (ak47.py ... remington700.py) with `GunModel.write` replaced by a capture hook, so the
scripts' own outputs (item models, objmc bakes, feather.json) are NOT rewritten, then renders the gun-local side
view (viewed from the gun's right, muzzle to the right) with gunlib.render_ortho on a transparent background.
Writes

  assets/sovereignmc/textures/font/gun_preview/<gun>_{thumb,hero}.png   9 px tall tile columns (one PNG per image)
  assets/sovereignmc/font/gun_preview.json                               bitmap providers (ascent 7, height 9)
  tools/generate/guns/gun_preview_manifest.json                          glyph manifest read by SovereignPractice

and copies the manifest to ../SovereignPractice/src/main/resources/gun_preview_manifest.json when that checkout
exists (automatic; --no-copy skips it, --practice-dir picks another resources directory).

Images: thumb 96x36, hero 240x90, one tile column each (tile width = image width, tile 9 px tall).
Codepoints (slots reserved even for empty tiles; tile = row-major index): thumb U+E000 + gun*0x10 + tile,
hero U+E200 + gun*0x20 + tile; gun index = GUNS order. Empty tiles are U+0000 in the provider grid and are not
listed in the manifest. Output is deterministic and committed; never edit it by hand. `--check` writes nothing and
exits 1 when the committed outputs are stale.
"""
import argparse
import io
import json
import os
import runpy
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gunlib  # noqa: E402

FONT_ID = "sovereignmc:gun_preview"
# (gun id, script) in gun-index order; the id is checked against the script's model.id
GUNS = [("ak47", "ak47.py"), ("m14", "m14.py"), ("g3", "g3.py"), ("ppsh41", "ppsh41.py"), ("uzi", "uzi.py"),
        ("m3", "m3_grease_gun.py"), ("dragunov", "dragunov.py"), ("ssg69", "ssg69.py"),
        ("remington700", "remington700.py"), ("glock17", "glock17.py")]
TILE_H = 9
PIN_ALPHA = 12  # < 25: discarded by the text shader, but survives as non-transparent for the advance
THUMB = (96, 36)
HERO = (240, 90)
THUMB_BASE, THUMB_STRIDE = 0xE000, 0x10
HERO_BASE, HERO_STRIDE = 0xE200, 0x20
MARGIN = 0.04
GAMMA = 0.6
TARGET_P95 = 210.0  # 95th percentile luminance of opaque texels after the lift
DESAT = 0.3
RIM = (200, 205, 215, 110)
RENDER_PX = 48  # gunlib px per model unit before downscaling (supersampling)
PRACTICE_MANIFEST = os.path.join(gunlib.ROOT, "..", "SovereignPractice", "src", "main", "resources",
                                 "gun_preview_manifest.json")


def log(msg):
    print("previews.py: " + msg, file=sys.stderr)


def load_models():
    """Runs each gun script with GunModel.write replaced: finish the model in memory, write nothing."""
    captured = []
    orig = gunlib.GunModel.write

    def capture(self, *args, **kw):
        gunlib.deconflict(self)
        self.finish()
        captured.append(self)

    gunlib.GunModel.write = capture
    models = []
    try:
        for gid, script in GUNS:
            captured.clear()
            runpy.run_path(os.path.join(HERE, script), run_name="gun_preview_load")
            if len(captured) != 1 or captured[0].id != gid:
                raise SystemExit("%s: expected one model with id %r, got %r" % (script, gid, [c.id for c in captured]))
            models.append(captured[0])
    finally:
        gunlib.GunModel.write = orig
    return models


def render_gun(model, size):
    """Side view fitted into size (w, h) with MARGIN, centred, transparent background."""
    big = gunlib.render_ortho(model, "side", px=RENDER_PX, bg=(0, 0, 0, 0))
    box = big.getbbox()
    if box is None:
        raise SystemExit("%s: empty render" % model.id)
    big = big.crop(box)
    avail_w, avail_h = size[0] * (1 - 2 * MARGIN), size[1] * (1 - 2 * MARGIN)
    k = min(avail_w / big.width, avail_h / big.height)
    w, h = max(1, round(big.width * k)), max(1, round(big.height * k))
    small = big.resize((w, h), Image.LANCZOS)
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    out.alpha_composite(small, ((size[0] - w) // 2, (size[1] - h) // 2))
    return rim(lift(out))


def lift(img):
    """Tone lift for dark dialog panels: gamma GAMMA on the luminance of opaque texels, then a gain that puts the
    95th percentile luminance at TARGET_P95. Channels are scaled by the luminance ratio, so hue is kept."""
    px = img.load()
    lums = []
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            if a >= 128:
                lums.append(0.299 * r + 0.587 * g + 0.114 * b)
    if not lums:
        return img
    lums.sort()
    p95 = max(lums[int(0.95 * (len(lums) - 1))], 1.0)
    gain = TARGET_P95 / (255.0 * (p95 / 255.0) ** GAMMA)
    out = img.copy()
    po = out.load()
    for y in range(img.height):
        for x in range(img.width):
            r, g, b, a = px[x, y]
            if a == 0:
                continue
            lum = max(0.299 * r + 0.587 * g + 0.114 * b, 1.0)
            k = min(255.0, gain * 255.0 * (lum / 255.0) ** GAMMA) / lum
            l2 = lum * k  # luminance after the lift; blend DESAT toward it so lifted browns do not turn neon
            po[x, y] = tuple(min(255, round((c * k) * (1 - DESAT) + l2 * DESAT)) for c in (r, g, b)) + (a,)
    return out


def rim(img):
    """1 px soft light outline on fully transparent texels 4-adjacent to opaque ones (inside the image bounds)."""
    px = img.load()
    out = img.copy()
    po = out.load()
    for y in range(img.height):
        for x in range(img.width):
            if px[x, y][3] != 0:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < img.width and 0 <= ny < img.height and px[nx, ny][3] >= 128:
                    po[x, y] = RIM
                    break
    return out


def cut(img, tile_w):
    """Cuts an image into one-line tiles (TILE_H tall, tile_w <= 256 wide), same rules as structures/previews.py.

    Returns (sheet, rows, tiles): the image with pinned texels, the grid of kept tiles (False = empty, U+0000) and
    the kept tiles as (col, row, x, y, w, h). The last column of every kept tile gets one PIN_ALPHA texel so the
    bitmap glyph advances by width + 1 (the text shader discards alpha < 25, so it never shows; PackSquash must not
    quantize these PNGs).
    """
    if img.width % tile_w or img.height % TILE_H:
        raise SystemExit("image %dx%d does not split into %dx%d tiles" % (img.width, img.height, tile_w, TILE_H))
    sheet = img.copy()
    rows, tiles = [], []
    for r in range(img.height // TILE_H):
        row = []
        for c in range(img.width // tile_w):
            x, y = c * tile_w, r * TILE_H
            if img.crop((x, y, x + tile_w, y + TILE_H)).getbbox() is None:
                row.append(False)
                continue
            if sheet.getpixel((x + tile_w - 1, y))[3] == 0:
                sheet.putpixel((x + tile_w - 1, y), (0, 0, 0, PIN_ALPHA))
            row.append(True)
            tiles.append((c, r, x, y, tile_w, TILE_H))
        rows.append(row)
    return sheet, rows, tiles


def esc(s):
    return "".join("\\u%04X" % ord(ch) for ch in s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack-dir", default=str(gunlib.ROOT))
    ap.add_argument("--check", action="store_true",
                    help="write nothing; exit 1 if the committed outputs differ from what would be generated")
    ap.add_argument("--practice-dir", default=os.path.dirname(os.path.normpath(PRACTICE_MANIFEST)),
                    help="SovereignPractice resources dir that gets a copy of the manifest (when it exists)")
    ap.add_argument("--no-copy", action="store_true", help="do not copy the manifest to SovereignPractice")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.pack_dir)

    models = load_models()
    tex_dir = os.path.join(root, "assets", "sovereignmc", "textures", "font", "gun_preview")
    font_path = os.path.join(root, "assets", "sovereignmc", "font", "gun_preview.json")
    man_path = os.path.join(HERE, "gun_preview_manifest.json")

    manifest = {"version": 1, "font": FONT_ID,
                "thumb": {"width": THUMB[0], "height": THUMB[1]},
                "hero": {"width": HERO[0], "height": HERO[1]}, "guns": {}}
    outputs, providers = {}, []
    for gi, model in enumerate(models):
        entry = {}
        for kind, size, base, stride in (("thumb", THUMB, THUMB_BASE, THUMB_STRIDE),
                                         ("hero", HERO, HERO_BASE, HERO_STRIDE)):
            sheet, rows, tiles = cut(render_gun(model, size), size[0])
            first = base + gi * stride
            if len(rows) > stride:
                raise SystemExit("%s %s needs more than %d tiles" % (model.id, kind, stride))
            chars, strips = [], []
            for r, row in enumerate(rows):
                chars.append(chr(first + r) if row[0] else "\0")
            for c, r, x, y, w, h in tiles:
                strips.append({"glyph": chr(first + r), "x": x, "y": y, "width": w, "height": h})
            name = "%s_%s" % (model.id, kind)
            outputs[name + ".png"] = sheet
            providers.append((first, name, chars))
            entry[kind] = strips
        manifest["guns"][model.id] = entry

    providers.sort()
    lines = ['    {"type":"bitmap","file":"sovereignmc:font/gun_preview/%s.png","ascent":7,"height":%d,"chars":[%s]}'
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
        bad = [fn for fn, data in blobs.items() if read(os.path.join(tex_dir, fn)) != data]
        for fn in os.listdir(tex_dir) if os.path.isdir(tex_dir) else []:
            if fn.endswith(".png") and fn not in blobs:
                bad.append(fn + " (stale)")
        if read(font_path) != font_text.encode("utf-8"):
            bad.append("gun_preview.json")
        if read(man_path) != man_text.encode("utf-8"):
            bad.append("gun_preview_manifest.json")
        if bad:
            log("OUT OF DATE: " + ", ".join(bad[:12]) + (" ..." if len(bad) > 12 else ""))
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
        with open(os.path.join(a.practice_dir, "gun_preview_manifest.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write(man_text)
        msg += "; manifest copied to " + os.path.normpath(a.practice_dir)
    log(msg)


if __name__ == "__main__":
    main()
