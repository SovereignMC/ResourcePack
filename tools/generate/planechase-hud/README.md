# planechase-hud

Generates the fonts behind the PlaneChase skinned pilot HUD (boss bar titles drawn downward from a row,
and action bar text pinned to the bottom edge drawn upward).

## Run

```bash
python3 tools/generate/planechase-hud/generate.py   # from the pack root; needs Python 3, Pillow and numpy
```

Deterministic and idempotent. Writes `assets/planechase/textures/font/hud/` (`text.png`, `symbols.png`, their 2x `text_big.png` and `symbols_big.png`, and three rect sheets
per rect height: `rect_<H>_n.png`, `rect_<H>_w.png`, `rect_<H>_s.png`; `craft_icons.png`, `craft_icons_small.png`, `dial.png`, `hub.png`; 56 PNGs) and
`assets/planechase/font/hud/y010.json`, `y074.json`, `y138.json`, `y202.json`, and removes stale `y*.json` / `u*.json` / textures there. Fonts
are the same in every pack format, so no overlay is used. PlaneChase mirrors the contract below in
`steer/hud/HudGlyphs.java`.

## Contract (shared with the plugin, never change a codepoint or size)

Every font (`y` band font) has the same 56 providers (55 bitmap plus one space provider) and the same code points and advances; only the ascent differs.
The one exception is the dial: `y138` and `y202` have a 57th provider with the dial frames, `y010` and `y074` do not.

| Class | Code points | Meaning | Advance |
|---|---|---|---|
| Text | U+0020..U+005F | 5x7 glyphs, upper case only (ASCII 0x20..0x5F; lower case is not present, use upper-case `X` for a multiplier) | 6 |
| Big text | U+E600 + (c - 0x20), U+E600..U+E63F | the same glyphs drawn 2x | 12 |
| Solid rect | U+E400 + hi*8 + wi, U+E400..U+E47F | white, alpha 255 | W + 1 |
| Translucent rect | U+E480 + hi*8 + wi, U+E480..U+E4FF | white, alpha 160 | W + 1 |
| Stripe rect | U+E580 + hi*8 + wi, U+E580..U+E5FF | 45 degree bands, pixel (x, y) is "on" when ((x + y) div 2) is even: white alpha 153 (60%), else black alpha 89 (35%); the on bands tint with the text colour | W + 1 |
| Symbols | U+E500..U+E50F | 16 symbols in `symbols.png`, 8x8 cells | 9 |
| Big symbols | U+E510..U+E51F | the same 16 symbols at 2x (height 16) | 18 |
| Small craft icons | U+E780 + i, U+E780..U+E78F | Movecraft craft silhouettes, 16x16 cells (`craft_icons_small.png`, 256x16, height 16, scale 1), 2x2 max-alpha downscale of the big cell, alpha-1 width pin at column 15, row 15 | 17 |
| Big craft icons | U+E790 + i, U+E790..U+E79F | the same silhouettes, 32x32 cells (`craft_icons.png`, 512x32, height 32, scale 1), alpha-1 width pin at column 31, row 31 | 33 |

| Dial frames | U+E800 + v, v = 0..60 (U+E800..U+E83C) | rev dial at v/60 of full, `dial.png` (8 x 8 cells of 192x176 texels, height 88, drawn 96 x 88), full colour: send white | 97 |
| Hub ring | U+E840 | white ring, radius 19.25 to 21, centred in 48 x 48 (`hub.png`, 96x96 cells, height 48); text colour tints it | 49 |
| Hub disc | U+E841 | dark centre (`#0A0E16`), radius 19.5, same box; draw it before the ring, in white | 49 |

Dial frames exist only in `planechase:hud/y138` and `y202` (`dial.FONT_ROWS`), where the plugin draws them (screen rows
138..258; a plugin test asserts it); in `y010` and `y074` they are missing-glyph boxes. The hub glyphs are in all four
fonts (the plugin draws them in `y202`). The dial and hub art is ported from PlaneChase `docs/design/car-hud.html` (`dial.py`). Their advances are pinned by an
alpha-1 texel in each cell's bottom-right corner.

Rect heights `hi` = index into 1,2,3,4,5,6,7,8,10,12,16,20,24,32,48,64; widths `wi` = index into 1,2,4,8,16,32,64,128
(the glyph is W px wide and H px tall).

Craft icon index i (both sizes), in this order: 0 generic, 1 corvette, 2 destroyer, 3 light_cruiser, 4 heavy_cruiser,
5 battlecruiser, 6 battleship, 7 freighter, 8 ifv, 9 mbt, 10 truck, 11 train, 12 shipyard, 13 turret, 14 fighter,
15 cargoplane. Source: `assets/sovereignmc/textures/font/plate/craft_<name>.png` and `generic.png` (32x48, all ink in
the top 32 rows, which the generator asserts; the generator reads them, never changes them). Ink is white/grey with
hard alpha (0 or 255), so text colour tinting works. Ascent follows the font rule (10 - Y).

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

