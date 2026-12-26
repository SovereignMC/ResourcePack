# Fishing generators

The sprite scripts read every value from YAML; edit the config, not the code. They need
`python3` with Pillow and PyYAML (`pip install pillow pyyaml`).

| Command | Config | Writes |
|---|---|---|
| `python3 tools/generate/fishing/fish_sprites.py [--sheet ignored/fish_sheet.png]` | `fish.yml` | 32x32 fish icons `argentum:item/fish/<id>`, their models and item definitions `argentum:fish/<id>` |
| `python3 tools/generate/fishing/bait_sprites.py [--sheet f.png]` | (script constants) | 16x16 bait icons `argentum:item/bait/<id>`, models and item definitions `argentum:bait/<id>` (plugin items `<id>`: worm_bait, shrimp_bait, leech_bait, squid_bait, glowing_bait, magma_bait, golden_bait, prismatic_bait) |
| `python3 tools/generate/fishing/reel_hud.py [--pack-dir .] [--preview PNG]` | (script constants, contract `REEL_HUD.md`) | reel minigame HUD font `sovereignmc:fishing/reel` (`font/fishing/reel.json`) and its sheets under `textures/font/fishing/reel/`; removes stale PNGs there |
| `python3 tools/generate/fishing/rod_bake.py [--only <id>] [--no-previews]` | `rods.yml` | rod item definition `argentum:<id>`, third-person model, sgvm viewmodel + data texture, `rod_animations.json` |

## Fish icons

`fish.yml` holds the output paths and sprite size, the drawing style, rarity overlays, body
templates (proportions; every fish is scaled to fill the canvas) and the species list (real-world
fish: id, name, template, colours, patterns, rarity, habitat, weight). A species can override any
template entry under `shape` (fins, snout, tail, eyes, barbels, teeth, lure ...) and add `fin_spots`
or `fin_edge`. The legend at the top of the `templates:` block and the module docstring describe the
drawing model. `--sheet` writes a 4x contact sheet of all fish (15 columns, sorted by id; `--labels`
adds the ids) before you write the pack; output is deterministic.

Bestiary size: 606 entries (561 fish, 45 non-fish items) in 19 habitats (ocean, warm_ocean, deep_ocean, cold_ocean,
frozen_ocean, reef, river, cold_river, jungle_river, lake, pond, swamp, mangrove, cave, desert, lava,
nether). Rarities: junk, common, uncommon, rare, legendary, mythical, exotic, secret (the last two are the tiers above
mythical; see `docs/fishing/fishing_proposal.md` 4.1 in ArgentumRevamped).

