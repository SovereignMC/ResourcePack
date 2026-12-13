"""Vanilla asset access: client jars, blockstate and model resolution."""
import json
import zipfile


def parse_state(s):
    """'minecraft:stone_stairs[facing=east]' -> ('minecraft:stone_stairs', {'facing': 'east'})."""
    if "[" not in s:
        return s, {}
    name, rest = s.split("[", 1)
    props = {}
    for kv in rest.rstrip("]").split(","):
        if kv:
            k, v = kv.split("=", 1)
            props[k] = v
    return name, props


def short(name):
    return name.split(":", 1)[1] if ":" in name else name


def norm_tex(t):
    return t if ":" in t else "minecraft:" + t


def _when_ok(when, props):
    if "OR" in when:
        return any(_when_ok(c, props) for c in when["OR"])
    if "AND" in when:
        return all(_when_ok(c, props) for c in when["AND"])
    for k, v in when.items():
        want = str(v).lower() if isinstance(v, bool) else str(v)
        if props.get(k) not in want.split("|"):
            return False
    return True


def _first(apply):
    return apply[0] if isinstance(apply, list) else apply


def resolve_blockstate(bs, props):
    """Return a list of {'model','x','y','uvlock'} for the state."""
    applies = []
    if "variants" in bs:
        best, best_n = None, -1
        for key, val in bs["variants"].items():
            kp = dict(kv.split("=", 1) for kv in key.split(",")) if key else {}
            if all(props.get(k) == v for k, v in kp.items()) and len(kp) > best_n:
                best, best_n = val, len(kp)
        if best is not None:
            applies.append(_first(best))
    else:
        for case in bs.get("multipart", []):
            when = case.get("when")
            if when is None or _when_ok(when, props):
                applies.append(_first(case["apply"]))
    return [
        {
            "model": a["model"],
            "x": a.get("x", 0) % 360,
            "y": a.get("y", 0) % 360,
            "uvlock": bool(a.get("uvlock", False)),
        }
        for a in applies
    ]


class Assets:
    """The first jar supplies blockstates/models; every jar must hold each texture."""

    def __init__(self, jar_paths):
        if not jar_paths:
            raise SystemExit("at least one client jar is required")
        self.jars = [zipfile.ZipFile(p) for p in jar_paths]
        self.names = [set(z.namelist()) for z in self.jars]
        self._models = {}
        self._bs = {}

    def _read(self, path):
        if path not in self.names[0]:
            return None
        return json.loads(self.jars[0].read(path))

    def blockstate(self, block):
        n = short(block)
        if n not in self._bs:
            self._bs[n] = self._read("assets/minecraft/blockstates/%s.json" % n)
        return self._bs[n]

    def _model_raw(self, name):
        n = short(name)
        if n.startswith("builtin/"):
            return None
        if n not in self._models:
            m = self._read("assets/minecraft/models/%s.json" % n)
            if m is None:
                raise KeyError("missing model " + name)
            self._models[n] = m
        return self._models[n]

    def model(self, name):
        """Resolved model: {'elements': list|None, 'textures': {var: str}}."""
        textures, elements = {}, None
        chain = []
        cur = name
        while cur:
            m = self._model_raw(cur)
            if m is None:
                break
            chain.append(m)
            cur = m.get("parent")
        for m in chain:  # nearest first
            if elements is None and "elements" in m:
                elements = m["elements"]
        for m in reversed(chain):  # parents first, children override
            textures.update(m.get("textures", {}))
        return {"elements": elements, "textures": textures}

    @staticmethod
    def resolve_texture(ref, textures):
        seen = 0
        while True:
            if isinstance(ref, dict):  # 26.x: {"sprite": ..., "force_translucent": ...}
                ref = ref.get("sprite")
            if ref is None or not ref.startswith("#"):
                break
            ref = textures.get(ref[1:])
            seen += 1
            if seen > 32:
                return None
        return ref

    def texture_path(self, tex):
        ns, p = norm_tex(tex).split(":", 1)
        return "assets/%s/textures/%s.png" % (ns, p)

    def missing_textures(self, texs):
        """[(texture, jar_index)] missing from any jar."""
        out = []
        for t in sorted(texs):
            path = self.texture_path(t)
            for i, names in enumerate(self.names):
                if path not in names:
                    out.append((t, i))
        return out

    def read_texture(self, tex):
        return self.jars[0].read(self.texture_path(tex))
