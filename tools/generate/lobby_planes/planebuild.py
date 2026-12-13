"""Bake a schematic into a single item model."""
import json
import math

import bake
from assets import parse_state, short, norm_tex, resolve_blockstate

AIR = {"air", "cave_air", "void_air"}
ATLAS_PREFIX = "minecraft:block/"
# Full cubes that are not opaque (cutout / translucent) never cull neighbours.
NOT_OPAQUE_WORDS = (
    "glass", "leaves", "ice", "slime", "honey", "spawner", "barrier", "beacon",
    "grate", "bars", "vault", "sculk_sensor", "sculk_shrieker", "mangrove_roots",
    "scaffolding", "structure_void",
)
# Blocks whose 26.3 model uses textures that 1.21.8 lacks (or the reverse); skipped and
# listed because no single texture name works on both: hanging signs (26.x block
# textures) and iron_chain (1.21.8 `chain`, 26.x `iron_chain`).
INCOMPATIBLE = {"iron_chain"}
FACING_BOX = {  # vanilla wall sign footprint per facing
    "north": ([0, 4.5, 14], [16, 12.5, 16]),
    "south": ([0, 4.5, 0], [16, 12.5, 2]),
    "east": ([0, 4.5, 0], [2, 12.5, 16]),
    "west": ([14, 4.5, 0], [16, 12.5, 16]),
}


def choose_scale(w, h, l):
    s = 1
    while max(w, h, l) * 8 / s > 24:
        s *= 2
    return s


def _box(frm, to, tex):
    return {"from": list(frm), "to": list(to),
            "faces": {d: {"texture": tex} for d in bake.DIRS}}


def substitute(name, props):
    """Table of simple stand-ins for blocks rendered by block entities.

    Returns (category, elements, y_rotation) or None.
    """
    n = short(name)
    if n in ("chest", "trapped_chest", "ender_chest"):
        tex = "minecraft:block/obsidian" if n == "ender_chest" else "minecraft:block/oak_planks"
        return "chest", [_box([1, 0, 1], [15, 14, 15], tex)], 0
    if "hanging_sign" in n:
        return None  # no stand-in in the table: skipped and listed
    if n.endswith("_wall_sign"):
        tex = "minecraft:block/%s_planks" % n[: -len("_wall_sign")]
        frm, to = FACING_BOX[props.get("facing", "north")]
        return "wall_sign", [_box(frm, to, tex)], 0
    if n.endswith("_sign"):
        tex = "minecraft:block/%s_planks" % n[: -len("_sign")]
        r = int(props.get("rotation", 0))
        quarter, rem = divmod(r, 4)
        # clockwise yaw of 22.5*rem; positive element angle about +y is counter-clockwise
        angle = {0: 0, 1: -22.5, 2: -45, 3: 22.5}[rem]
        if rem == 3:
            quarter += 1
        board = _box([0, 8, 7], [16, 16, 9], tex)
        if angle:
            board["rotation"] = {"origin": [8, 12, 8], "axis": "y", "angle": angle}
        post = _box([7, 0, 7], [9, 8, 9], tex)
        return "standing_sign", [board, post], (quarter * 90) % 360
    return None


