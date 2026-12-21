"""Glock 17 (first generation, 1982) pistol, 202 mm = 3.7 px at 1 px = 55 mm, drawn 1.5x (GAME_SCALE) = 5.5 px.

Gen 1: pebble-textured grip, no finger grooves, no accessory rail, square trigger guard.
Local origin = top-rear of the slide. Muzzle -Z, gun's own right side +X. The grip is raked
22.5 degrees back (real grip angle 22 degrees): every grip/magazine cube rotates (-22.5, 0, 0) about GP.
WeaponMechanics: semi-auto, 17 rounds, reload 30 ticks (1.5 s).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunlib  # noqa: E402
from gunlib import GunModel  # noqa: E402

gunlib.MATERIALS["glock_poly"] = gunlib.Material("#2b2c2e", "polymer", 0.04, -0.18, 0.0)
gunlib.MATERIALS["glock_slide"] = gunlib.Material("#34363a", "metal", 0.05, -0.22, 0.3)   # Tenifer matte black
gunlib.MATERIALS["sight_white"] = gunlib.Material("#e8e6dc", "polymer", 0.02, -0.05, 0.0)

# a pistol is small: allow a denser texture than the rifles (texture stays 128x128)
gunlib.DENSITIES = (12.0, 10.0, 8.0, 6.0, 5.0, 4.0)

m = GunModel("glock17", "Glock 17")


def pebble(fp):
    """Gen 1 pebble grip texture: scattered light/dark texels."""
    for (x, y) in fp.texels():
        r = fp.rng.random()
        if r < 0.16:
            fp.set(x, y, (30, 31, 33))
        elif r < 0.26:
            fp.set(x, y, (50, 51, 54))


def checker(fp):
    """Front/back strap checkering: alternating texels."""
    for (x, y) in fp.texels():
        if (x + y) % 2 == 0:
            fp.set(x, y, (26, 27, 29))


# ---------------------------------------------------------------- moving part bones
GP = (0.0, -0.8, -0.85)      # grip rake pivot (top centre of the grip)
GR = (-22.5, 0.0, 0.0)
m.part("bolt", (0, -0.25, 0.0))          # the slide
m.part("magazine", (0, -2.35, -0.85))
m.part("trigger", (0, -0.82, -1.7))
m.part("slide_stop", (-0.26, -0.6, -1.6))


def G(name, frm, to, mat, group="gun", **kw):
    """Grip-raked cube."""
    return m.box(name, frm, to, mat, group=group, rotation=GR, origin=GP, **kw)


# ---------------------------------------------------------------- slide (bolt bone)
S = "glock_slide"
m.box("slide", (-0.23, -0.51, -3.38), (0.23, -0.07, 0.0), S, group="bolt")
m.box("slide_top", (-0.16, -0.07, -3.36), (0.16, 0.0, -0.02), S, group="bolt")
for sx in (1, -1):   # 45 degree top bevels
    m.box(f"slide_bevel_{sx}", (sx * 0.19 - 0.05, -0.12, -3.36), (sx * 0.19 + 0.05, -0.02, -0.02), S,
          group="bolt", rotation=(0, 0, 45), origin=(sx * 0.19, -0.07, -1.7))
    # rear cocking serrations
    for i in range(6):
        z = -0.78 + i * 0.12
        a, b = sorted((sx * 0.23, sx * 0.255))
        m.box(f"serration{i}_{sx}", (a, -0.46, z), (b, -0.1, z + 0.06), "steel_dark", group="bolt")
# front of the slide tapers slightly (Gen 1 has a squared nose)
m.box("slide_nose", (-0.2, -0.48, -3.42), (0.2, -0.1, -3.38), S, group="bolt")
m.box("bore", (-0.09, -0.34, -3.425), (0.09, -0.16, -3.42), "steel_dark", group="bolt")
m.box("bore_crown", (-0.12, -0.37, -3.423), (0.12, -0.13, -3.421), "gunmetal", group="bolt")
# ejection port (right side + top) with the barrel hood showing through
m.box("eject_port_side", (0.23, -0.3, -1.95), (0.24, -0.07, -1.2), "steel_dark", group="bolt")
m.box("eject_port_top", (0.0, 0.0, -1.95), (0.16, 0.01, -1.2), "steel_dark", group="bolt")
m.box("barrel_hood", (-0.13, 0.01, -1.9), (0.13, 0.025, -1.35), "gunmetal", group="bolt")
m.box("extractor", (0.24, -0.24, -1.2), (0.26, -0.14, -0.85), "steel", group="bolt")
# rear plate + striker
m.box("slide_plate", (-0.15, -0.44, 0.0), (0.15, -0.1, 0.02), "gunmetal", group="bolt")
m.box("striker_hole", (-0.03, -0.3, 0.02), (0.03, -0.24, 0.025), "steel_dark", group="bolt")
# sights: plastic Gen 1 U-notch rear and dot front
m.box("rs_base", (-0.14, 0.0, -0.4), (0.14, 0.08, -0.12), "glock_poly", group="bolt")
m.box("rs_ear_l", (-0.14, 0.08, -0.36), (-0.04, 0.17, -0.14), "glock_poly", group="bolt")
m.box("rs_ear_r", (0.04, 0.08, -0.36), (0.14, 0.17, -0.14), "glock_poly", group="bolt")
m.box("rs_u_l", (-0.04, 0.1, -0.145), (-0.025, 0.17, -0.14), "sight_white", group="bolt")
m.box("rs_u_r", (0.025, 0.1, -0.145), (0.04, 0.17, -0.14), "sight_white", group="bolt")
m.box("rs_u_b", (-0.04, 0.085, -0.145), (0.04, 0.1, -0.14), "sight_white", group="bolt")
m.box("fs_base", (-0.07, 0.0, -3.3), (0.07, 0.05, -3.12), "glock_poly", group="bolt")
m.box("fs_post", (-0.04, 0.05, -3.27), (0.04, 0.15, -3.15), "glock_poly", group="bolt")
m.box("fs_dot", (-0.02, 0.1, -3.149), (0.02, 0.135, -3.145), "sight_white", group="bolt")

# ---------------------------------------------------------------- barrel, recoil spring guide (static)
m.box("barrel", (-0.1, -0.35, -3.36), (0.1, -0.15, -1.3), "gunmetal")
m.box("guide_rod", (-0.05, -0.47, -3.4), (0.05, -0.39, -2.0), "glock_poly")

# ---------------------------------------------------------------- frame
P = "glock_poly"
m.box("dust_cover", (-0.215, -0.8, -3.24), (0.215, -0.51, -1.95), P)
m.box("dust_cover_nose", (-0.2, -0.76, -3.3), (0.2, -0.55, -3.24), P)
m.box("frame_mid", (-0.24, -0.84, -1.95), (0.24, -0.51, -0.25), P)
m.box("frame_rail_l", (-0.245, -0.56, -3.2), (-0.215, -0.51, -0.25), "glock_poly")
m.box("frame_rail_r", (0.215, -0.56, -3.2), (0.245, -0.51, -0.25), "glock_poly")
m.box("beavertail", (-0.25, -0.9, -0.3), (0.25, -0.62, 0.1), P)
m.box("beavertail_lip", (-0.22, -0.68, -0.05), (0.22, -0.6, 0.16), P)
# takedown lever (both sides), pins, magazine release
for sx in (1, -1):
    a, b = sorted((sx * 0.24, sx * 0.27))
    m.box(f"takedown_{sx}", (a, -0.62, -2.18), (b, -0.54, -1.98), "steel")
    a2, b2 = sorted((sx * 0.24, sx * 0.255))
    for i, (z, y) in enumerate(((-2.28, -0.72), (-1.12, -0.7), (-0.42, -0.68))):
        m.box(f"pin{i}_{sx}", (a2, y - 0.04, z - 0.04), (b2, y + 0.04, z + 0.04), "gunmetal")
m.box("mag_release", (-0.3, -1.0, -1.32), (-0.24, -0.88, -1.16), "glock_poly")
m.box("mag_release_r", (0.24, -1.0, -1.32), (0.26, -0.88, -1.16), "glock_poly")   # frame bump only
# slide stop lever (left)
m.box("slide_stop_lever", (-0.275, -0.64, -1.9), (-0.245, -0.57, -1.5), "steel_dark", group="slide_stop")
m.box("slide_stop_tab", (-0.29, -0.66, -1.62), (-0.275, -0.55, -1.5), "steel_dark", group="slide_stop")

# ---------------------------------------------------------------- trigger guard (square, Gen 1 hook)
m.box("guard_front", (-0.1, -1.38, -2.1), (0.1, -0.8, -2.0), P)
m.box("guard_bottom", (-0.1, -1.38, -2.1), (0.1, -1.3, -1.02), P)
m.box("guard_hook", (-0.1, -1.46, -2.08), (0.1, -1.38, -1.95), P)
m.box("guard_web", (-0.08, -1.3, -1.25), (0.08, -1.0, -1.08), P)
m.box("trigger_blade", (-0.05, -1.18, -1.74), (0.05, -0.84, -1.64), "glock_poly", group="trigger")
m.box("trigger_curl", (-0.05, -1.24, -1.7), (0.05, -1.16, -1.58), "glock_poly", group="trigger")
m.box("trigger_safety", (-0.015, -1.12, -1.77), (0.015, -0.9, -1.73), "steel_dark", group="trigger")

# ---------------------------------------------------------------- grip (raked)
m.box("grip_top", (-0.26, -1.05, -1.3), (0.26, -0.83, -0.3), P)
G("grip", (-0.27, -2.35, -1.3), (0.27, -0.95, -0.4), P)
G("grip_front", (-0.2, -2.28, -1.33), (0.2, -1.05, -1.3), "glock_poly", painter=checker)
G("grip_back", (-0.2, -2.28, -0.4), (0.2, -1.0, -0.37), "glock_poly", painter=checker)
for sx in (1, -1):
    a, b = sorted((sx * 0.27, sx * 0.29))
    G(f"grip_panel_{sx}", (a, -2.24, -1.25), (b, -1.05, -0.45), "glock_poly", painter=pebble)
    a2, b2 = sorted((sx * 0.25, sx * 0.29))
    G(f"grip_flare_{sx}", (a2, -2.35, -1.3), (b2, -2.27, -0.4), P)     # flared mag well lip
# magazine: body inside the grip, polymer base plate below it
G("mag_body", (-0.19, -2.35, -1.2), (0.19, -1.0, -0.5), "steel_dark", group="magazine")
G("mag_round", (-0.06, -1.0, -1.15), (0.06, -0.9, -0.75), "brass", group="magazine")
G("mag_base", (-0.24, -2.45, -1.3), (0.24, -2.35, -0.42), P, group="magazine")
G("mag_base_lip", (-0.2, -2.48, -1.25), (0.2, -2.45, -0.5), "rubber", group="magazine")

# ---------------------------------------------------------------- points (rest space)
m.point("grip", (0, -1.54, -0.54))
m.point("support", (-0.55, -1.75, -0.75))
m.point("sight_rear", (0, 0.13, -0.25))
m.point("sight_front", (0, 0.13, -3.21))
m.point("muzzle", (0, -0.25, -3.45))
m.point("mag_base", (-0.45, -2.6, -0.12))
m.point("slide_rear", (-0.32, -0.2, -0.35))

# Game scale: Steve's arm is 4 px (220 mm at 55 mm/px) thick, so a true-scale pistol vanishes inside the fist.
# The whole pistol is built at true scale above and enlarged here (about the local origin) before placement.
GAME_SCALE = 1.5


def _s(v):
    return tuple(c * GAME_SCALE for c in v)


for _c in m.cubes:
    _c.frm, _c.to, _c.origin = _s(_c.frm), _s(_c.to), _s(_c.origin)
for _g in m.groups.values():
    if _g.name != "viewmodel" and _g.parent is not None:
        _g.origin = _s(_g.origin)
for _k in list(m.points):
    m.points[_k] = _s(m.points[_k])

m.casing(_s((0.26, -0.1, -1.55)), direction=(1.0, 0.8, 0.15), length=0.5, radius=0.11)
# a pistol rides higher and closer than a long gun so it reads at the same screen size class
OFFSET = m.place_gun_at_hip(nudge=(-0.6, 1.2, 1.0))

m.muzzle_flash(size=1.4)
m.build_arms()

# Semi-auto, WM Delay_Between_Shots 4 ticks (5 shots/s). The slide (bone `bolt`) blows back 0.85 px (47 mm).
m.standard_animations(fire_interval=0.2, kick=0.35, climb=4.0, roll=1.0, casing=True, bolt="bolt", bolt_travel=0.85 * GAME_SCALE,
                      eye_relief=5.5, sprint_style="pistol")
for nm in ("shoot", "aiming_shoot"):
    a = m.anims[nm]
    a.key("trigger", 0.0, pos=(0, 0, 0.12))
    a.key("trigger", 0.1, pos=(0, 0, 0.12))
    a.key("trigger", 0.15, pos=(0, 0, 0))
    a.key("trigger", a.length, pos=(0, 0, 0))

P = m.points["mag_base"]
SLIDE = m.points["slide_rear"]
H_FETCH = (-6.0, -13.0, -5.0)   # off-screen down-left, where the new magazine comes from
GUN = "gun"
D = (0.0, -0.924, 0.383)         # down the raked grip (magazine travel direction)


def along(d):
    d *= GAME_SCALE
    return (D[0] * d, D[1] * d, D[2] * d)


# ---------------------------------------------------------------- reload (1.5 s = WM Reload_Duration 30 ticks)
def build_reload(length=1.5):
    a = m.anim("reload", length, "once")
    a.pole("right", (1.0, -0.2, 0.3))
    a.pole("left", (-1, -0.8, 0.2))
    TILT = (10, 18, -14)          # muzzle up, magwell turned toward the left hand
    TP = (-0.6, 1.6, -0.4)
    a.ease(GUN, 0.0, 0.2, rot0=(0, 0, 0), rot1=TILT, pos0=(0, 0, 0), pos1=TP)
    a.key(GUN, 1.02, rot=TILT, pos=TP)
    SEAT = (TILT[0] - 3, TILT[1], TILT[2] + 2)
    a.key(GUN, 1.06, rot=SEAT, pos=(TP[0], TP[1] - 0.25, TP[2] + 0.2))   # palm slap
    a.ease(GUN, 1.06, 1.4, rot0=SEAT, rot1=(0, 0, 0), pos0=(TP[0], TP[1] - 0.25, TP[2] + 0.2), pos1=(0, 0, 0))
    a.key(GUN, length, rot=(0, 0, 0), pos=(0, 0, 0))
    # mag release pressed at 0.18: the empty magazine drops free and falls out of view
    a.key("magazine", 0.0, pos=(0, 0, 0), scale=1)
    a.key("magazine", 0.18, pos=(0, 0, 0))
    a.ease("magazine", 0.18, 0.3, pos0=(0, 0, 0), pos1=along(1.6), curve="in")
    a.ease("magazine", 0.3, 0.45, pos0=along(1.6), pos1=(0.5, -14, 2), curve="in")
    a.key("magazine", 0.45, scale=1)
    a.key("magazine", 0.46, scale=0)
    a.key("magazine", 0.6, scale=0)
    a.key("magazine", 0.61, scale=1)
    # the new magazine appears in the left hand off-screen and goes in along the grip
    t = 0.61
    xf = m.bone_xf(m.gun, a, t, m.viewmodel)
    inv = gunlib.m_t(xf.r)
    hl = gunlib.m_vec(inv, gunlib.v_sub(H_FETCH, xf.t))
    fetch = gunlib.v_sub(hl, P)
    a.key("magazine", 0.6, pos=fetch)
    a.key("magazine", 0.61, pos=fetch)
    a.ease("magazine", 0.61, 0.88, pos0=fetch, pos1=along(1.4), curve="smooth")
    a.ease("magazine", 0.88, 1.02, pos0=along(1.4), pos1=(0, 0, 0), curve="in")
    a.key("magazine", length, pos=(0, 0, 0), scale=1)
    # left hand: off the grip, down to the pouch, back with the mag, slaps it home, back on the grip
    a.hand("left", 0.0, "support")
    a.hand("left", 0.12, "support")
    a.hand("left", 0.42, H_FETCH)
    a.hand("left", 0.61, ("bone", "magazine", P))
    a.hand("left", 1.02, ("bone", "magazine", P))
    a.hand("left", 1.08, ("bone", "magazine", P))
    a.hand("left", 1.4, "support")
    a.hand("left", length, "support")
    # slide stop flicked down at the end (sends the slide home on an empty reload)
    a.key("slide_stop", 0.0, rot=(0, 0, 0))
    a.key("slide_stop", 1.2, rot=(0, 0, 0))
    a.key("slide_stop", 1.25, rot=(-12, 0, 0))
    a.key("slide_stop", 1.32, rot=(0, 0, 0))
    a.key("bolt", 0.0, pos=(0, 0, 0))
    a.key("bolt", length, pos=(0, 0, 0))
    return a


build_reload()

# ---------------------------------------------------------------- inspect (3.0 s): turn it both ways
a = m.anim("inspect", 3.0, "once")
a.ease(GUN, 0.0, 0.5, rot0=(0, 0, 0), rot1=(-4, 0, 10), pos0=(0, 0, 0), pos1=(-1.2, 1.6, -0.6), curve="smooth")
a.ease(GUN, 0.5, 1.1, rot0=(-4, 0, 10), rot1=(-2, 35, 14), pos0=(-1.2, 1.6, -0.6), pos1=(-1.6, 1.6, -0.6))
a.key(GUN, 1.4, rot=(-2, 35, 14), pos=(-1.6, 1.6, -0.6))
a.ease(GUN, 1.4, 2.0, rot0=(-2, 35, 14), rot1=(-6, -30, -8), pos0=(-1.6, 1.6, -0.6), pos1=(-1.0, 1.6, -0.6))
a.key(GUN, 2.5, rot=(-6, -30, -8), pos=(-1.0, 1.6, -0.6))
a.ease(GUN, 2.5, 3.0, rot0=(-6, -30, -8), rot1=(0, 0, 0), pos0=(-1.0, 1.6, -0.6), pos1=(0, 0, 0))
# slide eased back a touch and released while turned (a press check, one-handed: the left hand stays put)
a.key("bolt", 0.0, pos=(0, 0, 0))
a.key("bolt", 1.5, pos=(0, 0, 0))
a.ease("bolt", 1.5, 1.65, pos0=(0, 0, 0), pos1=(0, 0, 0.5), curve="out")
a.key("bolt", 1.75, pos=(0, 0, 0.5))
a.ease("bolt", 1.75, 1.82, pos0=(0, 0, 0.5), pos1=(0, 0, 0), curve="in")
a.key("bolt", 3.0, pos=(0, 0, 0))

# reload with no magazine in the inventory (shared "pat the pouch" beat, see GunModel.reload_fail)
m.reload_fail(cant_rot=(10.0, -8.0, -16.0), cant_pos=(0.2, 1.2, 1.2))

m.write(pack_dir=gunlib.ROOT, item_name="glock17", item_definition=True)
