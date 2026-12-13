"""Optional orthographic previews (needs Pillow). Flat colour = average texture colour."""
import io

import bake

SHADE = {"up": 1.0, "down": 0.5, "north": 0.8, "south": 0.8, "west": 0.65, "east": 0.65}


def _avg(assets, tex, cache):
    if tex not in cache:
        from PIL import Image
        im = Image.open(io.BytesIO(assets.read_texture(tex))).convert("RGBA")
        im = im.crop((0, 0, im.width, im.width))  # first frame of animated strips
        px = [p for p in im.getdata() if p[3] > 0]
        n = max(len(px), 1)
        cache[tex] = tuple(sum(p[i] for p in px) // n for i in range(3)) if px else (255, 0, 255)
    return cache[tex]


def render(model, assets, out_prefix, px=64):
    from PIL import Image, ImageDraw
    cache = {}
    quads = []
    for el in model["elements"]:
        for d, tex, q in bake.element_quads(el):
            t = model["textures"][tex[1:]]
            col = _avg(assets, t, cache)
            f = SHADE[d]
            quads.append((d, [p for p, _ in q], tuple(int(c * f) for c in col)))
    views = {  # name: (horizontal axis, vertical axis, depth axis, flip vertical, depth sign)
        "top": (0, 2, 1, False, 1),
        "side": (2, 1, 0, True, 1),
        "front": (0, 1, 2, True, -1),
    }
    scale = px / 16 * 2  # 48 model units -> 48*px/8
    paths = []
    for name, (ha, va, da, flip, ds) in views.items():
        size = int(48 * scale)
        img = Image.new("RGB", (size, size), (24, 24, 28))
        dr = ImageDraw.Draw(img)
        for d, pts, col in sorted(quads, key=lambda q: ds * sum(p[da] for p in q[1])):
            poly = []
            for p in pts:
                hx = (p[ha] + 16) * scale
                vy = (p[va] + 16) * scale
                poly.append((hx, size - vy if flip else vy))
            dr.polygon(poly, fill=col)
        path = "%s_%s.png" % (out_prefix, name)
        img.save(path)
        paths.append(path)
    return paths
