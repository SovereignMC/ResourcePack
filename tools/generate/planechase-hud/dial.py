"""Vehicle dashboard dial art: 61 rev dial frames and the gear hub, ported from shade(), dial() and hub() of
PlaneChase docs/design/car-hud.html. Imported by generate.py, which adds the providers to every band font.

Frames are full colour (sent with white text), 96 x 88 layout px in 192 x 176 texel cells (the mock's 96 x 96 box
without its transparent bottom rows), 2x2 samples per texel. The hub is a white ring (tinted by the text colour)
and a dark disc, each 48 x 48 layout px in a 96 x 96 cell. Every cell pins its advance with an alpha-1 texel in
its bottom-right corner. Needs numpy.

Font rule: the dial frames are in all four row fonts (FONT_ROWS), like the small hub. The plugin draws them in y074,
or in y010 with a design cannon; servers with an older plugin draw them in y138 and y202. The client decodes the sheet
once per font file.
"""
import numpy as np
from PIL import Image

DIAL_BASE, HUB_RING, HUB_DISC = 0xE800, 0xE840, 0xE841
STEPS = 60
FONT_ROWS = (10, 74, 138, 202)
SCALE = 2
SUB = 2
WIDTH, HEIGHT, HUB = 96, 88, 48
COLUMNS = 8
AMBER, RED = 0.68, 0.81
START, SWEEP = np.radians(150.0), np.radians(240.0)
DARK = (10, 14, 22)


def samples(width, height):
    """Layout coordinates of the SUB x SUB samples of every texel, as two (height*SCALE*SUB, width*SCALE*SUB) grids."""
    step = 1.0 / (SCALE * SUB)
    return np.meshgrid((np.arange(width * SCALE * SUB) + 0.5) * step, (np.arange(height * SCALE * SUB) + 0.5) * step)


def resolve(rgba):
    """Box filter to texels: colour weighted by alpha, alpha averaged."""
    h, w = rgba.shape[0] // SUB, rgba.shape[1] // SUB
    blocks = rgba.reshape(h, SUB, w, SUB, 4)
    alpha = blocks[..., 3].sum(axis=(1, 3))
    colour = (blocks[..., :3] * blocks[..., 3:]).sum(axis=(1, 3)) / np.maximum(alpha, 1)[..., None]
    out = np.dstack([colour, alpha / (SUB * SUB)])
    out[alpha == 0] = 0
    return Image.fromarray(np.rint(out).astype(np.uint8), "RGBA")


def frames():
    px, py = samples(WIDTH, HEIGHT)
    dx, dy = px - 48, py - 48
    rr = np.hypot(dx, dy)
    k = np.mod(np.arctan2(dy, dx) - START, 2 * np.pi) / SWEEP
    arc = k <= 1
    ring = arc & (rr >= 39) & (rr <= 45.5)
    outer = arc & ~ring & (rr >= 46.4) & (rr <= 47.4)
    disc = ~ring & ~outer & (dy < 38) & ((rr < 39) | ((k > 1) & (rr < 47.4)))
    segment = k * 48
    index = np.floor(segment)
    gap = ring & ((segment - index < 0.1) | (segment - index > 0.9))
    middle = (index + 0.5) / 48

    base = np.zeros(px.shape + (4,))
    base[disc] = (*DARK, 170)
    base[gap] = (*DARK, 190)
    base[outer] = (107, 118, 144, 255)
    base[outer & (k >= AMBER)] = (255, 184, 77, 255)
    base[outer & (k >= RED)] = (255, 82, 82, 255)
    lit = np.empty(px.shape + (4,))
    lit[..., 0] = 70 + np.floor(middle * 90 + 0.5)
    lit[..., 1] = 214
    lit[..., 2] = 120 + np.floor(middle * 20 + 0.5)
    lit[..., 3] = 255
    lit[middle >= AMBER] = (255, 184, 77, 255)
    lit[middle >= RED] = (255, 70, 70, 255)
    unlit = np.empty(px.shape + (4,))
    unlit[...] = (52, 60, 78, 255)
    unlit[middle >= AMBER] = (104, 78, 34, 255)
    unlit[middle >= RED] = (104, 38, 46, 255)
    segments = ring & ~gap

    result = []
    for value in range(STEPS + 1):
        f = value / STEPS
        rgba = base.copy()
        on = segments & (middle <= f)
        off = segments & (middle > f)
        rgba[on] = lit[on]
        rgba[off] = unlit[off]
        angle = START + SWEEP * f
        along = dx * np.cos(angle) + dy * np.sin(angle)
        across = np.abs(-dx * np.sin(angle) + dy * np.cos(angle))
        reach = (along > 22) & (along < 46.5)
        half = 1.9 - (along - 22) / 24.5 * 1.1
        rgba[reach & (across >= half) & (across < half + 1)] = (*DARK, 255)
        needle = reach & (across < half)
        rgba[needle] = (255, 122, 60, 255)
        rgba[needle & (along > 37)] = (255, 255, 255, 255)
        result.append(resolve(rgba))
    return result


def pinned(cell):
    corner = (cell.width - 1, cell.height - 1)
    assert cell.getpixel(corner)[3] == 0, "dial art: pin texel is on ink"
    cell.putpixel(corner, (255, 255, 255, 1))
    return cell


def dial_sheet():
    cells = [pinned(cell) for cell in frames()]
    rows = -(-len(cells) // COLUMNS)
    cw, ch = WIDTH * SCALE, HEIGHT * SCALE
    sheet = Image.new("RGBA", (cw * COLUMNS, ch * rows), (0, 0, 0, 0))
    for i, cell in enumerate(cells):
        sheet.paste(cell, (i % COLUMNS * cw, i // COLUMNS * ch))
    return sheet


def hub_sheet():
    """Ring (white, radius 19.25 to 21 layout px) and disc (radius 19.5, its edge under the ring)."""
    px, py = samples(HUB, HUB)
    rr = np.hypot(px - 24, py - 24)
    sheet = Image.new("RGBA", (2 * HUB * SCALE, HUB * SCALE), (0, 0, 0, 0))
    for i, (mask, colour) in enumerate((((rr >= 19.25) & (rr <= 21), (255, 255, 255)), (rr <= 19.5, DARK))):
        rgba = np.zeros(px.shape + (4,))
        rgba[mask] = (*colour, 255)
        sheet.paste(pinned(resolve(rgba)), (i * HUB * SCALE, 0))
    return sheet


def dial_chars():
    codes = [chr(DIAL_BASE + i) for i in range(STEPS + 1)]
    codes += ["\0"] * (-len(codes) % COLUMNS)
    return ["".join(codes[i:i + COLUMNS]) for i in range(0, len(codes), COLUMNS)]
