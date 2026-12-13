import gzip
import os
import struct
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import bake  # noqa: E402
import nbt  # noqa: E402
from assets import Assets, resolve_blockstate, parse_state  # noqa: E402
from planebuild import Baker, build_plane, choose_scale  # noqa: E402

DEFAULT_JARS = [
    "/home/rattly/.local/share/Polyfrost/OneClient/metadata/versions/26.3-0.20.1/26.3-0.20.1.jar",
    "/tmp/claude-1000/s/958186820259/scratchpad/jars/1.21.8.jar",
]


def jar_paths():
    env = os.environ.get("LOBBY_PLANES_JARS")
    paths = env.split(os.pathsep) if env else DEFAULT_JARS
    return paths if all(os.path.exists(p) for p in paths) else None


JARS = jar_paths()
ASSETS = Assets(JARS) if JARS else None
need_jars = unittest.skipUnless(JARS, "client jars not available (set LOBBY_PLANES_JARS)")


def tag(t, name, payload):
    n = name.encode()
    return bytes([t]) + struct.pack(">H", len(n)) + n + payload


def s_(v):
    b = v.encode()
    return struct.pack(">H", len(b)) + b


class FakeSchem:
    def __init__(self, w, h, l, blocks):
        self.w, self.h, self.l = w, h, l
        self.blocks = blocks  # (x,y,z) -> state

    def state(self, x, y, z):
        if not (0 <= x < self.w and 0 <= y < self.h and 0 <= z < self.l):
            return None
        return self.blocks.get((x, y, z), "minecraft:air")


class NbtTests(unittest.TestCase):
    def test_varints(self):
        self.assertEqual(nbt.read_varints(bytes([0, 1, 127, 128, 1, 0xFF, 0x7F])), [0, 1, 127, 128, 16383])
        with self.assertRaises(ValueError):
            nbt.read_varints(bytes([1, 2]), 3)

    def test_compound(self):
        pal = tag(10, "Palette", tag(3, "minecraft:air", struct.pack(">i", 0)) + tag(3, "minecraft:stone", struct.pack(">i", 1)) + b"\0")
        body = (tag(2, "Width", struct.pack(">h", 2)) + tag(2, "Height", struct.pack(">h", 1))
                + tag(2, "Length", struct.pack(">h", 1)) + pal
                + tag(7, "BlockData", struct.pack(">i", 2) + bytes([0, 1])) + b"\0")
        data = tag(10, "Schematic", body)
        name, root = nbt.parse_nbt(data)
        self.assertEqual(name, "Schematic")
        self.assertEqual(root["Width"], 2)
        self.assertEqual(root["Palette"]["minecraft:stone"], 1)
        self.assertEqual(root["BlockData"], b"\x00\x01")

    def test_load_schematic_v2_and_v3(self):
        import tempfile
        pal = tag(10, "Palette", tag(3, "minecraft:air", struct.pack(">i", 0)) + tag(3, "minecraft:stone", struct.pack(">i", 1)) + b"\0")
        dims = (tag(2, "Width", struct.pack(">h", 2)) + tag(2, "Height", struct.pack(">h", 1))
                + tag(2, "Length", struct.pack(">h", 1)))
        v2 = tag(10, "Schematic", dims + pal + tag(7, "BlockData", struct.pack(">i", 2) + bytes([0, 1])) + b"\0")
        blocks = tag(10, "Blocks", pal + tag(7, "Data", struct.pack(">i", 2) + bytes([1, 0])) + b"\0")
        v3 = tag(10, "", tag(10, "Schematic", dims + blocks + b"\0") + b"\0")
        for raw, expect in ((v2, "minecraft:stone"), (v3, "minecraft:air")):
            with tempfile.NamedTemporaryFile(suffix=".schem") as f:
                f.write(gzip.compress(raw))
                f.flush()
                s = nbt.load_schematic(f.name)
            self.assertEqual((s.w, s.h, s.l), (2, 1, 1))
            self.assertEqual(s.state(1, 0, 0), expect)

    def test_real_schematics(self):
        for stem in ("c17", "f22", "kf51leopard"):
            s = nbt.load_schematic(HERE.parent / "schems" / (stem + ".schem"))
            self.assertEqual(len(s.indices), s.w * s.h * s.l)
            self.assertIn("minecraft:air", s.palette.values())