Templates can `extends: <other template>` (the named template's entries, deep-merged under the new ones), which is how
`hammerhead`, `thresher`, `flat_round`, `goby`, `sturgeon` and `box` are built. Ray-type templates (`kind: ray`):
`ray`, `skate`, `guitarfish`, `stingray`, `manta`; `needle` (pipefish, needlefish), `seahorse` (path).

### Non-fish catches (`kind:` on a species)

A species with `kind: gemstone | relic | fragment | seed` is a catchable item, not a fish. It is a normal entry
(`rarity`, `habitat`, `weight_kg` in kg, `colors`) whose template has `kind: item` and an `item:` block drawn by
`draw_item` (`gem_brilliant|emerald|pear|cabochon|pearl|cluster`, `relic_disc|tablet|urn|idol`,
`frag_shard|chunk`, `seed_oval|round|pod`). Colours: `back` the main material, `belly` the light tone, `fin` the dark
tone / rock, `accent` the glow, sprout or glyph colour. The plugin generator reads `kind` (default `fish`) and gives
the item a non-edible material and a "Type" lore line. All names of these items are original to this mod.


## Rod viewmodels (core shader, not BetterModel)

Rods are modelled and animated in Blockbench and saved under `tools/art/fishing/` (never
`bbmodels/`, which the release runs through BetterModel). `rod_bake.py` imports the .bbmodel
into `guns/gunlib.GunModel` (bones, cubes, keyframes; cube colours sampled from the texture),
adds the skinned arms and the hand targets from `rods.yml`, and bakes it with
`guns/viewmodel_bake.bake` using the rod animation slot table. The same core shaders that draw
the gun viewmodels draw the rod and the player's arms in first person.

Plugin contract (same tint layout as the guns, see AGENTS.md "Gun viewmodel core shader"):
set the rod's `item_model` to `argentum:<id>` and write `custom_model_data` colours:
`colors[0] = (slot * 160 + start_tick) << 13`, `colors[k]` = arm slot k from the player's
skin (`guns/objmc_arm_slots.json`). Slots are `bake.animations` in `rods.yml`
(`rod_animations.json` lists frames, loop and length per rod); slot 2 must be the resting
animation because the shader falls back to it.

Every rod shares the t1 rig. `rods.yml` `defaults:` holds the settings of `argentum_rod_t1`
(points, hand targets, poles, equip/unequip, display) and is deep-merged under each `rods`
entry (dicts merge key by key, lists and scalars replace), so a rod entry is usually one line:
`{id, name}` plus `item_model_scale` when its model is longer than t1 (tip ornaments past
z = -46.5 need 0.8 to stay inside the vanilla -16..32 element bounds). `source` defaults to
`tools/art/fishing/<id>.bbmodel`; `--only` rejects unknown ids.

The 36 craftable proposal rods (`anchor_n_chain` ... `requiem`) were made by loading
`argentum_rod_t1.bbmodel` in Blockbench and reshaping it, so every bbmodel keeps the root bone
`rod` (grip at the origin, blank along -Z), the bend chain, the `reel`, `spool` and `crank`
bones, the fore grip at z -10.5..-8.5, the crank knob at x 1.95 and the five animations.

Bend rig: the blank flexes through a chain of nested groups inside `rod`, each pivoting on the
rod axis (x = y = 0) at the start of its segment, with zero rest rotation:
`bend_1` (z -10.5, end of the fore grip: `blank_1` and the first two guides/wraps) >
`bend_2` (z -21: `wrap_ferrule`, `blank_2`, guides 3-4) > `bend_3` (z -33: `wrap_ferrule_2`,
`blank_3`, guides 5-6 and the decorations on that section) > `bend_4` (z -45, the end of
`blank_3`: every cube reaching past z -44.85, i.e. the tip top and the tip ornament). The joints
sit on the existing cube boundaries because a cube belongs to one bone; never split a blank
cube for a joint. Decorations follow the segment they sit on (celestial_rod's orbit rings and
north_pole's snow cap are in `bend_1`). The bend keys are x rotations: `cast` loads the blank
backward in the back swing, bends the tip back while the rod whips forward, springs past
straight and settles (outer joints lag the inner ones by up to 0.035 s); `reel` holds a light
tip-down bend with a small wobble; `bite` twitches the tip down twice; `catch` starts from the
`reel` bend. Every joint is keyed in Blockbench; the baker treats them like any other bone
(nested groups and keyframes on non-root bones were already supported), so the only cost is
one more bone matrix (12 texels) per frame. The keys are identical on every rod (the blank
sections are the same length on all of them); to retune them, change them in one rod and
repeat the change on the others with a Blockbench script.

First-person placement is set in `bake:` and applies to the viewmodel only (the item model
and its texture keep the modelled size): `hip_grip` (camera-space grip point), `hip_yaw`,
`hip_pitch` (added to the idle pitch of `rod`) and `viewmodel_scale` (uniform scale of the
whole rod about the grip; the arms are not scaled, and hand targets on the rod scale with it).
The rod points almost straight into the screen, so a steeper pitch only lifts the tip toward
the top of the screen; it reads shorter when the tip ends lower and further from the screen
centre. Keep
that when editing one: moving the fore grip or the knob needs that rod's own `points` /
`hands` in `rods.yml`. Name cubes for the material rules (`cork`, `blank`, `wrap`, `line`,
`gem`) and paint each cube one flat colour: the baker only reads the mean colour of a cube's
north face. Use 22.5 degree single-axis cube rotations or the vanilla item model snaps them.
Blockbench runs as a Flatpak here, so it can only open and save under `~/Documents`; save
there and copy the file into `tools/art/fishing/`.

Client mods that move the first-person item (OverflowAnimations "Fishing rod version: 1.7" turns
fishing rods 180 degrees, its legacy item positions rotate and scale them) used to throw the whole
rod viewmodel ~1.5 blocks to the right. The shader now detects a hand pose no vanilla swing explains
and pins the viewmodel to its baked rest pose instead (no bob or equip dip on such clients).

Quad reduction (`rod_bake.py`, bake time only; the bbmodels keep every cube, the textures do not
depend on it and skin arm quads are never touched):

- Hidden faces: a face covered entirely by the union of the other opaque cubes (contained or in
  flush contact, rotations and inflate included) is dropped, and so are elements left without
  faces. In the viewmodel only cubes of the same bone cover each other, because bones move against
  each other; the item model never animates, so any of its cubes may cover a face there
  (`bake.cull_item_across_bones`, default true). `bake.cull_hidden_faces: false` turns culling off.
  `bake.cull_sliver_px` (default 0) also drops faces whose uncovered parts are all narrower than
  that many model px, which can leave hairline cracks.
- Dropped details: `bake.drop_cubes` in `rods.yml` names small shared t1 cubes to leave out. A cube
  stays anyway when removing it would leave another cube without a touching path to the grip (so
  the spool core and the butt cap end remain on most rods). A rod entry can keep more with
  `keep_cubes: [name, ...]`. Compare renders before adding names; cubes near the camera, such as
  the handle bands, change the first-person look noticeably.

Cubes are not merged: each face has its own painted bevel, so a merge would change the look.

Known limit: the client draws the fishing line from the vanilla hand position, not from the
baked rod tip. Check the line in 1.21.8 and 26.x before modelling more rods.

The data textures (`assets/argentum/textures/item/tools/rod/sgvm/*.png`) are exempt from
PackSquash quantization in `squash-release.yml`; keep that entry if the folder moves.

## Reel HUD font

`reel_hud.py` draws the "Tide Window" glyphs (pure pixel art, needs only Pillow) exactly per `REEL_HUD.md`.
Same-size cells share one sheet and provider (11 providers: porthole, fish, 2x16 posts + mesh 2, mesh 1/4/8/32/64,
16x16 rope + bucket + mesh 16, bubble, plus the jump space provider); mesh cells of different widths cannot share a
sheet because the width pin sits in each cell's last column. The PNGs are excluded from PackSquash quantization in
`squash-release.yml`. `--preview PNG` writes a 4x contact sheet and an example frame (not into the repo).
