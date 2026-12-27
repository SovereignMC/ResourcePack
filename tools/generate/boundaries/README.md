# Boundary wall shader generator

`boundary_shaders.py` writes the SovereignBoundaries wall shader for every client version
from one GLSL source (`WALL_VS` / `WALL_FS` in the script). Never edit the outputs by hand.
The contract with the plugin is `SovereignBoundaries/DESIGN.md` (marker colour, corner order,
styles, palette); change both sides together.

```bash
python3 -I tools/generate/boundaries/boundary_shaders.py           # write all files
python3 -I tools/generate/boundaries/boundary_shaders.py --check   # compile only
tools/verify/boundary_shaders.sh [--includes 1.21.8=DIR] [--strict] # stale check + compile
```

| Client | Output | Notes |
|---|---|---|
| 1.21.8 - 1.21.11 | `assets/minecraft/shaders/core/rendertype_text_background.{vsh,fsh}` (base) | `#version 150`, same trick as the gun shader; see-through variant is another file and stays vanilla |
| 26.1 - 26.1.2 | `format_84/.../rendertype_text_background.{vsh,fsh}` | same names, but vanilla now uses `sample_lightmap`, so it needs its own copy |
| 26.2 | `format_88/.../text_background.{vsh,fsh}` | renamed, `IS_SEE_THROUGH` define; wall code only exists without it |
| 26.3 | `format_97/.../text.{vsh,fsh}` | no background shader: the background is the font's white glyph through `core/text` |

Wall detection: raw `Color.a` byte 5 (before the lightmap multiply). Corner order is
`gl_VertexID % 4` = TL, BL, BR, TR for 1.21.8 - 26.2 (`DisplayRenderer` emits
`(-1,-1) (-1,H) (W,H) (W,-1)`). 26.3 emits BL, BR, TR, TL (`BakedSheetGlyph.buildEffect`) with UVs
(u0,v0) (u0,v1) (u1,v1) (u1,v0), and `FontTexture` insets glyph UVs by 0.01 texel, so that shell reads
the corner from `fract(UV0 * textureSize(Sampler0))` (low/high) instead of the vertex index: 26.x draws
from a shared StagedVertexBuffer whose base vertex need not be a multiple of 4, and gl_VertexIndex
includes it. 26.1 / 26.2 have no UV on the background vertex and still use `gl_VertexID % 4`
(known limit: wrong corners when the base vertex is not a multiple of 4). 26.3 shares the file with all text, so the wall path is only
compiled for the world, non-see-through, non-grayscale variants (`BOUNDARY_WALL`); GUI text,
see-through text and grayscale (TTF) glyphs are untouched. The animation clock is `GameTime`
read in the vertex shader and passed as a flat varying.

`--check` expands each client's `#moj_import` / `#include` files (client jar from
`~/.minecraft/versions`, or `--includes VERSION=jar|dir`) and compiles every define variant:
`glslangValidator` for 1.21 - 26.2, `glslc --target-env=vulkan1.2 -fauto-bind-uniforms` for 26.3
(plain, grayscale, see-through, GUI and the three OIT stages). A version without includes is
skipped unless `--strict`.

## Pinned HUD text (GUI text vertex shader)

The same script writes the fixed-size, edge-pinned HUD text logic (`HUD_VS`, function `hudPin`).
Contract: `SovereignTinsel/docs/HUD_PIN.md` (colour tag, 480-px virtual canvas, maths); the maths is
mirrored in `tools/verify/hud_pin_math.py` (`python3 -I tools/verify/hud_pin_math.py`). Only the
vertex shader changes: a tagged glyph is moved in clip space and drawn with colour
`(c & 0xF0) | 0x08`; untagged text and all world text render as vanilla. Tag test (version 2): `(g & 15) == 11 && (b & 12) == 4`;
`(b & 3) ^ 2` is the lift, 0..3 steps of 128 layout px raised before the pinning scale (lift 0 is the old tag).

| Client | Output | GUI detection |
|---|---|---|
| 1.21.8 - 1.21.11 | `assets/minecraft/shaders/core/rendertype_text.vsh` (base) | `abs(ProjMat[2][3]) < 1e-5` (GUI and world text share the shader) |
| 26.1 - 26.1.2 | `format_84/.../rendertype_text.vsh` | same |
| 26.2 | `format_88/.../text.vsh` | `IS_GUI` define (vanilla's GUI text pipelines) |
| 26.3 | `format_97/.../text.vsh` (shared with the wall shader) | `IS_GUI` define |

`ScreenSize` comes from `globals.glsl` (the Globals UBO) in every version.

## Player model (GUI text)

The script also writes the chest-GUI player model (`PM_VS` / `PM_FS`, functions `playerModelVertex` and
`playerModelColor`). Contract: `SovereignTinsel/docs/PLAYER_MODEL.md`. It needs the fragment shader too, so the
GUI text targets above gain a fragment file: base and `format_84` `rendertype_text.fsh`, `format_88` `text.fsh`
(26.2's vanilla `text.fsh` plus the model under `IS_GUI`), and `format_97`'s shared `text.fsh`.

- Vertex: in the GUI, before `hudPin` (the tags never meet), a glyph with `(g & 15) == 13`, role `b & 3` of 0 or 1,
  and texture coordinates exactly the skin face (`u`, `v` each `8/64` or `16/64`, i.e. a `player` glyph with the hat
  off) is moved over the chest viewport named by the tag. The cursor is the tooltip origin (glyph top-left minus
  `(12, -13)`) for role 1, the viewport centre for role 0. Flat varyings carry the viewport size, cursor and role.
- Fragment: the vanilla entity-box panel (black, 1 px bevel) and an orthographic ray cast against the six vanilla
  `PlayerModel` parts (base box and outer layer each, outer texels with alpha < 0.5 fall through to the box's far
  inner face), skin read with `texelFetch` from `Sampler0`, lit like `Lighting.Entry.ENTITY_IN_UI`, posed like
  `InventoryScreen.extractEntityInInventoryFollowsMouse`, arms swaying with `GameTime`.

Dialogs (contract v2): a glyph whose shadow colour has alpha `0x60..0x6F` carries a dialog viewport
(box `6n x 9n` px, left `floor(Wi/2) + 4dx`, top `clamp(Hi - below, 33, 63) + 4 + 9 line`); its shadow quad
draws the model, and its main quad (colour `#000D02`, tag role 2) is collapsed.

## Onboarding scenes (GUI text)

`SC_VS` / `SC_FS` (functions `sceneVertex`, `sceneColor`) are in all four GUI text shaders, checked before the
player model and the HUD pin. Contract and textures: `tools/generate/onboarding/README.md`.
