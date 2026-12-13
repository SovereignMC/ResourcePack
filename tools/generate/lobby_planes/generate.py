#!/usr/bin/env python3
"""Bake lobby plane schematics into single item models.

    python3 tools/generate/lobby_planes/generate.py JAR_26_3 JAR_1_21_8 [--preview-dir DIR]

The first jar supplies blockstates and models; every referenced texture must exist in
every jar given. Writes assets/sovereignmc/models/lobby_plane/<id>.json,
assets/sovereignmc/items/lobby_plane/<id>.json and planes.json (next to this file).
"""
import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from assets import Assets  # noqa: E402
from nbt import load_schematic  # noqa: E402
from planebuild import build_plane  # noqa: E402

IDS = {"kf51leopard": "kf51"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jars", nargs="+", help="client jars (first = geometry source)")
    ap.add_argument("--pack-dir", default=str(HERE.parents[2]))
    ap.add_argument("--preview-dir")
    a = ap.parse_args()
    pack = Path(a.pack_dir)
    assets = Assets(a.jars)
    manifest = {}
    failed = False
    for path in sorted((HERE / "schems").glob("*.schem")):
        pid = IDS.get(path.stem, path.stem)
        schem = load_schematic(path)
        model, text, rep = build_plane(schem, assets)
        missing = assets.missing_textures(rep["textures"])
        if missing:
            failed = True
            for t, i in missing:
                print("ERROR %s: texture %s missing from %s" % (pid, t, a.jars[i]), file=sys.stderr)
            continue
        mdir = pack / "assets/sovereignmc/models/lobby_plane"
        idir = pack / "assets/sovereignmc/items/lobby_plane"
        mdir.mkdir(parents=True, exist_ok=True)
        idir.mkdir(parents=True, exist_ok=True)
        (mdir / (pid + ".json")).write_text(text, encoding="utf-8")
        (idir / (pid + ".json")).write_text(json.dumps(
            {"model": {"type": "minecraft:model", "model": "sovereignmc:lobby_plane/" + pid}},
            indent=2) + "\n", encoding="utf-8")
        mid = "sovereignmc:lobby_plane/" + pid
        manifest[pid] = {"model": mid, "model_scale": rep["model_scale"]}
        print("== %s (%dx%dx%d)" % (pid, schem.w, schem.h, schem.l))
        print("  blocks=%d elements=%d faces kept=%d culled=%d no_texture=%d bad_atlas=%d" % (
            rep["blocks"], rep["elements"], rep["faces_kept"], rep["faces_culled"],
            rep["faces_no_texture"], rep["faces_bad_atlas"]))
        print("  substituted: %s" % (rep["substituted"] or "none"))
        print("  skipped: %s" % (rep["skipped"] or "none"))
        print("  tinted: %s" % (rep["tinted"] or "none"))
        if rep["dropped_element_keys"]:
            print("  dropped element keys: %s" % rep["dropped_element_keys"])
        print("  model json: %d bytes, %d textures" % (rep["json_bytes"], len(rep["textures"])))
        print('  model = "%s"' % mid)
        print("  model_scale = %d" % rep["model_scale"])
        if a.preview_dir:
            try:
                import preview
                Path(a.preview_dir).mkdir(parents=True, exist_ok=True)
                for p in preview.render(model, assets, str(Path(a.preview_dir) / pid)):
                    print("  preview:", p)
            except ImportError:
                print("  (Pillow missing, preview skipped)")
    (HERE / "planes.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
