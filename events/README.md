# SovereignMC Events pack

A second, small resource pack for the Events server. The Events server's SovereignChristmas `pack`
module sends it on join, layered on top of the main SovereignMC pack (which the proxy sends), so it may use everything the main pack ships (the gun
viewmodel core shaders, `sovereignmc:misc/sniper_scope`, fonts) without copying it.

Contents (all generated, never edit by hand):

| Path | Contents |
|---|---|
| `assets/weapons/items/<id>.json` | Item definition of the Christmas sniper `xmas_sniper` (WeaponMechanics sets `item_model` to `weapons:<id>`; no `custom_model_data` threshold, no `feather.json` entry) |
| `assets/weapons/models/item/<id>.json`, `textures/item/gun/<id>.png` | Vanilla item models (GUI, ground, third person) |
| `assets/weapons/{models,textures}/item/objmc/<id>` | First-person sgvm viewmodels (drawn by the main pack's core shaders) |

Only `xmas_sniper` lives here. `xmas_ak` and `xmas_lmg` moved into the main pack (`assets/weapons/...`, same
`weapons:<id>` item definitions) because the Nations server only receives the main pack; the Events server still
gets them through the main pack. The gun keeps the `weapons` namespace with an id unused by the main pack.
Regenerate it with its script
(`python3 tools/generate/guns/xmas_sniper.py`; the AK and LMG scripts `xmas_ak.py`, `xmas_lmg.py` write to the main pack; see
`tools/generate/guns/README.md`). The scripts also merge their animation tables into
`tools/generate/guns/objmc_animations.json` and `../SovereignGuns/src/main/resources/objmc_animations.json`;
the reload lengths (`RELOAD_TICKS` in `viewmodel_bake.py`: xmas_ak 40, xmas_lmg 80, xmas_sniper 40) must
match the WeaponMechanics `Reload_Duration`.

## Build

```bash
tools/events/build.sh                  # check references, write events/events-pack.zip, print its SHA-1
tools/events/build.sh --dest DIR       # also copy it to DIR/SovereignMC-Events.zip
```

The zip (`pack.mcmeta`, `pack.png`, `assets/**`, fixed 1980-01-01 timestamps, so rebuilds are
byte-identical) is gitignored. PNGs are zipped as they are: the objmc data textures must stay lossless,
never run them through an optimiser. The build fails when an item-definition model, model parent or
texture reference resolves neither inside `events/` nor in the main pack.

## Release (CI)

`.github/workflows/events-release.yml` runs on every push to `main` that touches `events/**` or
`tools/events/**` (and by hand via workflow_dispatch). It runs `tools/events/build.sh` and uploads to the
fixed release **`EventsPack`**, which is never marked latest (the proxy serves the main pack from
`releases/latest`, so this release must not take its place; the main `squash-release.yml` ignores `events/`):

| Asset | Contents |
|---|---|
| `events-pack-<sha1>.zip` | the pack; one asset per version, the newest 10 are kept |
| `events-hash.txt` | the SHA-1 of the newest zip (uploaded after the zip) |

SovereignChristmas (`modules.pack`) reads
`https://github.com/SovereignMC/ResourcePack/releases/download/EventsPack/events-hash.txt` at enable,
`/christmas reload` and every `refresh-minutes` (10), and offers
`.../EventsPack/events-pack-{sha1}.zip`. A changed hash means a new pack id, so online players get the new
version without rejoining. Same idea as the main pack's `hash.txt`, but each version has its own URL.