class BlockstateTests(unittest.TestCase):
    def test_variant_selection(self):
        bs = {"variants": {"": {"model": "a"}, "facing=east": [{"model": "b", "y": 90}, {"model": "c"}]}}
        self.assertEqual(resolve_blockstate(bs, {"facing": "east"})[0]["model"], "b")
        self.assertEqual(resolve_blockstate(bs, {"facing": "east"})[0]["y"], 90)
        self.assertEqual(resolve_blockstate(bs, {"facing": "north"})[0]["model"], "a")

    def test_multipart(self):
        bs = {"multipart": [
            {"apply": {"model": "post"}, "when": {"up": "true"}},
            {"apply": {"model": "n"}, "when": {"north": "low|tall"}},
            {"apply": {"model": "or"}, "when": {"OR": [{"east": "tall"}, {"west": "tall"}]}},
            {"apply": {"model": "and"}, "when": {"AND": [{"east": "low"}, {"up": "true"}]}},
            {"apply": [{"model": "always"}]},
        ]}
        got = [a["model"] for a in resolve_blockstate(bs, {"up": "true", "north": "tall", "east": "low", "west": "none"})]
        self.assertEqual(got, ["post", "n", "and", "always"])
        got = [a["model"] for a in resolve_blockstate(bs, {"up": "false", "north": "none", "west": "tall"})]
        self.assertEqual(got, ["or", "always"])

    @need_jars
    def test_real_wall(self):
        name, props = parse_state("minecraft:andesite_wall[east=low,north=none,south=tall,up=true,waterlogged=false,west=none]")
        aps = resolve_blockstate(ASSETS.blockstate(name), props)
        self.assertEqual([(a["model"].split("/")[-1], a["y"]) for a in aps],
                         [("andesite_wall_post", 0), ("andesite_wall_side", 90), ("andesite_wall_side_tall", 180)])


def norm_quads(quads):
    return sorted(
        (tex, tuple(sorted((tuple(round(c, 3) + 0.0 for c in p), tuple(round(c, 3) + 0.0 for c in uv)) for p, uv in q)))
        for tex, q in quads
    )


def lock_uv(pos, d):
    x, y, z = pos
    return {"up": (x, z), "down": (x, 16 - z), "north": (16 - x, 16 - y), "south": (x, 16 - y),
            "west": (z, 16 - y), "east": (16 - z, 16 - y)}[d]


class UvMatchTests(unittest.TestCase):
    def reference(self, elements, textures, ap):
        """Rotate vanilla-baked world quads by the blockstate rotation."""
        out = []
        for el in elements:
            faces = {}
            for d, f in el["faces"].items():
                faces[d] = dict(f, texture=ASSETS.resolve_texture(f["texture"], textures))
            for d, tex, q in bake.element_quads(dict(el, faces=faces)):
                rq = []
                nd = bake.rot_dir(d, ap["x"], ap["y"])
                for p, uv in q:
                    rp = bake.rot_point(p, ap["x"], ap["y"])
                    rq.append((rp, lock_uv(rp, nd) if ap["uvlock"] else uv))
                out.append((tex, rq))
        return out

    def check(self, state):
        name, props = parse_state(state)
        aps = resolve_blockstate(ASSETS.blockstate(name), props)
        self.assertTrue(aps)
        baker = Baker(ASSETS)
        total = 0
        for ap in aps:
            m = ASSETS.model(ap["model"])
            stats = {"substituted": {}, "no_texture": 0, "bad_atlas": 0}
            got_els = baker._rotate_all(name, m["elements"], m["textures"], ap["x"], ap["y"], ap["uvlock"], stats)
            emitted = []
            for el in got_els:
                el2 = dict(el, faces={d: {"uv": f["uv"], "rotation": f["rotation"], "texture": f["texture"]}
                                     for d, f in el["faces"].items()})
                for d, tex, q in bake.element_quads(el2):
                    emitted.append((tex, q))
            ref = self.reference(m["elements"], m["textures"], ap)
            ref = [(("minecraft:" + t) if ":" not in t else t, q) for t, q in ref]
            self.assertEqual(norm_quads(ref), norm_quads(emitted), state)
            total += len(ref)
        self.assertGreater(total, 0)

    @need_jars
    def test_stairs_outer_left_top(self):
        self.check("minecraft:stone_stairs[facing=east,half=top,shape=outer_left]")

    @need_jars
    def test_stairs_other_facings(self):
        for f in ("north", "south", "west"):
            for sh in ("straight", "inner_right", "outer_right"):
                self.check("minecraft:stone_stairs[facing=%s,half=bottom,shape=%s]" % (f, sh))

    @need_jars
    def test_trapdoor_open_west(self):
        self.check("minecraft:exposed_copper_trapdoor[facing=west,half=bottom,open=true,powered=false,waterlogged=false]")
        self.check("minecraft:exposed_copper_trapdoor[facing=west,half=top,open=false,powered=false,waterlogged=false]")

    @need_jars
    def test_wall_multipart(self):
        self.check("minecraft:andesite_wall[east=low,north=tall,south=low,up=true,waterlogged=false,west=tall]")

    @need_jars
    def test_element_rotation_chain_and_piston(self):
        self.check("minecraft:iron_chain[axis=x,waterlogged=false]")
        self.check("minecraft:iron_chain[axis=z,waterlogged=false]")
        self.check("minecraft:piston[extended=false,facing=up]")
        self.check("minecraft:piston[extended=false,facing=south]")

    @need_jars
    def test_element_rotation_flips_angle(self):
        r = bake.rotate_element_rotation({"origin": [8, 8, 8], "axis": "y", "angle": 45}, 180, 0)
        self.assertEqual((r["axis"], r["angle"]), ("y", -45))
        r = bake.rotate_element_rotation({"origin": [8, 8, 8], "axis": "y", "angle": 45}, 0, 90)
        self.assertEqual((r["axis"], r["angle"]), ("y", 45))