class Baker:
    def __init__(self, assets):
        self.assets = assets
        self._full = {}
        self._tinted = set()
        self.dropped_keys = set()

    # -- per block-state geometry, block-local px, rotated, texture resolved ------------
    def block_elements(self, state, stats):
        """Return list of element dicts (faces carry 'cullface' dir or None and full
        texture ids) or None when the block has no usable geometry."""
        name, props = parse_state(state)
        if "hanging_sign" in short(name) or short(name) in INCOMPATIBLE:
            return None
        sub = substitute(name, props)
        if sub:
            cat, elements, y = sub
            stats["substituted"][cat] = stats["substituted"].get(cat, 0) + 1
            return self._rotate_all(name, elements, {}, 0, y, False, stats)
        bs = self.assets.blockstate(name)
        if bs is None:
            return None
        out = []
        for ap in resolve_blockstate(bs, props):
            m = self.assets.model(ap["model"])
            if not m["elements"]:
                continue
            out += self._rotate_all(name, m["elements"], m["textures"], ap["x"], ap["y"],
                                    ap["uvlock"], stats)
        return out or None

    def _rotate_all(self, name, elements, textures, x, y, uvlock, stats):
        out = []
        for el in elements:
            new = self._rotate_element(name, el, textures, x, y, uvlock, stats)
            if new:
                out.append(new)
        return out

    def _rotate_element(self, name, el, textures, x, y, uvlock, stats):
        for k in el:
            if k not in ("from", "to", "rotation", "shade", "faces", "shade_direction_override", "__comment"):
                self.dropped_keys.add(k)
        frm, to = el["from"], el["to"]
        faces = {}
        for d, f in el["faces"].items():
            tex = self.assets.resolve_texture(f.get("texture"), textures)
            if tex is None or tex.startswith("#"):
                stats["no_texture"] += 1
                continue
            tex = norm_tex(tex)
            if not tex.startswith(ATLAS_PREFIX):
                stats["bad_atlas"] += 1
                continue
            if "tintindex" in f:
                self._tinted.add(short(name))
            uv = f.get("uv") or bake.default_uv(frm, to, d)
            nf, nt, nd, nuv, nrot = bake.rotate_face(frm, to, d, uv, f.get("rotation", 0), x, y, uvlock)
            cf = f.get("cullface")
            face = {"texture": tex, "uv": list(nuv), "rotation": nrot,
                    "cullface": bake.rot_dir(cf, x, y) if cf else None}
            faces[nd] = (face, nf, nt)
        if not faces:
            return None
        # all faces share the rotated box (same from/to rotated)
        a, b = bake.rot_point(frm, x, y), bake.rot_point(to, x, y)
        nf = [min(a[i], b[i]) for i in range(3)]
        nt = [max(a[i], b[i]) for i in range(3)]
        new = {"from": nf, "to": nt, "faces": {d: v[0] for d, v in faces.items()}}
        rot = bake.rotate_element_rotation(el.get("rotation"), x, y)
        if rot:
            new["rotation"] = rot
        if el.get("shade") is False:
            new["shade"] = False
        elif "shade_direction_override" in el:
            new["shade_override"] = el["shade_direction_override"]
        return new

    @property
    def tinted(self):
        return sorted(self._tinted)

    # -- culling -------------------------------------------------------------------------
    def is_full_opaque(self, state):
        if state in self._full:
            return self._full[state]
        name, props = parse_state(state)
        res = False
        n = short(name)
        if n not in AIR and n != "light" and not substitute(name, props) and not any(w in n for w in NOT_OPAQUE_WORDS):
            bs = self.assets.blockstate(name)
            if bs is not None:
                aps = resolve_blockstate(bs, props)
                if len(aps) == 1:
                    m = self.assets.model(aps[0]["model"])
                    for el in m["elements"] or []:
                        if (el["from"] == [0, 0, 0] and el["to"] == [16, 16, 16]
                                and "rotation" not in el and len(el["faces"]) == 6):
                            res = True
        self._full[state] = res
        return res


