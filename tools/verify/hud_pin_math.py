#!/usr/bin/env python3
"""Check the fixed-size pinned HUD text maths (contract: SovereignTinsel/docs/HUD_PIN.md).

`pin()` mirrors the GLSL function `hudPin` in tools/generate/boundaries/boundary_shaders.py
(`HUD_VS`) line for line; keep the two visibly identical. Run: python3 -I tools/verify/hud_pin_math.py
"""
import math


def gl_round(v):
    return math.floor(v + 0.5)


def pin(x, y, color, W, H, screen_w):
    """x, y: vertex in GUI px from the left / top edge. color: (r, g, b) bytes.
    W, H: GUI size in px. screen_w: framebuffer width. Returns (x, y, (r, g, b))."""
    r, g, b = color
    if (g & 15) != 11 or (b & 12) != 4:
        return x, y, color
    side = (r & 1) != 0
    bottom = (r & 2) != 0
    size = float(((r >> 2) & 3) + 1)
    lift = (b & 3) ^ 2
    hw = W * 0.5
    gui = max(1.0, math.floor(screen_w / W + 0.5))
    k = size / gui
    shift = math.floor(hw + 0.01) - 240.0
    band = math.floor((x - hw) / 1024.0 + 0.5)
    x -= 1024.0 * band
    y += band
    y -= 128.0 * lift
    if not side:
        nx = hw + k * (x - hw)
    elif x >= hw:
        nx = W - k * (W - (x + shift))
    else:
        nx = k * (x - shift)
    if not bottom:
        ny = k * y
    else:
        ny = H - k * (H - y)
    out = ((r & 240) | 8, (g & 240) | 8, (b & 240) | 8)
    return nx, ny, out


def tag(size, side=False, bottom=False, lift=0, base=(0x40, 0x80, 0x30)):
    """The colour a server sends: channel c as (c & 0xF0) | nibble."""
    r = (base[0] & 240) | (1 if side else 0) | (2 if bottom else 0) | ((size - 1) << 2)
    return r, (base[1] & 240) | 0x0B, (base[2] & 240) | 0x04 | (lift ^ 2)


def gui(scale, fb_w, fb_h):
    """Vanilla GUI size for a framebuffer and scale (ceil division)."""
    return math.ceil(fb_w / scale), math.ceil(fb_h / scale)


def close(a, b):
    return abs(a - b) < 1e-9


