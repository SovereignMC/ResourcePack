# Onboarding scene font

The onboarding dialogs of SovereignHelp paint an animated full-screen backdrop behind the dialog. The contract
(tag colour, scene numbers) is "Pack scene contract" in `SovereignHelp/docs/ONBOARDING.md`; the shader is
`SC_VS` / `SC_FS` in `tools/generate/boundaries/boundary_shaders.py`.

```bash
python3 tools/generate/onboarding/scene_texture.py           # textures + font (python3, numpy, Pillow)
python3 tools/generate/onboarding/scene_texture.py --check   # committed files match the source image
python3 -I tools/generate/boundaries/boundary_shaders.py     # shaders
tools/verify/boundary_shaders.sh                             # stale check + compile, every client
python3 -I tools/verify/onboarding_scene.py --preview /tmp/scenes   # behaviour tests + PNG previews
```

## Source image

`tools/art/onboarding/earth_source.png` is the server's own world map, the 840x484 whole-Earth crop (28 px from
the top) of the two SovereignMapRenderer zoom-1 tiles `0_-1.webp` and `1_-1.webp` placed side by side. It is in
Miller cylindrical projection (about 83.7 N to 74.6 S); the generator reprojects it to equirectangular.

## scene.png (256x256, own font atlas page)

| Area | Contents |
|---|---|
| rows 0..127 | Day map, equirectangular (ocean recoloured, land from the map) |
| rows 128..255 | R cloud density (periodic in x), G city lights, B water mask |
| texel (255, 255) | magic `#C35A9E`, how the vertex shader knows the page |

Every texel is opaque: the client measures the glyph's advance from the last column with a non-zero alpha, so it
is 257. PackSquash must keep the file lossless (`squash-release.yml`).

## Font `sovereignmc:onboarding/scene`

| Char | Meaning |
|---|---|
| `U+E000` | the scene glyph, 256x256, advance 257 |
| `U+E001` | space, -257: cancels `U+E000` exactly |
| `U+E002` | transparent 1x1 anchor at GUI y 0, advance 1 |
| `U+E003` | transparent 1x1 anchor at GUI y about 4096, advance 1 |
| `U+E010` `U+E011` `U+E012` | spaces -2048, +4095, -2049 around the anchors |
| `U+E004`–`U+E008` | Signal pages: title, craftbuilder, fisherman, gunslinger, engineer; same quad as `U+E000` |

Dialog title, first component (colour `#5A S9 PP`, `shadow_color` 0, this font):

```
\uE000\uE001\uE010\uE002\uE011\uE003\uE012
```

Its net advance is 0, so the title text that follows stays centred. A tooltip needs only `\uE000\uE001`.

### Layering (why the anchors exist)

From 1.21.6 the GUI draws in layers: an element goes above another only if their CPU bounds intersect, and inside
one layer every sprite is drawn before every glyph. The shader moves the scene's vertices but the client still
sorts by the unmoved 256x256 quad, so a button sprite outside it (a footer button on a tall window) would land in
the title's layer and be painted over. The two off-screen anchors widen the title's bounds to the whole screen, so
everything added after the title is drawn above it. They are off screen and cost no pixels.

## Tooltip (hover) version

A glyph whose top is more than 6 GUI px below the top of the screen is in a tooltip: it covers only the right
third, at 45 % opacity (less over the dialog column). A dialog title puts the top at y 0 (title text at y 11,
ascent 18).

## Signal pages (signal_texture.py)

```bash
python3 tools/generate/onboarding/signal_texture.py           # numpy, Pillow, rsvg-convert
python3 tools/generate/onboarding/signal_texture.py --check
```

`signal_title.png` and one `signal_<trade>.png` per trade, 256x256, magic texel `#C35A9F`. Every plane holds distance
fields (128 = edge, 4 texels to 0 or 255), except the title's land mask in R rows 0..127. The rows are repeated in
`SG_FS` of `boundary_shaders.py`. The trade texts must equal SovereignHelp's `TradeText`.

## Spawn globe

```bash
python3 tools/generate/onboarding/globe_model.py           # models, items, textures (python3, numpy, Pillow)
python3 tools/generate/onboarding/globe_model.py --check   # committed files match the source image
```

`sovereignmc:onboarding/globe` (voxel sphere, at most 160 elements, textured from `earth_source.png`) and
`sovereignmc:onboarding/globe_ring` (16 bars in the equator plane). Both span -16..32, 3 blocks before the item
display's scale. SovereignHelp (`onboarding/world/Globe.java`) shows them on item displays with transform `NONE`,
tilted, and turns the sphere. The elements are shaded like blocks on purpose, so no `shade` keys.

## Guide arrow

```bash
python3 tools/generate/onboarding/guide_arrow.py           # model, item, texture (python3, Pillow)
python3 tools/generate/onboarding/guide_arrow.py --check
```

`sovereignmc:onboarding/guide_arrow`: the "GPS" arrow that SovereignHelp (`onboarding/guide/`) floats in front of one
player. The tip points to model +Z; the client turns item displays by 180 degrees, so an unrotated display with
transform `NONE` points to -Z. Barb angles are 45 degrees because clients before 1.21.11 only take steps of 22.5.

# Tutorial Book

`tutorial_book.py` writes the Tutorial Book item and the "Open your Tutorial Book" screen prompt. SovereignHelp uses
both; its side of the contract is "Kits, directions and tutorial" in `SovereignHelp/docs/ONBOARDING.md`.

```bash
python3 tools/generate/onboarding/tutorial_book.py [--client-jar JAR]   # python3, numpy, Pillow
python3 tools/generate/onboarding/tutorial_book.py --check              # committed files are current
```

- **Item:** `assets/minecraft/items/book.json` picks the custom look for the custom model data string
  `sovereignmc:tutorial_book`; every other book stays vanilla. In menus it is the 16x16 icon with the turning globe
  (16 frames), everywhere else a small 3D book.
- **Prompt:** font `sovereignmc:tutorial_prompt`, sent as a subtitle (drawn at 2x, so a texel is one GUI pixel) without a
  shadow. `U+E001`..`U+E009` hold the book in hotbar slot 1..9, `U+E00A` right-click, `U+E00B` find it in the inventory.
  148x124 GUI px: it fits beside the sidebar and above the quest line on a 427x240 GUI.
