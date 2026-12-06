#!/usr/bin/env python3
"""Fail when the fonts' decoded bitmap memory (default 512 MiB) or provider count (default 20000) is over budget.

The client decodes the image of every bitmap provider separately, once per provider per font file, even
when many providers (or fonts) name the same PNG. So the cost of a font is the sum of width * height * 4
over its providers, and the cost of the pack is the sum over every font JSON. A HUD font family with
hundreds of fonts of padded sheets once decoded to about 12 GiB and crashed clients.

Every provider also costs Java heap whatever its image size (the client builds a code point map per provider, about
20 KiB), and that counts against the player's -Xmx. A HUD font family with one provider per glyph once reached 96,678
providers and ran 2 GiB clients out of heap on join (OutOfMemoryError: Java heap space). So the provider count of the
whole pack has its own budget.

    python3 tools/verify/font_memory.py                  # source tree
    python3 tools/verify/font_memory.py --zip pack.zip   # built zip (what players download)
    python3 tools/verify/font_memory.py --limit-mib 256 --top 20
    python3 tools/verify/font_memory.py --max-providers 10000

Standard library only. Fonts in format_* overlays are counted too (slightly pessimistic: an overlay copy
replaces the base file on the clients that use it).
"""
import argparse
import json
import os
import struct
import sys
import zipfile

SKIP_DIRS = {".git", "ignored", "tools", "bbmodels"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--pack-dir", default=None, help="pack root (default: repo root)")
    ap.add_argument("--zip", help="check a built pack zip instead of the source tree")
    ap.add_argument("--limit-mib", type=float, default=512.0, help="budget in MiB (default 512)")
    ap.add_argument("--max-providers", type=int, default=20000,
                    help="budget for providers of every type across all fonts (default 20000)")
    ap.add_argument("--top", type=int, default=10, help="how many fonts to list (default 10)")
    args = ap.parse_args()
    pack_dir = args.pack_dir or os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))

    if args.zip:
        z = zipfile.ZipFile(args.zip)
        names = {n for n in z.namelist() if not n.endswith("/")}

        def read(rel):
            return z.read(rel)
    else:
        names = set()
        for root, dirs, files in os.walk(pack_dir):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                names.add(os.path.relpath(os.path.join(root, f), pack_dir).replace(os.sep, "/"))

        def read(rel):
            with open(os.path.join(pack_dir, rel), "rb") as h:
                return h.read()

    sizes = {}

    def png_size(rel):
        if rel not in sizes:
            head = read(rel)[:24]
            if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
                sizes[rel] = None
            else:
                sizes[rel] = struct.unpack(">II", head[16:24])
        return sizes[rel]

    fonts = []
    problems = []
    for rel in sorted(names):
        parts = rel.split("/")
        if "font" not in parts or not rel.endswith(".json") or "assets" not in parts:
            continue
        i = parts.index("assets")
        if len(parts) < i + 4 or parts[i + 2] != "font":
            continue
        overlay = "/".join(parts[:i])
        try:
            providers = json.loads(read(rel)).get("providers", [])
        except (ValueError, AttributeError):
            continue  # glyphs.py reports unparseable fonts
        total = count = 0
        nprov = sum(1 for p in providers if isinstance(p, dict))
        for p in providers:
            if not isinstance(p, dict) or p.get("type") != "bitmap" or not isinstance(p.get("file"), str):
                continue
            ns, _, path = p["file"].rpartition(":")
            tex = f"assets/{ns or 'minecraft'}/textures/{path}"
            found = next((c for c in ((f"{overlay}/{tex}" if overlay else None), tex) if c and c in names), None)
            dims = png_size(found) if found else None
            if dims is None and not found and (ns or "minecraft") == "minecraft":
                continue  # vanilla texture, not part of the pack
            if dims is None:
                problems.append(f"{rel}: cannot read {p['file']}")
                continue
            total += dims[0] * dims[1] * 4
            count += 1
        fonts.append((total, count, rel, nprov))

    grand = sum(t for t, _, _, _ in fonts)
    nprov = sum(n for _, _, _, n in fonts)
    mib = 1024 * 1024
    print(f"font-memory: {len(fonts)} fonts, {sum(c for _, c, _, _ in fonts)} bitmap providers, "
          f"{grand / mib:.1f} MiB decoded (budget {args.limit_mib:g} MiB)")
    for total, count, rel, _ in sorted(fonts, reverse=True)[: args.top]:
        print(f"  {total / mib:9.2f} MiB  {count:4d} providers  {rel}")
    print(f"font-providers: {nprov} providers in all fonts (budget {args.max_providers})")
    families = {}
    for _, _, rel, n in fonts:
        fam = rel.rsplit("/", 1)[0]
        families[fam] = families.get(fam, 0) + n
    for fam, n in sorted(families.items(), key=lambda kv: -kv[1])[: args.top]:
        print(f"  {n:7d} providers  {fam}/")
    for pr in problems:
        print(f"  [warn] {pr}")
    failed = False
    if nprov > args.max_providers:
        print(f"font-providers: FAILED, {nprov} providers is over the budget of {args.max_providers} (each costs Java "
              "heap on the client; share providers between glyphs of the same height instead of one per glyph)")
        failed = True
    if grand > args.limit_mib * mib:
        print(f"font-memory: FAILED, {grand / mib:.1f} MiB is over the {args.limit_mib:g} MiB budget "
              "(the client decodes every provider's image separately; slim the sheets or merge fonts)")
        failed = True
    if failed:
        sys.exit(1)
    print("font-memory: OK")


if __name__ == "__main__":
    main()
