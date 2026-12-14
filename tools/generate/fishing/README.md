# Fishing generators

Both scripts read every value from YAML; edit the config, not the code. They need
`python3` with Pillow and PyYAML (`pip install pillow pyyaml`).

| Command | Config | Writes |
|---|---|---|
| `python3 tools/generate/fishing/fish_sprites.py [--sheet ignored/fish_sheet.png]` | `fish.yml` | 32x32 fish icons `argentum:item/fish/<id>`, their models and item definitions `argentum:fish/<id>` |
| `python3 tools/generate/fishing/rod_bake.py [--only <id>] [--no-previews]` | `rods.yml` | rod item definition `argentum:<id>`, third-person model, sgvm viewmodel + data texture, `rod_animations.json` |

## Fish icons

`fish.yml` holds the output paths and sprite size, the drawing style, rarity overlays, body
templates (proportions; every fish is scaled to fill the canvas) and the species list (real-world
fish: id, name, template, colours, patterns, rarity, habitat, weight). A species can override any
template entry under `shape` (fins, snout, tail, eyes, barbels, teeth, lure ...) and add `fin_spots`
or `fin_edge`. The legend at the top of the `templates:` block and the module docstring describe the
drawing model. `--sheet` writes a 4x contact sheet of all fish (15 columns, sorted by id; `--labels`
adds the ids) before you write the pack; output is deterministic.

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
`rod` (grip at the origin, blank along -Z), the `blank_a/b/c`, `reel`, `spool` and `crank`
bones, the fore grip at z -10.5..-8.5, the crank knob at x 1.95 and the five animations. Keep
that when editing one: moving the fore grip or the knob needs that rod's own `points` /
`hands` in `rods.yml`. Name cubes for the material rules (`cork`, `blank`, `wrap`, `line`,
`gem`) and paint each cube one flat colour: the baker only reads the mean colour of a cube's
north face. Use 22.5 degree single-axis cube rotations or the vanilla item model snaps them.
Blockbench runs as a Flatpak here, so it can only open and save under `~/Documents`; save
there and copy the file into `tools/art/fishing/`.

Known limit: the client draws the fishing line from the vanilla hand position, not from the
baked rod tip. Check the line in 1.21.8 and 26.x before modelling more rods.

The data textures (`assets/argentum/textures/item/tools/rod/sgvm/*.png`) are exempt from
PackSquash quantization in `squash-release.yml`; keep that entry if the folder moves.
