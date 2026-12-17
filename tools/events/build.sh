#!/usr/bin/env bash
# Build the SovereignMC Events pack (ResourcePack/events, layered on top of the main pack on the Events
# server) into events/events-pack.zip and print its SHA-1.
#
#   tools/events/build.sh                       # check references + build
#   tools/events/build.sh --dest DIR            # also copy it to DIR/SovereignMC-Events.zip (repeatable)
#
# The zip holds pack.mcmeta, pack.png and assets/** with fixed 1980-01-01 timestamps (byte-identical
# rebuilds, like the main build.sh). Files are stored as they are: no PNG optimisation, so the sgvm data
# textures (assets/weapons/textures/item/objmc/*.png) stay lossless. Before zipping, every item-definition
# model, model parent and model texture reference must resolve inside events/ or the main pack.
set -euo pipefail

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"   # ResourcePack/
dests=()
while [[ $# -gt 0 ]]; do
    case "$1" in
        --dest) shift; dests+=("${1:?--dest needs a directory}") ;;
        *) echo "unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

python3 -I - "$repo" <<'PY'
import hashlib
import json
import pathlib
import re
import sys
import zipfile

repo = pathlib.Path(sys.argv[1])
pack = repo / "events"
LOC = re.compile(r"^[a-z0-9_.-]+:[a-z0-9_./-]+$")


def die(msg):
    print(f"events pack: {msg}", file=sys.stderr)
    sys.exit(1)


def ns_path(ref, kind, ext):
    ref = ref if ":" in ref else "minecraft:" + ref
    if not LOC.match(ref):
        die(f"invalid resource location {ref!r}")
    ns, path = ref.split(":", 1)
    return ns, f"assets/{ns}/{kind}/{path}{ext}"


def resolve(ref, kind, ext):
    """Path of the referenced file in events/ or the main pack; None for a vanilla reference that is
    not overridden (the client supplies it)."""
    ns, rel = ns_path(ref, kind, ext)
    for root in (pack, repo):
        if (root / rel).is_file():
            return root / rel
    if ns == "minecraft":
        return None
    die(f"unresolved {kind[:-1]} reference {ref!r} ({rel})")


# ---- reference check ------------------------------------------------------------------
meta = json.loads((pack / "pack.mcmeta").read_text())
if "pack" not in meta or "pack_format" not in meta["pack"]:
    die("pack.mcmeta has no pack.pack_format")
files = sorted(p for p in (pack / "assets").rglob("*") if p.is_file())
for p in files:
    rel = p.relative_to(pack).as_posix()
    if not re.match(r"^[a-z0-9_./-]+$", rel):
        die(f"invalid path {rel}")
    if p.suffix in (".json", ".mcmeta"):
        try:
            json.loads(p.read_text())
        except ValueError as e:
            die(f"{rel}: {e}")

seen_models = set()
n_models = n_textures = 0


def check_model(ref):
    global n_models, n_textures
    if ref in seen_models:
        return
    seen_models.add(ref)
    path = resolve(ref, "models", ".json")
    if path is None:
        return
    n_models += 1
    data = json.loads(path.read_text())
    if "parent" in data and not data["parent"].startswith("builtin/"):
        check_model(data["parent"])
    for key, tex in data.get("textures", {}).items():
        if tex.startswith("#"):
            continue
        n_textures += resolve(tex, "textures", ".png") is not None


def walk(node):
    if isinstance(node, dict):
        if node.get("type") in ("minecraft:model", "model") and "model" in node:
            check_model(node["model"])
        for v in node.values():
            walk(v)
    elif isinstance(node, list):
        for v in node:
            walk(v)


items = sorted((pack / "assets").glob("*/items/**/*.json"))
for it in items:
    walk(json.loads(it.read_text()))
# models not reached from an item definition are still checked
for p in sorted((pack / "assets").glob("*/models/**/*.json")):
    ns = p.relative_to(pack / "assets").parts[0]
    check_model(f"{ns}:" + p.relative_to(pack / "assets" / ns / "models").with_suffix("").as_posix())
print(f"references ok: {len(items)} item definitions, {n_models} models, {n_textures} texture references")

# ---- zip ------------------------------------------------------------------------------
out = pack / "events-pack.zip"
tmp = out.with_name("events-pack.zip.partial")
entries = [pack / "pack.mcmeta"]
if (pack / "pack.png").is_file():
    entries.append(pack / "pack.png")
entries += files
with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
    for src in entries:
        info = zipfile.ZipInfo(src.relative_to(pack).as_posix(), (1980, 1, 1, 0, 0, 0))
        info.external_attr = 0o644 << 16
        info.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(info, src.read_bytes())
tmp.replace(out)
sha1 = hashlib.sha1(out.read_bytes()).hexdigest()
print(f"built {out} ({out.stat().st_size} bytes, {len(entries)} files)")
print(f"sha1 {sha1}")
PY

for dest in "${dests[@]}"; do
    mkdir -p "$dest"
    install -m 0644 "$repo/events/events-pack.zip" "$dest/SovereignMC-Events.zip"
    echo "installed $dest/SovereignMC-Events.zip"
done