def main():
    # untagged colours are untouched
    assert pin(12.0, 7.0, (0x55, 0xAA, 0xFF), 480, 270, 960) == (12.0, 7.0, (0x55, 0xAA, 0xFF))

    # GUI scale 2, size 2: k = 1, a 960x540 framebuffer is exactly the 480-px canvas, nothing moves
    W, H = gui(2, 960, 540)
    for side, bottom, x in ((False, False, 300.0), (True, False, 30.0), (True, False, 450.0), (False, True, 100.0)):
        nx, ny, _ = pin(x, 40.0, tag(2, side, bottom), W, H, 960)
        assert close(nx, x), (side, bottom, nx)
        assert close(ny, 40.0 if not bottom else 40.0), (side, bottom, ny)

    # displayed colour: (c & 0xF0) | 0x08 per channel
    assert pin(1.0, 1.0, tag(2, base=(0x47, 0x93, 0xD1)), W, H, 960)[2] == (0x48, 0x98, 0xD8)

    # GUI scale 4, size 2 (k = 0.5): centre/top glyph halves its distance from the centre and the top
    W, H = gui(4, 1920, 1080)
    hw = W / 2
    nx, ny, _ = pin(hw + 100.0, 60.0, tag(2), W, H, 1920)
    assert close(nx, hw + 50.0) and close(ny, 30.0), (nx, ny)
    nx, ny, _ = pin(hw - 100.0, 60.0, tag(2), W, H, 1920)
    assert close(nx, hw - 50.0), nx

    # side/right glyph 10 px from the virtual right edge, on a 1000-px-wide GUI (scale 2 and 4)
    for scale in (2, 4):
        W, H = gui(scale, 1000 * scale, 600 * scale)
        assert W == 1000
        shift = math.floor(W / 2 + 0.01) - 240
        k = 2.0 / scale
        x = 470.0 + shift                       # virtual x 470 = 10 px from the virtual right edge
        nx, _, _ = pin(x, 50.0, tag(2, side=True), W, H, W * scale)
        assert close(W - nx, 10.0 * k), (scale, W - nx)
        # and a left glyph 10 px from the virtual left edge stays 10 k from the real left edge
        nx, _, _ = pin(10.0 + shift, 50.0, tag(2, side=True), W, H, W * scale)
        assert close(nx, 10.0 * k), (scale, nx)

    # bottom glyph keeps k * distance from the bottom
    for scale, size in ((4, 2), (1, 3), (3, 1)):
        W, H = gui(scale, 1920, 1080)
        k = size / scale
        _, ny, _ = pin(W / 2 + 100.0, H - 25.0, tag(size, bottom=True), W, H, 1920)
        assert close(H - ny, 25.0 * k), (scale, size, H - ny)

    # the GUI scale is at least 1 and k never exceeds size
    nx, _, _ = pin(1100.0, 10.0, tag(4), 3000, 2000, 1000)    # within +-512 of the centre (band 0)
    assert close(nx, 1500 + 4.0 * (1100.0 - 1500)), nx

    # lift 0 is version 1's nibble (B & 15 == 6) and moves nothing extra
    assert tag(2)[2] & 15 == 6
    W, H = gui(4, 1920, 1080)
    for side, bottom in ((False, False), (False, True), (True, False), (True, True)):
        for size in (1, 2, 4):
            k = size / 4
            for x in (30.0, W / 2 + 70.0):
                _, y0, _ = pin(x, 300.0, tag(size, side, bottom), W, H, 1920)
                _, y0b, _ = pin(x, 300.0, tag(size, side, bottom, lift=0), W, H, 1920)
                assert y0 == y0b
                for lift in (1, 2, 3):
                    t = tag(size, side, bottom, lift)
                    assert t[2] & 3 == lift ^ 2
                    nx, y1, col = pin(x, 300.0, t, W, H, 1920)
                    nx0, _, _ = pin(x, 300.0, tag(size, side, bottom), W, H, 1920)
                    assert close(nx, nx0) and close(y0 - y1, 128.0 * lift * k), (side, bottom, size, lift, y0 - y1)
                    assert col[2] & 15 == 8
    # version 3 row band: band 0 is unchanged, a glyph b * 1024 px right lands where the unshifted one with y + b would
    for scale, (fw, fh) in ((2, (960, 540)), (4, (1920, 1080)), (3, (1500, 900))):
        W, H = gui(scale, fw, fh)
        for side, bottom in ((False, False), (False, True), (True, False), (True, True)):
            for size in (1, 2, 4):
                for lift in (0, 1, 3):
                    t = tag(size, side, bottom, lift)
                    for x in (5.0, W / 2 - 300.0, W / 2 - 1.0, W / 2, W / 2 + 70.0, W - 3.0, W / 2 + 511.0, W / 2 - 511.0):
                        for y in (0.0, 37.0, 300.0):
                            ref = pin(x, y, t, W, H, fw)
                            assert pin(x, y, t, W, H, fw) == ref
                            for b in range(1, 64):
                                nx, ny, col = pin(x + 1024.0 * b, y, t, W, H, fw)
                                rx, ry, rcol = pin(x, y + b, t, W, H, fw)
                                assert close(nx, rx) and close(ny, ry) and col == rcol, (scale, side, bottom, size, lift, x, b)
                                # the decoded x (not the shifted one) decides left/right
                                assert close(nx, pin(x, y + b, t, W, H, fw)[0])
    # untagged glyphs far to the right are untouched
    assert pin(2000.0, 7.0, (0x55, 0xAA, 0xFF), 480, 270, 960)[:2] == (2000.0, 7.0)
    # tags that are not tags: B & 12 != 4 stays untouched
    assert pin(5.0, 5.0, (0x40, 0x8B, 0x38), 480, 270, 960)[:2] == (5.0, 5.0)
    print("hud_pin_math: ok")


if __name__ == "__main__":
    main()