OFFSET = {"down": (0, -1, 0), "up": (0, 1, 0), "north": (0, 0, -1),
          "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0)}


def num(v):
    r = round(v + 0.0, 4)
    if r == 0:
        return 0
    return int(r) if r == int(r) else r


def build_plane(schem, assets):
    """Return (model_dict, report_dict)."""
    w, h, l = schem.w, schem.h, schem.l
    s = choose_scale(w, h, l)
    cx, cy, cz = w / 2, h / 2, l / 2
    baker = Baker(assets)
    stats = {"substituted": {}, "no_texture": 0, "bad_atlas": 0}
    skipped = {}
    cache = {}
    blocks = kept = culled = 0
    out_elements = []
    tex_count = {}

    def m(v, c, b):  # block-local px -> model coord
        return 8 + (b + v / 16 - c) * 16 / s

    for y in range(h):
        for z in range(l):
            for x in range(w):
                st = schem.state(x, y, z)
                n = short(parse_state(st)[0])
                if n in AIR:
                    continue
                blocks += 1
                if st not in cache:
                    local = {"substituted": {}, "no_texture": 0, "bad_atlas": 0}
                    cache[st] = (baker.block_elements(st, local), local)
                els, local = cache[st]
                # per-state stats count once per block instance
                stats["no_texture"] += local["no_texture"]
                stats["bad_atlas"] += local["bad_atlas"]
                for k, v in local["substituted"].items():
                    stats["substituted"][k] = stats["substituted"].get(k, 0) + v
                if not els:
                    skipped[n] = skipped.get(n, 0) + 1
                    continue
                for el in els:
                    faces = {}
                    for d, f in el["faces"].items():
                        cf = f["cullface"]
                        if cf:
                            dx, dy, dz = OFFSET[cf]
                            nb = schem.state(x + dx, y + dy, z + dz)
                            if nb is not None and baker.is_full_opaque(nb):
                                culled += 1
                                continue
                        faces[d] = f
                    if not faces:
                        continue
                    kept += len(faces)
                    ne = {"from": [m(v, c, b) for v, c, b in zip(el["from"], (cx, cy, cz), (x, y, z))],
                          "to": [m(v, c, b) for v, c, b in zip(el["to"], (cx, cy, cz), (x, y, z))],
                          "faces": {}}
                    r = el.get("rotation")
                    if r:
                        ne["rotation"] = {
                            "origin": [m(v, c, b) for v, c, b in zip(r["origin"], (cx, cy, cz), (x, y, z))],
                            "axis": r["axis"], "angle": r["angle"]}
                        if r.get("rescale"):
                            ne["rotation"]["rescale"] = True
                    if el.get("shade") is False:
                        ne["shade"] = False
                    if "shade_override" in el:
                        ne["shade_override"] = el["shade_override"]
                    for d, f in faces.items():
                        ne["faces"][d] = f
                        tex_count[f["texture"]] = tex_count.get(f["texture"], 0) + 1
                    out_elements.append(ne)

    # textures: deterministic order by first use frequency
    order = sorted(tex_count, key=lambda t: (-tex_count[t], t))
    idx = {t: str(i) for i, t in enumerate(order)}
    final = []
    for ne in out_elements:
        e = {"from": [num(v) for v in ne["from"]], "to": [num(v) for v in ne["to"]]}
        if "rotation" in ne:
            r = ne["rotation"]
            e["rotation"] = {"origin": [num(v) for v in r["origin"]], "axis": r["axis"],
                             "angle": num(r["angle"])}
            if r.get("rescale"):
                e["rotation"]["rescale"] = True
        if "shade" in ne:
            e["shade"] = False
            e["shade_direction_override"] = "up"
        elif "shade_override" in ne:
            e["shade_direction_override"] = ne["shade_override"]
        e["faces"] = {}
        for d in bake.DIRS:
            f = ne["faces"].get(d)
            if not f:
                continue
            ff = {"uv": [num(v) for v in f["uv"]], "texture": "#" + idx[f["texture"]]}
            if f["rotation"]:
                ff["rotation"] = f["rotation"]
            e["faces"][d] = ff
        final.append(e)
    textures = {idx[t]: t for t in order}
    if order:
        textures["particle"] = order[0]
    model = {"textures": textures, "elements": final}
    text = dumps_model(model)
    report = {
        "blocks": blocks, "elements": len(final), "faces_kept": kept, "faces_culled": culled,
        "faces_no_texture": stats["no_texture"], "faces_bad_atlas": stats["bad_atlas"],
        "substituted": stats["substituted"], "skipped": dict(sorted(skipped.items())),
        "tinted": baker.tinted, "json_bytes": len(text.encode()), "model_scale": s,
        "textures": sorted(order), "dropped_element_keys": sorted(baker.dropped_keys),
    }
    return model, text, report


def dumps_model(model):
    comp = lambda o: json.dumps(o, separators=(",", ":"))
    lines = ",\n".join(comp(e) for e in model["elements"])
    return '{"textures":%s,\n"elements":[\n%s\n]}\n' % (comp(model["textures"]), lines)
