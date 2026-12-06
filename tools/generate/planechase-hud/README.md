# planechase-hud

Generates the fonts behind the PlaneChase skinned pilot HUD (boss bar titles drawn downward from a row,
and action bar text pinned to the bottom edge drawn upward).

## Run

```bash
python3 tools/generate/planechase-hud/generate.py   # from the pack root; needs Python 3 and Pillow
```

Deterministic and idempotent. Writes `assets/planechase/textures/font/hud/` (`text.png`, `symbols.png`,
`rect_<H>.png`, `rect_<H>_t.png`, `rect_<H>_s.png`, plus the padded `u_text.png`, `u_symbols.png`, `u_rect_<H>.png`,
`u_rect_<H>_t.png`, `u_rect_<H>_s.png`; 100 PNGs) and `assets/planechase/font/hud/y010.json` .. `y250.json` and
`u001.json` .. `u249.json`, and removes stale `y*.json` / `u*.json` / textures there. Fonts are the same in every pack
format, so no overlay is used. PlaneChase mirrors the contract below in `steer/hud/HudGlyphs.java`.

## Contract (shared with the plugin, never change a codepoint or size)

Every font (`y` and `u` rows) has the same 52 providers and the same code points and advances; only the ascent differs.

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

- `planechase:hud/y<NNN>`, Y = 10..250: every provider has ascent = 10 - Y (glyph top at screen row Y). Provider heights
  are the natural ones: text, symbols 8, big text and big symbols 16, rects their own H.
- `planechase:hud/u<NNN>`, N = 1..249: ascent = N + 7 (8..256) on every provider. A glyph whose top pixel in `y010` is at
  the text line's draw y + 7 has its top at draw y - N in `uNNN`, that is `y010` moved up by N + 7.
- Alpha-1 width pin: the text cell has a pixel at column 4, row 7 and the symbol cell at column 7, row 7 with alpha 1, so
  the advance does not depend on the glyph ink. Rects need none (their ink is the whole W x H).
- Horizontal moves use `sovereignmc:spaces` (0xD0000 + px).

## Upward rows (`planechase:hud/u001` .. `u249`)

For the action bar HUD pinned to the bottom edge (SovereignTinsel `HUD_PIN.md`; the shader only moves glyphs, the
vertical placement still comes from font ascent). Each `uNNN` has exactly the characters and advances of the `yNNN`
fonts and draws every glyph where `y010` does, moved up by N + 7 px.

- Minecraft rejects ascent > height and the font atlas is 256x256 (`tools/verify/glyphs.py` fails larger cells), so the
  largest possible row is N = 249 (ascent 256). The `u_*` textures give every glyph cell 256 rows (`UP_CELL`): the glyph
  stays in the top rows, the rest is transparent padding below it.
- Provider height keeps the scale 1:1: text, rects and symbols use 256; big text and big symbols (same texture, 2x) use 512.
- All 249 rows share the 50 padded textures; only the ascent differs. Padding never changes advances. `textures/font/hud/*.png`
  stays lossless in the release squash, no config change.
- `y010..y250` textures are pixel-identical to before; the y fonts only gained the stripe and big symbol providers.
