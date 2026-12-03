# planechase-hud

Generates the fonts behind the PlaneChase skinned pilot HUD (one boss bar title per pilot).

## Run

```bash
python3 tools/generate/planechase-hud/generate.py   # from the pack root; needs Python 3 and Pillow
```

Deterministic and idempotent. Writes `assets/planechase/textures/font/hud/` (`text.png`, `symbols.png`,
`rect_<H>.png`, `rect_<H>_t.png`) and `assets/planechase/font/hud/y010.json` .. `y250.json`, and removes
stale `y*.json` there. Fonts are the same in every pack format, so no overlay is used.

## Contract (shared with the plugin, never change a codepoint or size)

- Font `planechase:hud/y<NNN>`, Y = 10..250; every provider has ascent = 10 - Y (glyph top at screen row Y).
- Text: ASCII 0x20..0x5F, 5x7 glyphs in 8x8 cells of `text.png`, advance 6 (alpha-1 pixel at column 4, row 7).
- Big text: the same texture at height 16 on U+E600 + (c - 0x20), advance 12.
- Solid rects U+E400 + hi*8 + wi, translucent (alpha 160) U+E480 + hi*8 + wi; heights
  1,2,3,4,5,6,7,8,10,12,16,20,24,32,48,64, widths 1,2,4,8,16,32,64,128; advance W + 1.
- Symbols U+E500..U+E50F in `symbols.png`, advance 9 (alpha-1 pixel at column 7, row 7).
- Horizontal moves use `sovereignmc:spaces` (0xD0000 + px).
