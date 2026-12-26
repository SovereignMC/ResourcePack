#!/usr/bin/env python3
"""Bake Blockbench fishing rods for the first-person gun core shader (sgvm), from rods.yml.

    python3 tools/generate/fishing/rod_bake.py                 # every rod in rods.yml
    python3 tools/generate/fishing/rod_bake.py --only argentum_rod_t1 --no-previews

No BetterModel: the rod and the player's skinned arms are drawn by the item core shader
(``assets/minecraft/shaders/core/rendertype_item_entity_translucent_cull.vsh`` and the 26.x
``core/item`` overlays), exactly like the gun viewmodels. This script imports the .bbmodel into
a ``gunlib.GunModel`` (bones, cubes, keyframes), adds the arms and hand targets from the config,
and calls ``viewmodel_bake.bake`` with the rod animation slot table.

Writes per rod (paths from rods.yml `output`):
    assets/<ns>/items/<item_dir>/<id>.json                 display_context select: first-person
                                                           right hand -> viewmodel + tints, else item model
    assets/<ns>/models/<item_model_dir>/<id>.json          vanilla item model (third person, GUI)
    assets/<ns>/textures/<item_texture_dir>/<id>.png
    assets/<ns>/models/<viewmodel_model_dir>/<id>.json     sgvm dummy quads
    assets/<ns>/textures/<viewmodel_texture_dir>/<id>.png  sgvm data texture (keep lossless)
    <animation_table>                                      {rod: {anim: {frames, loop, length, slot}}}
Previews (unless --no-previews) go to tools/generate/fishing/preview/ (gitignored).
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import math
import sys
from pathlib import Path

import yaml
from PIL import Image

HERE = Path(__file__).resolve().parent
PACK = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "guns"))

import gunlib  # noqa: E402
import viewmodel_bake  # noqa: E402
from gunlib import (GunModel, Material, MATERIALS, Xf, m_t, m_vec, v_add, v_cross,  # noqa: E402
                    v_norm, v_sub)

# Quad reduction defaults; the `bake:` keys of the same names in lower case override them.
CULL_HIDDEN_FACES = True
CULL_SLIVER_PX = 0.0      # also drop a face whose uncovered pieces are all narrower than this (px)
CULL_ITEM_ACROSS_BONES = True   # the item model is static, so any of its cubes may cover a face
DROP_CUBES = ()           # names of detail cubes left out of the bake; a rod's `keep_cubes` wins
ANCHOR_CUBE = "handle_cork"
TOUCH_PX = 0.02
CULL_PROBE_PX = 1e-3      # a face is covered when the plane this far outside it is inside solids


# ----------------------------------------------------------------------------- bbmodel

def _texture(bb):
    src = bb["textures"][0]["source"]
    return Image.open(io.BytesIO(base64.b64decode(src.split(",", 1)[1]))).convert("RGBA")


def _face_colour(tex, el, res):
    sx, sy = tex.size[0] / res["width"], tex.size[1] / res["height"]
    for face in ("north",) + tuple(f for f in el["faces"] if f != "north"):
        f = el["faces"].get(face)
        if not f or f.get("texture") is None:
            continue
        x1, y1, x2, y2 = f["uv"]
        box = (int(min(x1, x2) * sx), int(min(y1, y2) * sy),
               max(int(min(x1, x2) * sx) + 1, int(math.ceil(max(x1, x2) * sx))),
               max(int(min(y1, y2) * sy) + 1, int(math.ceil(max(y1, y2) * sy))))
        crop = tex.crop(box)
        px = [crop.getpixel((x, y)) for y in range(crop.size[1]) for x in range(crop.size[0])]
        px = [p for p in px if p[3] > 0]
        if px:
            return tuple(round(sum(p[i] for p in px) / len(px)) for i in range(3))
    return (128, 128, 128)


def _material(name, colour, mcfg):
    rule = dict(mcfg["default"])
    for r in mcfg.get("rules", []):
        if r["match"] in name:
            rule.update({k: v for k, v in r.items() if k != "match"})
            break
    key = "rod_%02x%02x%02x_%s" % (*colour, rule["kind"])
    if key not in MATERIALS:
        MATERIALS[key] = Material("#%02x%02x%02x" % colour, rule["kind"], float(rule["noise"]),
                                  float(rule["edge"]), float(rule["wear"]))
    return key


def _num(v):
    return float(v) if not isinstance(v, str) else float(v.strip() or 0)


def _catmull(p0, p1, p2, p3, x):
    return 0.5 * ((2 * p1) + (-p0 + p2) * x + (2 * p0 - 5 * p1 + 4 * p2 - p3) * x * x
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * x ** 3)


def _sample(keys, t):
    """Blockbench channel value at t. keys: sorted [(time, (x,y,z), interpolation)]."""
    if t <= keys[0][0]:
        return keys[0][1]
    if t >= keys[-1][0]:
        return keys[-1][1]
    for i in range(len(keys) - 1):
        t0, a, ia = keys[i]
        t1, b, ib = keys[i + 1]
        if t0 <= t <= t1:
            x = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            if ia == "step":
                return a
            if "catmullrom" in (ia, ib):
                pa = keys[max(0, i - 1)][1]
                pb = keys[min(len(keys) - 1, i + 2)][1]
                return tuple(_catmull(pa[k], a[k], b[k], pb[k], x) for k in range(3))
            return tuple(a[k] + (b[k] - a[k]) * x for k in range(3))
    return keys[-1][1]


def import_bbmodel(rod, cfg):
    path = PACK / rod["source"]
    bb = json.loads(path.read_text())
    tex = _texture(bb)
    res = bb["resolution"]
    groups = {g["uuid"]: g for g in bb["groups"]}
    elements = {e["uuid"]: e for e in bb["elements"]}
    root_name = rod["root_bone"]
    mirror = set(rod.get("mirror_x") or [])

    m = GunModel(rod["id"], rod["name"], texture_size=int(cfg["bake"]["texture_size"]))
    bone_of = {}

    def mx(p, on):
        return (-p[0], p[1], p[2]) if on else tuple(p)

    def walk(items, parent, mirrored):
        for it in items:
            if isinstance(it, dict):
                g = groups[it["uuid"]]
                mir = mirrored or g["name"] in mirror
                if g["name"] == root_name:
                    grp = m.gun
                    grp.origin = tuple(float(c) for c in g["origin"])
                else:
                    if parent is None:
                        raise SystemExit(f"{path}: bone {g['name']} is outside the root bone {root_name}")
                    r = g.get("rotation") or (0, 0, 0)
                    rot = (r[0], -r[1], -r[2]) if mir else r
                    grp = m.group(g["name"], mx(g["origin"], mir), parent, rotation=rot)
                bone_of[g["name"]] = (grp, mir)
                walk(it["children"], grp, mir)
            else:
                e = elements[it]
                if parent is None:
                    raise SystemExit(f"{path}: cube {e['name']} is outside the root bone {root_name}")
                if e.get("type", "cube") != "cube":
                    raise SystemExit(f"{path}: {e['name']}: only cubes are supported")
                frm, to = mx(e["from"], mirrored), mx(e["to"], mirrored)
                r = e.get("rotation") or (0, 0, 0)
                rot = (r[0], -r[1], -r[2]) if mirrored else r
                mat = _material(e["name"], _face_colour(tex, e, res), cfg["materials"])
                m.box(e["name"], frm, to, mat, group=parent, rotation=rot,
                      origin=mx(e.get("origin") or [(a + b) / 2 for a, b in zip(e["from"], e["to"])], mirrored),
                      inflate=float(e.get("inflate", 0.0)))

    walk(bb["outliner"], None, False)
    if root_name not in bone_of:
        raise SystemExit(f"{path}: no bone named {root_name!r}")

    # keyframes -> {anim: (length, loop, {(bone, channel): [(t, xyz, interp)]})}
    anims = {}
    for a in bb.get("animations", []):
        chans = {}
        for an in a.get("animators", {}).values():
            name = an.get("name")
            if name not in bone_of:
                continue
            mir = bone_of[name][1]
            for k in an.get("keyframes", []):
                ch = k["channel"]
                if ch not in ("rotation", "position", "scale"):
                    continue
                dp = k["data_points"][0]
                v = tuple(_num(dp[c]) for c in "xyz")
                if mir and ch == "rotation":
                    v = (v[0], -v[1], -v[2])
                elif mir and ch == "position":
                    v = (-v[0], v[1], v[2])
                chans.setdefault((name, ch), []).append((float(k["time"]), v, k.get("interpolation", "linear")))
        for v in chans.values():
            v.sort(key=lambda k: k[0])
        anims[a["name"]] = (float(a["length"]), a.get("loop", "once"), chans)
    return m, anims, bone_of


# ----------------------------------------------------------------------------- build

def build(rod, cfg):
    bake = cfg["bake"]
    m, bb_anims, bone_of = import_bbmodel(rod, cfg)
    root = rod["root_bone"]
    root_origin = m.gun.origin

    for name, p in rod["points"].items():
        m.point(name, p)
    for req in ("grip", "support"):
        if req not in m.points:
            raise SystemExit(f"{rod['id']}: points.{req} is required")

    # rest pose of the root bone, taken from the configured animation/time
    rf = rod.get("rest_from")
    rest = (0.0, 0.0, 0.0)
    if rf:
        chans = bb_anims[rf["animation"]][2]
        if (root, "rotation") in chans:
            rest = _sample(chans[(root, "rotation")], float(rf["time"]))

    offset = m.place_gun(v_sub(tuple(bake["hip_grip"]), m.points["grip"]))
    # first-person placement: the rest pose is the idle root rotation plus hip_pitch/hip_yaw,
    # and the whole rod is scaled about the grip by viewmodel_scale (first person only: the
    # item model and its texture keep the modelled size, the arms keep theirs)
    m.gun.rotation = (rest[0] + float(bake.get("hip_pitch", 0.0)), float(bake["hip_yaw"]) + rest[1], rest[2])
    m.gun.scale = float(bake.get("viewmodel_scale", 1.0))

    def placed(p):
        return v_add(tuple(float(c) for c in p), offset)

    m.build_arms()

    rate = float(bake["sample_rate"])
    for name, (length, loop, chans) in bb_anims.items():
        a = m.anim(name, length, loop)
        n = max(1, int(round(length * rate)))
        times = sorted({round(i * length / n, 4) for i in range(n + 1)}
                       | {round(k[0], 4) for ks in chans.values() for k in ks if k[0] <= length})
        for (bone, ch), keys in chans.items():
            target = "gun" if bone == root else bone
            for t in times:
                v = _sample(keys, t)
                if bone == root and ch == "rotation":
                    v = tuple(v[i] - rest[i] for i in range(3))
                if ch == "rotation":
                    a.key(target, t, rot=v)
                elif ch == "position":
                    a.key(target, t, pos=v)
                else:
                    a.key(target, t, scale=v)

    for name, spec in (rod.get("extra_animations") or {}).items():
        if name in m.anims:
            raise SystemExit(f"{rod['id']}: extra animation {name} is also in the bbmodel")
        a = m.anim(name, float(spec["length"]), spec.get("loop", "once"))
        for bone, keys in spec["keys"].items():
            target = "gun" if bone == root else bone
            for t, rot, pos in keys:
                a.key(target, float(t), rot=tuple(rot), pos=tuple(pos))

    def target(tg):
        if isinstance(tg, str):
            return tg
        if isinstance(tg, dict):
            grp, mir = bone_of[tg["bone"]]
            return ("bone", "gun" if tg["bone"] == root else grp.name, placed(tg["point"]))
        return tuple(float(c) for c in tg)

    for name, sides in (rod.get("hands") or {}).items():
        if name not in m.anims:
            raise SystemExit(f"{rod['id']}: hands for unknown animation {name}")
        for side, keys in sides.items():
            for t, tg in keys:
                m.anims[name].hand(side, float(t), target(tg))
    for name, sides in (rod.get("poles") or {}).items():
        for side, d in sides.items():
            m.anims[name].pole(side, tuple(d))

    # bbmodel keys rotate the root about its own origin; the gun bone pivots at the grip
    m.repivot_gun_keys(old_pivot=root_origin)
    return m


# ----------------------------------------------------------------------------- cull

def _clip(poly, a, b, c):
    """The part of the 2D polygon with a*x + b*y <= c."""
    out = []
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        dp, dq = a * p[0] + b * p[1] - c, a * q[0] + b * q[1] - c
        if dp <= 0:
            out.append(p)
        if dp * dq < 0:
            k = dp / (dp - dq)
            out.append((p[0] + (q[0] - p[0]) * k, p[1] + (q[1] - p[1]) * k))
    return out


def _subtract(poly, half_planes):
    """Convex pieces of the polygon outside the convex region bounded by the half planes."""
    out = []
    for a, b, c in half_planes:
        piece = _clip(poly, -a, -b, -c)
        if len(piece) >= 3:
            out.append(piece)
        poly = _clip(poly, a, b, c)
        if len(poly) < 3:
            break
    return out


def _width(poly):
    """Smallest width of a convex polygon."""
    best = None
    for i, p in enumerate(poly):
        q = poly[(i + 1) % len(poly)]
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = math.hypot(dx, dy)
        if n > 1e-9:
            w = max(abs((r[0] - p[0]) * dy - (r[1] - p[1]) * dx) / n for r in poly)
            best = w if best is None else min(best, w)
    return best or 0.0


def _covered(quad, solids, sliver):
    """True if the face (corners counter-clockwise from outside) is inside the union of solids."""
    a0, e1, e3 = quad[0], v_sub(quad[1], quad[0]), v_sub(quad[3], quad[0])
    len1, len3 = math.hypot(*e1), math.hypot(*e3)
    if len1 < 1e-9 or len3 < 1e-9:
        return True
    u, w, n = v_norm(e1), v_norm(e3), v_norm(v_cross(e1, e3))
    base = tuple(a0[i] + n[i] * CULL_PROBE_PX for i in range(3))
    polys = [[(0.0, 0.0), (len1, 0.0), (len1, len3), (0.0, len3)]]
    flo = [min(p[i] for p in quad) - CULL_PROBE_PX for i in range(3)]
    fhi = [max(p[i] for p in quad) + CULL_PROBE_PX for i in range(3)]
    for inv, t, lo, hi, blo, bhi in solids:
        if any(blo[i] > fhi[i] or bhi[i] < flo[i] for i in range(3)):
            continue
        q, du, dw = m_vec(inv, v_sub(base, t)), m_vec(inv, u), m_vec(inv, w)
        half_planes = []
        for k in range(3):
            half_planes.append((du[k], dw[k], hi[k] + 1e-6 - q[k]))
            half_planes.append((-du[k], -dw[k], q[k] - lo[k] + 1e-6))
        polys = [piece for poly in polys for piece in _subtract(poly, half_planes)]
        if not polys:
            return True
    return all(_width(poly) < sliver for poly in polys)


def _reachable(start, touching, skip):
    seen, todo = {start}, [start]
    while todo:
        for j in touching[todo.pop()]:
            if j not in seen and j not in skip:
                seen.add(j)
                todo.append(j)
    return seen


def dropped_cubes(m: GunModel, names, keep):
    """Ids of the rod cubes to leave out: those named in `names` and not in `keep`, minus any whose
    removal would leave another cube without a touching path to the grip."""
    cubes = [c for c in m.cubes if c.group.is_under(m.gun) and c.material not in ("skin", "flash")]
    drop = {i for i, c in enumerate(cubes) if c.name in names and c.name not in keep}
    anchor = next((i for i, c in enumerate(cubes) if c.name == ANCHOR_CUBE), None)
    if not drop or anchor is None:
        return set()
    bounds = []
    for c in cubes:
        xf = Xf.pivot(c.origin, c.rotation)
        pts = [xf.apply(p) for p in c.corners()]
        bounds.append(([min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]))
    touching = [[j for j, (lo2, hi2) in enumerate(bounds) if j != i
                 and all(lo[k] <= hi2[k] + TOUCH_PX and lo2[k] <= hi[k] + TOUCH_PX for k in range(3))]
                for i, (lo, hi) in enumerate(bounds)]
    attached = _reachable(anchor, touching, set())
    while True:
        lost = attached - drop - _reachable(anchor, touching, drop)
        back = {j for i in lost for j in touching[i] if j in drop}
        if not back:
            return {id(cubes[i]) for i in drop}
        drop -= back


def hidden_faces(boxes, sliver=0.0):
    """Per box the set of faces that can never be seen. boxes: [(bone, Xf, lo, hi, faces, opaque)].
    Only opaque boxes with the same bone key cover a face."""
    solids, corners = {}, []
    for bone, xf, lo, hi, _faces, opaque in boxes:
        pts = [xf.apply((x, y, z)) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]
        corners.append(pts)
        solid = None
        if opaque:
            solid = (m_t(xf.r), xf.t, lo, hi, [min(p[i] for p in pts) for i in range(3)],
                     [max(p[i] for p in pts) for i in range(3)])
        solids.setdefault(bone, []).append(solid)
    out, seen = [], {}
    for (bone, _xf, _lo, _hi, faces, _opaque), pts in zip(boxes, corners):
        own = seen.get(bone, 0)
        seen[bone] = own + 1
        others = [s for i, s in enumerate(solids[bone]) if s is not None and i != own]
        out.append({f for f in faces
                    if _covered([pts[i] for i in viewmodel_bake.CCW[f]], others, sliver)})
    return out


def _opaque(m: GunModel, c):
    return (MATERIALS[c.material].kind != "emissive" and not c.faces_off
            and all(m.texture.crop(rect).getchannel("A").getextrema()[0] == 255 for rect in c.uv.values()))


def cull_item_model(m: GunModel, item_model, dropped, cull, across_bones, sliver):
    """Remove dropped cubes, hidden faces and elements without faces from the item model, judged on
    the emitted geometry (item model rotations are snapped, so it differs from the viewmodel's).
    The model was built from every cube, so its centring and display transforms are unaffected."""
    cubes = [c for c in m.cubes if c.item_model and c.group.is_under(m.gun) and c.material != "flash"
             and not any(g.hidden for g in c.group.path())]
    boxes = []
    for c, el in zip(cubes, item_model["elements"], strict=True):
        r = el.get("rotation")
        rot, origin = [0.0, 0.0, 0.0], (0.0, 0.0, 0.0)
        if r:
            rot["xyz".index(r["axis"])] = r["angle"]
            origin = tuple(r["origin"])
        boxes.append(("" if across_bones else c.group.name, Xf.pivot(origin, tuple(rot)),
                      tuple(el["from"]), tuple(el["to"]), () if id(c) in dropped else tuple(el["faces"]),
                      id(c) not in dropped and _opaque(m, c)))
    gone_faces = hidden_faces(boxes, sliver) if cull else [set()] * len(boxes)
    for c, el, gone in zip(cubes, item_model["elements"], gone_faces):
        el["faces"] = {} if id(c) in dropped else {f: v for f, v in el["faces"].items() if f not in gone}
    item_model["elements"] = [el for el in item_model["elements"] if el["faces"]]


def cull_viewmodel(m: GunModel, dropped, cull, sliver):
    """Remove the uv rect of every dropped or hidden rod face (the baker then emits no quad) and
    turn the face off for the previews; returns the original uv dicts for restoring. Faces are
    only hidden by cubes of the same bone, since bones move against each other. Arm cubes are
    untouched."""
    cubes = [c for c in m.cubes if c.material not in ("skin", "flash")]
    boxes = []
    for c in cubes:
        pts = c.corners()
        boxes.append((c.group.name, Xf.pivot(c.origin, c.rotation), pts[0], pts[7],
                      () if id(c) in dropped else tuple(c.uv), id(c) not in dropped and _opaque(m, c)))
    saved = [(c, c.uv) for c in cubes]
    gone_faces = hidden_faces(boxes, sliver) if cull else [set()] * len(boxes)
    for c, gone in zip(cubes, gone_faces):
        if id(c) in dropped:
            gone = set(c.uv)
        c.faces_off = tuple(gone)
        c.uv = {f: v for f, v in c.uv.items() if f not in gone}
    return saved


# ----------------------------------------------------------------------------- write

def write(rod, m: GunModel, cfg, pack: Path, previews: bool):
    out, bake = cfg["output"], cfg["bake"]
    ns = out["namespace"]
    rid = rod["id"]
    slots = tuple(bake["animations"])
    if len(slots) > 12:
        raise SystemExit("bake.animations: at most 12 slots (11-bit tint control)")
    if slots.index(bake["default_animation"]) != viewmodel_bake.STANDING:
        raise SystemExit(f"bake.default_animation must be slot {viewmodel_bake.STANDING} "
                         "(the shader's and the default tint's fallback slot)")
    unknown = set(m.anims) - set(slots)
    if unknown:
        raise SystemExit(f"{rid}: animations without a slot in bake.animations: {sorted(unknown)}")

    left = gunlib.deconflict(m)
    if left:
        print(f"[{rid}] WARNING {left} coplanar face pairs left after deconflict")
    m.finish()

    def res(kind, sub, ext):
        return pack / "assets" / ns / kind / sub / f"{rid}{ext}"

    item_tex = res("textures", out["item_texture_dir"], ".png")
    item_tex.parent.mkdir(parents=True, exist_ok=True)
    m.texture.save(item_tex)
    item_tex_id = f"{ns}:{out['item_texture_dir']}/{rid}"

    gunlib_disp = None
    if rod.get("display"):
        cubes = [c for c in m.cubes if c.group.is_under(m.gun)]
        zs = [p[2] for c in cubes for p in c.corners()]
        length = max(zs) - min(zs)
        grip_off = m.points["grip"][2] - (max(zs) + min(zs)) / 2
        gunlib_disp = gunlib.default_display(length, grip_off)
        gunlib_disp.update(rod["display"])
    # vanilla model elements must stay inside -16..32: long rods are shrunk for the item
    # model only, and its display scales grow by the same factor
    k = float(rod.get("item_model_scale", 1.0))
    saved = [(c, c.frm, c.to, c.origin, c.inflate) for c in m.cubes]
    pts = dict(m.points)
    if k != 1.0:
        for c in m.cubes:
            c.frm, c.to, c.origin = (tuple(v * k for v in c.frm), tuple(v * k for v in c.to),
                                     tuple(v * k for v in c.origin))
            c.inflate *= k
        m.points = {n: tuple(v * k for v in p) for n, p in m.points.items()}
    try:
        item_model = m.item_model(gunlib_disp)
    finally:
        for c, f, t, o, i in saved:
            c.frm, c.to, c.origin, c.inflate = f, t, o, i
        m.points = pts
    if k != 1.0:
        for d in item_model["display"].values():
            if "scale" in d:
                d["scale"] = [round(v / k, 4) for v in d["scale"]]
    cull = bool(bake.get("cull_hidden_faces", CULL_HIDDEN_FACES))
    sliver = float(bake.get("cull_sliver_px", CULL_SLIVER_PX))
    item_quads = sum(len(el["faces"]) for el in item_model["elements"])
    dropped = dropped_cubes(m, set(bake.get("drop_cubes", DROP_CUBES)), set(rod.get("keep_cubes") or ()))
    cull_item_model(m, item_model, dropped, cull,
                    bool(bake.get("cull_item_across_bones", CULL_ITEM_ACROSS_BONES)), sliver * k)
    print(f"[{rid}] item model: {item_quads} -> {sum(len(el['faces']) for el in item_model['elements'])} quads")
    item_model["credit"] = "SovereignMC tools/generate/fishing/rod_bake.py"
    item_model["textures"] = {"0": item_tex_id, "particle": item_tex_id}
    item_mdl = res("models", out["item_model_dir"], ".json")
    item_mdl.parent.mkdir(parents=True, exist_ok=True)
    item_mdl.write_text(json.dumps(item_model, indent=1) + "\n")

    vm_id = f"{ns}:{out['viewmodel_model_dir']}/{rid}"
    uvs = cull_viewmodel(m, dropped, cull, sliver)
    try:
        info = viewmodel_bake.bake(
            m, pack, rid, animations=slots,
            texture_id=f"{ns}:{out['viewmodel_texture_dir']}/{rid}", particle_id=item_tex_id,
            texture_path=res("textures", out["viewmodel_texture_dir"], ".png"),
            model_path=res("models", out["viewmodel_model_dir"], ".json"), contracts=False)
    finally:
        for c, uv in uvs:
            c.uv = uv
    for (name, n, loop) in [(s, *info["table"][i][1:]) for i, s in enumerate(slots)]:
        if n > int(bake["max_frames"]):
            raise SystemExit(f"{rid}/{name}: {n} frames > max_frames {bake['max_frames']}")

    entry = viewmodel_bake.feather_entry(f"{ns}:{out['item_model_dir']}/{rid}", vm_id,
                                         viewmodel_bake.arm_slots()["sleeve"])
    item_def = {"model": entry}
    if "hand_animation_on_swap" in out:
        item_def["hand_animation_on_swap"] = bool(out["hand_animation_on_swap"])
    item = pack / "assets" / ns / "items" / out["item_dir"] / f"{rid}.json"
    item.parent.mkdir(parents=True, exist_ok=True)
    item.write_text(json.dumps(item_def, indent=2) + "\n")

    table_path = pack / out["animation_table"]
    try:
        table = json.loads(table_path.read_text())
    except (OSError, ValueError):
        table = {}
    table[rid] = {"slots": list(slots), "animations": {
        name: {"slot": i, "frames": info["table"][i][1], "loop": bool(info["table"][i][2]),
               "length": m.anims[name].length}
        for i, name in enumerate(slots) if name in m.anims}}
    table_path.write_text(json.dumps(table, indent=2, sort_keys=True) + "\n")

    for (an, side), d in m.reach_report().items():
        if d > float(bake["arm_reach_warn"]):
            print(f"[{rid}] WARNING arm reach {an}/{side} max hand distance {d:.2f}")
    print(f"[{rid}] {len(m.cubes)} cubes, animations {', '.join(m.anims)} -> "
          f"{item.relative_to(pack)}, {item_mdl.relative_to(pack)}")

    if previews:
        gunlib.PREVIEW_DIR = HERE / "preview"
        paths = gunlib.render_previews(m)
        print(f"[{rid}] previews in {gunlib.PREVIEW_DIR.relative_to(pack)}: {len(paths)} files")


def merged(base, over):
    """Deep merge: dicts merge key by key, anything else in `over` replaces `base`."""
    if isinstance(base, dict) and isinstance(over, dict):
        out = dict(base)
        for k, v in over.items():
            out[k] = merged(base[k], v) if k in base else v
        return out
    return over


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, default=HERE / "rods.yml")
    ap.add_argument("--pack-dir", type=Path, default=PACK)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--no-previews", action="store_true")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(a.config.read_text())
    defaults = cfg.get("defaults") or {}
    ids = [r["id"] for r in cfg["rods"]]
    if a.only and set(a.only) - set(ids):
        raise SystemExit(f"unknown rod id(s): {sorted(set(a.only) - set(ids))}")
    for rod in cfg["rods"]:
        if a.only and rod["id"] not in a.only:
            continue
        rod = merged(defaults, rod)
        rod.setdefault("source", f"tools/art/fishing/{rod['id']}.bbmodel")
        write(rod, build(rod, cfg), cfg, a.pack_dir, not a.no_previews)
    return 0


if __name__ == "__main__":
    sys.exit(main())
