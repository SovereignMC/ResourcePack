# SovereignPractice duel dialog fonts

Two generated fonts for the SovereignPractice duel dialog (a Tinsel glyph-art Paper dialog). The dialog reads both
manifests. Outputs are deterministic and committed; do not hand-edit them, change the script and re-run it. Both
scripts take `--pack-dir` (default: repo root), `--check` (write nothing, exit 1 when the committed outputs are
stale), `--no-copy` (do not copy the manifest) and `--practice-dir` (resources directory that receives the manifest
copy; default `../SovereignPractice/src/main/resources`, used only when it exists). Pillow is required.

## Arena preview font

`python3 tools/generate/practice/arena_previews.py [--pack-dir .] [--check] [--no-copy] [--practice-dir DIR]`
writes `sovereignmc:arena_preview`: isometric pictures of the arenas `corals`, `siege`, `fort_vengeance`, `town`, `trench` (in this
order).

- Sources: `tools/generate/practice/arenas/<id>.png` (RGBA, transparent background, committed). `arenas/render.py`
  is the one-off renderer that made them from the Creative `spawn` world region files; it is kept as provenance and is
  NOT run by the generator.
- Each source is scaled to fit ("contain", aspect kept, centred, LANCZOS, alpha kept): thumb fitted into 84x42 on an
  84x45 canvas (padded to a multiple of 9 so every tile is a full 9 px; manifest height 45), hero 252x126. Each image
  is one column of 9 px tall tiles (tile width = image width, ascent 7, height 9). Advance is pinned like
  `guns/previews.py`: the top-right texel of every kept tile gets alpha 12 (discarded by the text shader) so the
  glyph advances by width + 1. PackSquash must not quantize these PNGs.
- Outputs: `assets/sovereignmc/textures/font/arena_preview/<id>_{thumb,hero}.png`,
  `assets/sovereignmc/font/arena_preview.json`, `tools/generate/practice/arena_preview_manifest.json` (copied to
  `SovereignPractice/src/main/resources/arena_preview_manifest.json`).
- Codepoints (slots reserved even for empty tiles, `tile` = row index): thumb `U+E000 + arena*0x10 + tile`, hero
  `U+E200 + arena*0x20 + tile`. Empty tiles are `\u0000` in the provider grid and not in the manifest.
- Manifest: `{version 1, font, thumb {width,height}, hero {width,height}, arenas {<id> {thumb:[...], hero:[...]}}}`
  with strips `{glyph, x, y, width, height}` (same schema as `gun_preview_manifest.json`).

## Item icon font

`python3 tools/generate/practice/item_icons.py [--client-jar ~/.minecraft/versions/1.21.8/1.21.8.jar] [--check] ...`
writes `sovereignmc:item_icons`: real 16x16 item icons. The textures are read straight out of the 1.21.8 client jar
(never extracted); the script fails if the jar is missing.

- Icons: every `assets/minecraft/textures/item/*.png` that is exactly 16x16 (fully transparent ones are dropped) plus
  `shield`, cut from `entity/shield_base_nopattern.png` (front face 12x22 at (1,1), nearest neighbour to 9x16, centred).
- One atlas `assets/sovereignmc/textures/font/item_icons/atlas.png` (16x16 cells, 32 columns, sorted by name; 512x384
  for 747 icons) and ONE bitmap provider in `assets/sovereignmc/font/item_icons.json` (height 16, ascent 6, so a 16 px
  icon fills px 1..16 of an 18 px slot that starts on a text line). Codepoint = `U+E000 + cell index` (row-major);
  unused trailing cells are `\u0000`.
- Advance: the client advances a bitmap glyph by `(rightmost non-transparent column + 1) * scale + 1`, scale =
  height / cell height = 1, so `rightmost + 2` (a full-width icon advances 17). The manifest records it per layer;
  the dialog places each glyph with its own advance plus negative space. Cells are not pinned.
- Manifest `tools/generate/practice/item_icons_manifest.json` (copied to
  `SovereignPractice/src/main/resources/item_icons_manifest.json`): `{version 1, font, size 16, items {<id>: [layer...]}}`,
  a layer = `{glyph, advance, tint}` in draw order bottom to top, tint `none` | `potion` | `dye`. Ids are Minecraft keys
  without namespace (`Material#getKey().getKey()`).
  - Every texture is an item entry (id = stem, one layer, `none`), including texture-only parts (`*_overlay`,
    `potion_overlay`, `crossbow_pulling_*`, ...); they are in the atlas because layers reference them.
  - Layered: `potion`/`splash_potion`/`lingering_potion` = [`potion_overlay` (potion), bottle (none)];
    `tipped_arrow` = [`tipped_arrow_head` (potion), `tipped_arrow_base` (none)]; leather helmet/chestplate/leggings/
    boots/horse armor and `wolf_armor` = [base (dye), `<base>_overlay` (none) when it exists].
  - Aliases: `crossbow` -> `crossbow_standby`, `clock` -> `clock_00`, `compass` -> `compass_16`,
    `recovery_compass` -> `recovery_compass_16`, `light` -> `light_15`.

Check the font memory budget after regenerating: `python3 tools/verify/font_memory.py`.
