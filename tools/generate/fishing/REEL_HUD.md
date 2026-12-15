# Reel minigame HUD ("Tide Window") — glyph contract

Shared between this pack (`tools/generate/fishing/reel_hud.py`, which writes the font and textures) and
ArgentumRevamped (`fishing/reel/TideReelCanvas.java`, which builds one frame per tick as a pinned SovereignTinsel
action bar layer, `HudAnchor.BOTTOM_CENTRE`, lift 0). Change both together. Never renumber a code point.

Font: `sovereignmc:fishing/reel` (`assets/sovereignmc/font/fishing/reel.json`), textures under
`assets/sovereignmc/textures/font/fishing/reel/`. Same in every pack format (no overlay).

## Coordinates

HUD px (one HUD px = one GUI px at Tinsel HUD size 1). x counts from the screen centre. `top` is the
"line mode" top used by `ReelHudCanvas` (7 and more = below the action bar line). A glyph whose top is `top` has
provider `ascent = 7 - top` (font row = top + 3, ascent = 10 - row). The label stays the existing
`planechase:hud` 6 px text at top 8.

Layout (x from centre, total width 194, left edge x = -97):

| Part | x | top | size |
|---|---|---|---|
| rope icon | -97 (+1 when shaking) | 21 | 16 x 16 |
| porthole (glass + water) | -77 | 19 | 154 x 20 |
| water interior (track) | -75 .. +75 | 21 | 150 x 16 |
| bucket icon | +81 | 21 | 16 x 16 |

Track positions are fractions of the 150 px interior: zone x = -75 + round(zoneStart * 150), zone width
= max(4, round((zoneEnd - zoneStart) * 150)); fish x = -75 + round(fish * (150 - 13)).

## Glyphs

Every glyph's advance is its cell width + 1 (the generator puts an alpha-1 width-pin pixel in the last column of the
bottom row of every cell, so the advance never depends on the ink). Glyphs drawn with their own texture colours are
sent with text colour `#FFFFFF`; tinted ones say so.

| Code points | Glyph | Cell | ascent (top) | Colour |
|---|---|---|---|---|
| U+E000..U+E002 | porthole frames 0..2: glass rim with stepped 2 px corners, water (upper band lighter), weeds, seabed; the frames move a 1 px surface sparkle row (advance a frame every 4 ticks) | 154 x 20 | -12 (19) | white |
| U+E010..U+E013 | fish, in-zone orange: E010 right tail-A, E011 right tail-B, E012 left tail-A, E013 left tail-B | 13 x 7 | -18 (25) | white |
| U+E014..U+E017 | the same four, out-of-zone red | 13 x 7 | -18 (25) | white |
| U+E020, U+E021 | net left post, right post (white, 2 px wide, full height) | 2 x 16 | -14 (21) | tint: `#F4EEDC` in zone, `#A99F8A` otherwise |
| U+E030..U+E036 | net mesh, widths 1, 2, 4, 8, 16, 32, 64: top row solid (the net rope), below a diagonal mesh with period 4 px (both diagonals, white alpha ~140, gaps transparent), pattern starting at the cell's own x = 0 | W x 16 | -14 (21) | same tint as the posts |
| U+E040 | bubble (hollow 3 x 3 ring, `#9FD8F5`) | 3 x 3 | -14 (21) | white; lowered by a jump of b px, b = 0..13 |
| U+E050..U+E052 | rope icon: calm, fraying (yellow, stray fibres), breaking (red, more fibres) | 16 x 16 | -14 (21) | white |
| U+E060..U+E06A | bucket, water level 0..10 (level 10 shows a fish tail poking out) | 16 x 16 | -14 (21) | white |
| U+E701..U+E70F / U+E741..U+E74F | jump +1024 b / -1024 b (space provider), b = 1..15 | - | - | - |

The jumps are the band jumps of SovereignTinsel `HUD_PIN.md` v3 (the pinned-HUD shader lowers a tagged glyph by b px
when it sits 1024 b px right of its place). A bubble at depth b is `jump(+b) U+E040 jump(-b)`.

Mesh: a zone of width w is drawn from its left x as the largest mesh widths first (64, 32, ... 1), so the 4 px
pattern stays continuous; then the two posts at x and x + w - 2.

## Draw order (later on top)

porthole, net mesh, posts, bubbles, fish, rope icon, bucket, label.

## Animation (server side, one frame per tick)

- porthole frame = (tick / 4) % 3; fish tail A/B = (tick / 4) % 2; fish faces left while its target is left of it.
- 3 bubbles at interior x 20, 72, 124 (+ (tick / 8 + i) % 3 wobble), depth b = 13 - ((tick + 9 i) / 2) % 14.
- rope state: tension < 0.4 calm, < 0.75 fraying, else breaking; breaking shakes 1 px right on odd ticks.
- bucket level = round(progress * 10).