class ContractTests(unittest.TestCase):
    def build(self, schem):
        return build_plane(schem, ASSETS)

    def test_scale(self):
        self.assertEqual(choose_scale(1, 1, 1), 1)
        self.assertEqual(choose_scale(3, 1, 1), 1)
        self.assertEqual(choose_scale(4, 1, 1), 2)
        self.assertEqual(choose_scale(60, 27, 51), 32)

    @need_jars
    def test_single_stone(self):
        model, _, rep = self.build(FakeSchem(1, 1, 1, {(0, 0, 0): "minecraft:stone"}))
        self.assertEqual(rep["model_scale"], 1)
        el = model["elements"][0]
        self.assertEqual((el["from"], el["to"]), ([0, 0, 0], [16, 16, 16]))
        self.assertEqual(len(el["faces"]), 6)

    @need_jars
    def test_offset_contract(self):
        w = 100
        model, _, rep = self.build(FakeSchem(w, 1, 1, {(0, 0, 0): "minecraft:stone"}))
        s = rep["model_scale"]
        self.assertEqual(s, 64)
        el = model["elements"][0]
        self.assertAlmostEqual(el["from"][0], 8 + (0 - w / 2) * 16 / s, places=3)
        self.assertAlmostEqual(el["to"][0], 8 + (1 - w / 2) * 16 / s, places=3)
        self.assertAlmostEqual(el["from"][1], 8 + (0 - 0.5) * 16 / s, places=3)
        self.assertAlmostEqual(el["to"][2], 8 + (1 - 0.5) * 16 / s, places=3)

    @need_jars
    def test_cull_adjacent_stone(self):
        model, _, rep = self.build(FakeSchem(2, 1, 1, {(0, 0, 0): "minecraft:stone", (1, 0, 0): "minecraft:stone"}))
        self.assertEqual(rep["faces_culled"], 2)
        self.assertEqual(rep["faces_kept"], 10)
        faces0 = model["elements"][0]["faces"]
        self.assertNotIn("east", faces0)
        self.assertNotIn("west", model["elements"][1]["faces"])

    @need_jars
    def test_glass_does_not_cull(self):
        model, _, rep = self.build(FakeSchem(2, 1, 1, {(0, 0, 0): "minecraft:stone", (1, 0, 0): "minecraft:glass"}))
        # only the glass face that touches the opaque stone goes; the stone face stays
        self.assertEqual(rep["faces_culled"], 1)
        self.assertIn("east", model["elements"][0]["faces"])

    @need_jars
    def test_substitution_and_skip(self):
        _, _, rep = self.build(FakeSchem(3, 1, 1, {
            (0, 0, 0): "minecraft:chest[facing=north]",
            (1, 0, 0): "minecraft:oak_wall_sign[facing=east,waterlogged=false]",
            (2, 0, 0): "minecraft:white_banner[rotation=0]"}))
        self.assertEqual(rep["substituted"], {"chest": 1, "wall_sign": 1})
        self.assertEqual(rep["skipped"], {"white_banner": 1})

    @need_jars
    def test_generated_models(self):
        from nbt import load_schematic
        for stem in ("c17", "f22", "kf51leopard"):
            schem = load_schematic(HERE.parent / "schems" / (stem + ".schem"))
            model, _, rep = self.build(schem)
            self.assertEqual(rep["model_scale"], choose_scale(schem.w, schem.h, schem.l))
            for el in model["elements"]:
                for v in el["from"] + el["to"]:
                    self.assertTrue(-16 <= v <= 32, (stem, el))
                for f in el["faces"].values():
                    self.assertIn(f["texture"][1:], model["textures"])
            self.assertEqual(ASSETS.missing_textures(rep["textures"]), [], stem)
            for t in model["textures"].values():
                self.assertTrue(t.startswith("minecraft:block/"))


if __name__ == "__main__":
    unittest.main()
