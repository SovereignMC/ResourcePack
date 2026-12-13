"""Vanilla-style face baking and blockstate rotation (stdlib only).

Coordinates are in block-local pixels (0..16 per block). Block states rotate X first,
then Y, about (8, 8, 8), exactly as vanilla does.
"""
import math

DIRS = ("down", "up", "north", "south", "west", "east")
NORMAL = {
    "down": (0, -1, 0), "up": (0, 1, 0), "north": (0, 0, -1),
    "south": (0, 0, 1), "west": (-1, 0, 0), "east": (1, 0, 0),
}
BY_NORMAL = {v: k for k, v in NORMAL.items()}
AXIS_VEC = {"x": (1, 0, 0), "y": (0, 1, 0), "z": (0, 0, 1)}


def face_vertices(frm, to, d):
    x0, y0, z0 = frm
    x1, y1, z1 = to
    return {
        "down": ((x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)),
        "up": ((x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)),
        "north": ((x1, y1, z0), (x1, y0, z0), (x0, y0, z0), (x0, y1, z0)),
        "south": ((x0, y1, z1), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1)),
        "west": ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
        "east": ((x1, y1, z1), (x1, y0, z1), (x1, y0, z0), (x1, y1, z0)),
    }[d]


def default_uv(frm, to, d):
    x0, y0, z0 = frm
    x1, y1, z1 = to
    return {
        "down": [x0, 16 - z1, x1, 16 - z0],
        "up": [x0, z0, x1, z1],
        "north": [16 - x1, 16 - y1, 16 - x0, 16 - y0],
        "south": [x0, 16 - y1, x1, 16 - y0],
        "west": [z0, 16 - y1, z1, 16 - y0],
        "east": [16 - z1, 16 - y1, 16 - z0, 16 - y0],
    }[d]


def bake_face(frm, to, d, uv, rot):
    """Return 4 (position, uv) pairs, vanilla vertex order."""
    out = []
    for i, p in enumerate(face_vertices(frm, to, d)):
        j = (i + rot // 90) % 4
        u = uv[0] if j in (0, 1) else uv[2]
        v = uv[1] if j in (0, 3) else uv[3]
        out.append((tuple(p), (u, v)))
    return out


def _rotx(v):
    return (v[0], v[2], -v[1])


def _roty(v):
    return (-v[2], v[1], v[0])


def rot_vec(v, x, y):
    """Rotate a direction vector by blockstate x then y (degrees, multiples of 90)."""
    for _ in range((x // 90) % 4):
        v = _rotx(v)
    for _ in range((y // 90) % 4):
        v = _roty(v)
    return v


def rot_point(p, x, y):
    r = rot_vec((p[0] - 8, p[1] - 8, p[2] - 8), x, y)
    return (r[0] + 8, r[1] + 8, r[2] + 8)


def rot_dir(d, x, y):
    return BY_NORMAL[tuple(int(c) for c in rot_vec(NORMAL[d], x, y))]


def _key(v):
    return tuple(round(c, 3) + 0.0 for c in v)


def quad_key(quad):
    return frozenset((_key(p), _key(uv)) for p, uv in quad)


def uv_candidates(uv):
    u0, v0, u1, v1 = uv
    return ([u0, v0, u1, v1], [u1, v0, u0, v1], [u0, v1, u1, v0], [u1, v1, u0, v0])


def rotate_face(frm, to, d, uv, rot, x, y, uvlock):
    """Rotate one face by the blockstate rotation.

    Returns (new_from, new_to, new_dir, new_uv, new_rot). The result, baked on the
    rotated box, equals the rotated original quad (matched by vertices).
    """
    a, b = rot_point(frm, x, y), rot_point(to, x, y)
    nf = tuple(min(a[i], b[i]) for i in range(3))
    nt = tuple(max(a[i], b[i]) for i in range(3))
    nd = rot_dir(d, x, y)
    if uvlock:
        return nf, nt, nd, default_uv(nf, nt, nd), 0
    target = quad_key([(rot_point(p, x, y), uv_) for p, uv_ in bake_face(frm, to, d, uv, rot)])
    for r2 in (0, 90, 180, 270):
        for cand in uv_candidates(uv):
            if quad_key(bake_face(nf, nt, nd, cand, r2)) == target:
                return nf, nt, nd, cand, r2
    raise AssertionError("no UV match for %s %s %s %s rot=%s x=%s y=%s" % (frm, to, d, uv, rot, x, y))


def rotate_element_rotation(rot, x, y):
    """Rotate an element `rotation` dict by the blockstate rotation."""
    if not rot:
        return None
    vec = rot_vec(AXIS_VEC[rot["axis"]], x, y)
    sign = 1
    axis = None
    for name, av in AXIS_VEC.items():
        if vec == av:
            axis = name
        elif vec == tuple(-c for c in av):
            axis, sign = name, -1
    out = {
        "origin": list(rot_point(rot.get("origin", [8, 8, 8]), x, y)),
        "axis": axis,
        "angle": rot["angle"] * sign,
    }
    if rot.get("rescale"):
        out["rescale"] = True
    return out


def _apply_element_rotation(p, rot):
    if not rot:
        return p
    o = rot.get("origin", [8, 8, 8])
    ang = math.radians(rot["angle"])
    c, s = math.cos(ang), math.sin(ang)
    px, py, pz = p[0] - o[0], p[1] - o[1], p[2] - o[2]
    axis = rot["axis"]
    if axis == "x":
        py, pz = py * c - pz * s, py * s + pz * c
    elif axis == "y":
        px, pz = px * c + pz * s, -px * s + pz * c
    else:
        px, py = px * c - py * s, px * s + py * c
    if rot.get("rescale"):
        k = 1 / math.cos(ang)
        if axis == "x":
            py, pz = py * k, pz * k
        elif axis == "y":
            px, pz = px * k, pz * k
        else:
            px, py = px * k, py * k
    return (px + o[0], py + o[1], pz + o[2])


def element_quads(el):
    """World-space (element rotation applied) quads of an element dict:
    list of (direction, texture, quad)."""
    out = []
    for d, f in el["faces"].items():
        uv = f.get("uv") or default_uv(el["from"], el["to"], d)
        q = bake_face(el["from"], el["to"], d, uv, f.get("rotation", 0))
        q = [(_apply_element_rotation(p, el.get("rotation")), t) for p, t in q]
        out.append((d, f.get("texture"), q))
    return out
