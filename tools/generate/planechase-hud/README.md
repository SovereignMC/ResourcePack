# planechase-hud

Generates the fonts behind the PlaneChase skinned pilot HUD (boss bar titles drawn downward from a row,
and action bar text pinned to the bottom edge drawn upward).

## Run

```bash
python3 tools/generate/planechase-hud/generate.py   # from the pack root; needs Python 3 and Pillow
```

Deterministic and idempotent. Writes `assets/planechase/textures/font/hud/` (`text.png`, `symbols.png`, their 2x `text_big.png` and `symbols_big.png`, and one PNG per
rect glyph: `rect_<H>_<W>.png` solid, `rect_<H>_<W>_t.png` translucent, `rect_<H>_<W>_s.png` stripe; 388 PNGs) and
`assets/planechase/font/hud/y010.json` .. `y258.json`, and removes stale `y*.json` / `u*.json` / textures there. Fonts
are the same in every pack format, so no overlay is used. PlaneChase mirrors the contract below in
`steer/hud/HudGlyphs.java`.

## Contract (shared with the plugin, never change a codepoint or size)

Every font (`y` row) has the same 388 providers and the same code points and advances; only the ascent differs.

| Class | Code points | Meaning | Advance |
|---|---|---|---|
| Text | U+0020..U+005F | 5x7 glyphs, upper case only (ASCII 0x20..0x5F; lower case is not present, use upper-case `X` for a multiplier) | 6 |
| Big text | U+E600 + (c - 0x20), U+E600..U+E63F | the same glyphs drawn 2x | 12 |
| Solid rect | U+E400 + hi*8 + wi, U+E400..U+E47F | white, alpha 255 | W + 1 |
| Translucent rect | U+E480 + hi*8 + wi, U+E480..U+E4FF | white, alpha 160 | W + 1 |
| Stripe rect | U+E580 + hi*8 + wi, U+E580..U+E5FF | 45 degree bands, pixel (x, y) is "on" when ((x + y) div 2) is even: white alpha 153 (60%), else black alpha 89 (35%); the on bands tint with the text colour | W + 1 |
| Symbols | U+E500..U+E50F | 16 symbols in `symbols.png`, 8x8 cells | 9 |
| Big symbols | U+E510..U+E51F | the same 16 symbols at 2x (height 16) | 18 |

Rect heights `hi` = index into 1,2,3,4,5,6,7,8,10,12,16,20,24,32,48,64; widths `wi` = index into 1,2,4,8,16,32,64,128
(the glyph is W px wide and H px tall).

Symbol indices (add to U+E500, or U+E510 for the big set):

| Index | Shape | | Index | Shape |
|---|---|---|---|---|
| 0 | down triangle, 7 wide | | 8 | up triangle, small (5 wide) |
| 1 | up triangle, 7 wide | | 9 | vertical bar 1x4 |
| 2 | right-pointing triangle | | 10 | vertical bar 1x7 |
| 3 | left-pointing triangle (bar pointer) | | 11 | hollow square 7x7 |
| 4 | diamond 5x5 | | 12 | filled disc 5x5 |
| 5 | small diamond 3x3 | | 13..15 | empty (width pin only) |
| 6 | dot (1 px) | | | |
| 7 | down triangle, small (5 wide) | | | |

Rows:

- `planechase:hud/y<NNN>`, Y = 10..258: every provider has ascent = 10 - Y (glyph top at screen row Y). Provider heights
  are the natural ones: text, symbols 8, big text and big symbols 16, rects their own H.
- Alpha-1 width pin: the text cell has a pixel at column 4, row 7 and the symbol cell at column 7, row 7 with alpha 1, so
  the advance does not depend on the glyph ink. Rects need none (their ink is the whole W x H).
- Horizontal moves use `sovereignmc:spaces` (0xD0000 + px).

## Texture layout (memory)

The client decodes the image of every bitmap provider separately, once per provider per font file, so a provider's image
size is paid 249 times here. The fonts therefore stay small (about 100 MiB decoded in total; `tools/verify/font_memory.py`
enforces a pack-wide budget):

- Text and symbols use `text.png` (128x32) and `symbols.png` (128x8) at height 8. Big text and big symbols use their
  own pre-doubled sheets, `text_big.png` (256x64, 16 px cells, width pin at column 10) and `symbols_big.png` (288x16,
  18 px cells, width pin at column 16), at height 16 and scale 1, so their advances are 12 and 18. Drawing the 8 px
  sheets at height 16 would double only the ink, not the +1: 5 x 2 + 1 = 11 and 8 x 2 + 1 = 17, which left every big
  glyph 1 px short of the contract and shifted PlaneChase's pinned layers.
- One provider per rect glyph (kind, H, W), `chars` = that one code point, `height` = H.
- Solid and translucent rects are single-colour, so they are drawn scaled: with s = gcd(W, H) the image is (W/s) x (H/s),
  fully white (alpha 255 / 160) and the provider height H gives scale s. The client sizes a glyph as ink width x scale and
  takes the advance as `(int)(0.5 + ink width * scale) + 1`, so the ink is W x H and the advance W + 1, exactly as with a
  1:1 image.
- Stripe rects need the bands at 1:1: the image is W x H.
- The squash release keeps `textures/font/hud/*.png` lossless (glob in `squash-release.yml`).

## Above the action bar line (no upward rows)

There are no `u` rows any more. Minecraft rejects ascent > height, so a raised glyph needed a cell padded to its full
height (up to 256 rows, 2x for big text) and 249 such fonts decoded to about 12 GiB, which crashed clients.

Placement above the line is done by the PlaneChase pinned layers with a Tinsel shader lift (SovereignTinsel
`HUD_PIN.md`, version 2): a layer part above the line is drawn with `y` rows and sent with lift 2, which the GUI text
vertex shader (`tools/generate/boundaries/boundary_shaders.py`) applies as 256 layout px upward before pinning. For a glyph
whose top, relative to the action bar line, is t <= -1 (above it), use row Y = t + 259 (t = -1 gives Y = 258, the largest
row); the lift supplies the remaining 256 px. Parts at or below the line use lift 0 and the normal rows.
