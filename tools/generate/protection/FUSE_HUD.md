# Starter protection HUD ("Fuse"): glyph contract

Shared between this pack (`tools/generate/protection/fuse_hud.py`, which writes the font and textures) and
SovereignHelp (`protection/hud/FuseCanvas.java`, which builds a pinned SovereignTinsel action bar layer,
`HudAnchor.BOTTOM_CENTRE`, lift 2). Change both together. Never renumber a code point.

Font: `sovereignmc:protection/fuse` (`assets/sovereignmc/font/protection/fuse.json`), textures under
`assets/sovereignmc/textures/font/protection/fuse/`. Same in every pack format (no overlay).

## Coordinates

HUD px, x from the screen centre, `top` in line mode, exactly as in `../fishing/REEL_HUD.md`
(`ascent = 7 - top`; `planechase:hud` text row = top + 3). The layer has lift 2 (256 px), so a glyph at `top` is
drawn `72 + 256 - top` HUD px above the bottom edge: the frame spans 190..210. That clears the hearts and
SovereignHelp's task line when the HUD size suits the screen (size 2 at 1080p, 3 at 1440p, 4 at 4K).

Total width 194, left edge x = -97:

| Part | x | top | size |
|---|---|---|---|
| label (6 px `planechase:hud` text) | centred on 0 | 107 | |
| keg icon | -97 | 120 | 16 x 16 |
| frame (rim, dark inside, ash trail) | -77 | 118 | 154 x 20 |
| interior (track) | -75 .. +75 | 120 | 150 x 16 |
| shield icon | +81 | 120 | 16 x 16 |

The rope and the ash trail follow `wave(x) = round(2 * sin(2 * pi * x / 64))`, x = interior column, half away from zero.

## Glyphs

Advance = cell width + 1, pinned by an alpha-1 pixel in the last column of the bottom row of every cell. All are
sent with text colour `#FFFFFF`.

| Code points | Glyph | Cell | ascent (top) |
|---|---|---|---|
| U+E000 | frame: rim as the fishing porthole (`#CFE6F2`, stepped corners), inside `#1B232C`, bottom interior row `#11161C`, dotted ash trail `#57504A` along the wave over the whole track | 154 x 20 | -111 (118) |
| U+E010 + n | keg: n = 0 normal, n = 1 glowing (last minute, lit eyes and rim) | 16 x 16 | -113 (120) |
| U+E020 | shield | 16 x 16 | -113 (120) |
| U+E030..U+E033 | spark frames 0..3, centred on cell column 6, row 6 | 13 x 13 | -113 (120) |
| U+E100 + 0x80 * log2(w) + i | rope piece of width w (1, 2, 4, 8, 16, 32, 64) for interior columns i * w .. i * w + w - 1 modulo 64, i = 0 .. 64 / w - 1; opaque background behind the rope hides the ash trail | w x 16 | -113 (120) |
| U+E701..U+E70F / U+E741..U+E74F | jump +1024 b / -1024 b (space provider), b = 1..15 | - | - |

Rope blocks by width: U+E100 (1), U+E180 (2), U+E200 (4), U+E280 (8), U+E300 (16), U+E380 (32), U+E400 (64).

The jumps are the band jumps of SovereignTinsel `HUD_PIN.md` v3: `jump(+b) glyph jump(-b)` lowers the glyph by b px.

## Drawing

p = remaining / total, clamped to 0..1. e = ceil(p * 150) rope columns are left (0 only at p = 0).

1. frame;
2. rope: from column 0, largest widths first (64, 64, then 16, 4, 2, 1 as needed), so each piece starts at a
   multiple of its width: piece index i = (start mod 64) / w;
3. spark: centre column c = e clamped to 2 .. 147 (its 5 px body stays inside the track), cell x = -75 + c - 6,
   band = 2 + wave(c) (0..4), frame = (tick / 4) % 4;
4. keg (glowing on alternate frames during the last 60 s), shield, label.

Label: `PROTECTED m:ss` (`h:mm:ss` from one hour), `#D8DCE2`; `#E6C23C` in the last 5 minutes; `#FF5A4A` in the last minute.