Rows (contract version 3, SovereignTinsel `HUD_PIN.md` v3):

- Four fonts `planechase:hud/y010`, `y074`, `y138`, `y202` (Y = 10 + 64 n, n = 0..3). Every provider has ascent = 10 - Y
  (glyph top at screen row Y). Provider heights are the natural ones: text, symbols 8, big text and big symbols 16,
  rects their own H.
- A glyph whose top is at screen row R (10..258) uses font Y = 10 + 64 * floor((R - 10) / 64) and band
  b = (R - 10) % 64. The run text is `jump(+b)` + glyphs + `jump(-b)`.
- Jump code points (a `space` provider in every font): U+E700 + b advances +1024 * b, U+E740 + b advances -1024 * b,
  b = 1..63. The pinned-HUD GUI text vertex shader (`tools/generate/boundaries/boundary_shaders.py`, `hudPin`) decodes
  b = floor((x - hw) / 1024 + 0.5) for tagged glyphs, moves them back by 1024 * b px and lowers them by b px (before the
  lift). Band 0 is unchanged, so every version 1/2 user is unaffected. Only tagged (pinned) text is decoded.
- Alpha-1 width pin: the text cell has a pixel at column 4, row 7 and the symbol cell at column 7, row 7 with alpha 1, so
  the advance does not depend on the glyph ink. Rects need none (their ink is the whole W x H).
- Horizontal moves use `sovereignmc:spaces` (0xD0000 + px).

## Texture layout (memory)

Every provider is loaded once per font file, so each one is paid 4 times here, twice over:

- its image is decoded separately (native memory), so the sheets stay small: about 0.8 MiB decoded per font without the dial, 3.2 MiB for the four; the dial sheet adds
  8.3 MiB per font, 16.5 MiB for the two that carry it;
- it costs a fixed chunk of Java heap (its own code point map, about 20 KiB) whatever its size, and that counts against
  the player's `-Xmx`. One provider per rect glyph (388 per font, 96,678 in all) ran 2 GiB clients out of heap on join,
  so the rects share providers: 56 or 57 per font (with the jump space provider), 226 in all.

`tools/verify/font_memory.py` enforces pack-wide budgets for both (decoded MiB and provider count).

- Text and symbols use `text.png` (128x32) and `symbols.png` (128x8) at height 8. Big text and big symbols use their
  own pre-doubled sheets, `text_big.png` (256x64, 16 px cells, width pin at column 10) and `symbols_big.png` (288x16,
  18 px cells, width pin at column 16), at height 16 and scale 1, so their advances are 12 and 18. Drawing the 8 px
  sheets at height 16 would double only the ink, not the +1: 5 x 2 + 1 = 11 and 8 x 2 + 1 = 17, which left every big
  glyph 1 px short of the contract and shifted PlaneChase's pinned layers.
- Rects share three providers per height H (so 48 in all), each a row of left-aligned cells. The client takes a glyph's
  advance from its ink width in the cell times the provider scale (provider height / cell height),
  `(int)(0.5 + ink width * scale) + 1`, so ink W wide drawn at scale s gives W + 1 however wide the cell is:
  - `rect_<H>_n.png`: widths 1, 2, 4, 8 of solid, translucent and stripe (12 cells), 8 x H cells at scale 1.
  - `rect_<H>_w.png`: widths 16..128 of solid then translucent (8 cells). They are single-colour, so they are drawn
    scaled: with g = gcd(H, 16) the cells are (128/g) x (H/g), the ink (W/g) x (H/g), and provider height H gives
    scale g (every wide W is a multiple of 16).
  - `rect_<H>_s.png`: stripe widths 16..128 (4 cells), 128 x H cells at scale 1, since the bands must stay 1:1. The
    band pattern starts at the cell's own (0, 0), as before.
- The squash release keeps `textures/font/hud/*.png` lossless (glob in `squash-release.yml`).

## Above the action bar line (no upward rows)

There are no `u` rows any more. Minecraft rejects ascent > height, so a raised glyph needed a cell padded to its full
height (up to 256 rows, 2x for big text) and 249 such fonts decoded to about 12 GiB, which crashed clients.

Rows Y above 10 are the band fonts, so "row Y" below means screen row Y (font and band as in Rows). Placement above the line is done by the PlaneChase pinned layers with a Tinsel shader lift (SovereignTinsel
`HUD_PIN.md`, version 2): a layer part above the line is drawn with `y` rows and sent with lift 2, which the GUI text
vertex shader (`tools/generate/boundaries/boundary_shaders.py`) applies as 256 layout px upward before pinning. For a glyph
whose top, relative to the action bar line, is t <= -1 (above it), use row Y = t + 259 (t = -1 gives Y = 258, the largest
row); the lift supplies the remaining 256 px. Parts at or below the line use lift 0 and the normal rows.
