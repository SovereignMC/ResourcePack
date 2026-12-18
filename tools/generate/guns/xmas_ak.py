#!/usr/bin/env python3
"""Christmas AK ("xmas_ak", main pack): gingerbread furniture with icing, gumdrops, a peppermint
magazine and a bauble hanging from the gas block. Run: python3 tools/generate/guns/xmas_ak.py

Ported from the approved Blockbench design models/guns/xmas/xmas_ak.bbmodel (same gun-local space:
receiver top-rear at (0,0,0), +X right, +Y up, muzzle toward -Z; 1 px = 55 mm). Approved change: the
peppermint magazine is a normal-size AK 30-round magazine (4 curved segments, about 180 mm below the
receiver) instead of the design's long one. Writes into the main pack (Nations only gets that one) with its
own item definition assets/weapons/items/xmas_ak.json (item_model weapons:xmas_ak).
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunlib  # noqa: E402
import xmas_common as xc  # noqa: E402
from gunlib import GunModel, v_add  # noqa: E402

xc.register()
m = GunModel("xmas_ak", "Christmas AK")

MAT = {   # design material -> gunlib material
    "steel": "x_steel", "steel_dark": "x_steel_dark", "parkerized": "x_parkerized", "gold": "x_gold",
    "ginger": "x_ginger", "icing": "x_icing", "mint": "x_mint", "mintknob": "x_mint", "red": "x_red",
    "gumred": "x_gumred", "gumgreen": "x_gumgreen", "gumwhite": "x_gumwhite", "bauble": "x_bauble",
    "string": "x_string",
}


def M(name):
    return MAT[name]


def B(name, frm, to, mat, **kw):
    return m.box(name, frm, to, mat, **kw)


m.paint_material("x_ginger", xc.icing)
m.paint_material("x_mint", xc.peppermint(pitch=1.0))
m.paint_material("x_bauble", xc.bauble)
for gum in ("x_gumred", "x_gumgreen", "x_gumwhite"):
    m.paint_material(gum, xc.sugar)


# ---- selector
m.part("selector", (0.55, -1.27, -2.5))
B("selector_blade", (0.49, -1.35, -3.0), (0.56, -1.2, -1.9), M("steel"), group="selector")
B("selector_tab", (0.53, -1.55, -2.1), (0.68, -1.25, -1.8), M("steel"), group="selector")

# ---- trigger
m.part("trigger", (0.0, -1.7, -3.55))
B("trigger_blade", (-0.1, -2.125, -3.65), (0.1, -1.675, -3.45), M("steel"), group="trigger", rotation=(-22.5, 0.0, 0.0), origin=(0.0, -1.9, -3.55))

# ---- charging_handle
m.part("charging_handle", (0.6, -0.7, -3.0))
B("bolt_carrier", (0.54, -0.85, -3.8), (0.64, -0.55, -2.0), M("steel"), group="charging_handle")
B("handle_stalk", (0.64, -0.76, -3.2), (1.0, -0.62, -2.9), M("steel"), group="charging_handle")
B("handle_knob", (1.0, -0.95, -3.35), (1.3, -0.45, -2.75), M("mintknob"), group="charging_handle")

# ---- ornament
m.part("ornament", (-0.45, -0.14, -9.75))
B("orn_hook", (-0.5, -0.2, -9.82), (-0.28, -0.08, -9.68), M("gold"), group="ornament")
B("orn_string", (-0.47, -1.66, -9.77), (-0.43, -0.18, -9.73), M("string"), group="ornament")
B("orn_cap", (-0.56, -1.76, -9.86), (-0.34, -1.62, -9.64), M("gold"), group="ornament")
B("orn_ball", (-0.7, -2.25, -10.0), (-0.2, -1.75, -9.5), M("bauble"), group="ornament")
B("orn_ball_45", (-0.68, -2.21, -9.98), (-0.22, -1.79, -9.52), M("bauble"), group="ornament", rotation=(0.0, 45.0, 0.0), origin=(-0.45, -2.0, -9.75))
B("orn_ball_v", (-0.63, -2.31, -9.93), (-0.27, -1.69, -9.57), M("bauble"), group="ornament")
B("butt_plate", (-0.46, -3.2, 4.25), (0.46, -0.7, 4.4), M("icing"))
B("stock_a", (-0.42, -3.05, 2.75), (0.42, -0.75, 4.25), M("ginger"))
B("stock_b", (-0.4, -2.7, 1.35), (0.4, -0.6, 2.75), M("ginger"))
B("stock_c", (-0.38, -2.35, -0.1), (0.38, -0.45, 1.35), M("ginger"))
B("stock_swivel", (-0.05, -3.3, 3.3), (0.05, -3.05, 3.6), M("steel_dark"))
B("stock_swivel_ring", (-0.03, -3.55, 3.25), (0.03, -3.3, 3.65), M("steel"))
B("gumdrop_red_r", (0.39, -1.38, 1.97), (0.53, -1.12, 2.23), M("gumred"))
B("gumdrop_green_r", (0.41, -2.18, 3.27), (0.55, -1.92, 3.53), M("gumgreen"))
B("gumdrop_white_r", (0.37, -1.66, 0.69), (0.51, -1.44, 0.91), M("gumwhite"))
B("gumdrop_red_l", (-0.53, -1.38, 1.97), (-0.39, -1.12, 2.23), M("gumred"))
B("gumdrop_green_l", (-0.55, -2.18, 3.27), (-0.41, -1.92, 3.53), M("gumgreen"))
B("gumdrop_white_l", (-0.51, -1.66, 0.69), (-0.37, -1.44, 0.91), M("gumwhite"))
B("recv_body", (-0.5, -1.7, -5.8), (0.5, -0.35, 0.0), M("parkerized"))
B("recv_rear", (-0.52, -1.65, -0.55), (0.52, -0.4, 0.1), M("steel_dark"))
B("dust_cover", (-0.56, -0.4, -4.6), (0.56, 0.0, -0.3), M("parkerized"))
B("spring_cap", (-0.25, -0.3, -0.32), (0.25, -0.1, -0.1), M("steel_dark"))
B("cover_rib", (-0.09, -0.05, -4.4), (0.09, 0.07, -0.6), M("steel"))
B("cover_cross_rib0", (-0.5, -0.02, -1.35), (0.5, 0.05, -1.2), M("steel"))
B("cover_cross_rib1", (-0.5, -0.02, -2.15), (0.5, 0.05, -2.0), M("steel"))
B("cover_cross_rib2", (-0.5, -0.02, -2.95), (0.5, 0.05, -2.8), M("steel"))
B("trunnion", (-0.56, -1.75, -6.1), (0.56, -0.3, -5.5), M("steel_dark"))
B("magwell_side_r", (0.46, -2.0, -5.9), (0.54, -1.65, -4.1), M("steel_dark"))
B("magwell_side_l", (-0.54, -2.0, -5.9), (-0.46, -1.65, -4.1), M("steel_dark"))
B("port_panel", (0.5, -1.0, -4.4), (0.53, -0.45, -1.6), M("steel_dark"))
B("rivet_r0", (0.5, -0.98, -0.98), (0.58, -0.82, -0.82), M("gold"))
B("rivet_r1", (0.5, -1.58, -0.98), (0.58, -1.42, -0.82), M("gold"))
B("rivet_r2", (0.5, -0.98, -5.18), (0.58, -0.82, -5.02), M("gold"))
B("rivet_r3", (0.5, -1.58, -5.18), (0.58, -1.42, -5.02), M("gold"))
B("rivet_l0", (-0.58, -0.98, -0.98), (-0.5, -0.82, -0.82), M("gold"))
B("rivet_l1", (-0.58, -1.58, -0.98), (-0.5, -1.42, -0.82), M("gold"))
B("rivet_l2", (-0.58, -0.98, -5.18), (-0.5, -0.82, -5.02), M("gold"))
B("rivet_l3", (-0.58, -1.58, -5.18), (-0.5, -1.42, -5.02), M("gold"))
B("guard_bottom", (-0.2, -2.35, -4.15), (0.2, -2.2, -3.05), M("steel_dark"))
B("guard_front", (-0.17, -2.32, -4.2), (0.17, -1.65, -4.05), M("steel_dark"))
B("guard_rear", (-0.17, -2.32, -3.15), (0.17, -1.65, -3.0), M("steel_dark"))
B("grip", (-0.45, -3.7, -2.725), (0.45, -1.7, -1.575), M("ginger"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -2.7, -2.15))
B("grip_cap", (-0.5, -3.79, -2.36), (0.5, -3.61, -1.14), M("icing"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -3.7, -1.75))
B("upper_hg", (-0.46, -0.8, -8.85), (0.46, -0.05, -5.9), M("ginger"))
B("lower_hg", (-0.55, -1.9, -8.8), (0.55, -0.72, -6.1), M("ginger"))
B("hg_gumdrop_red_r", (0.53, -1.43, -7.03), (0.67, -1.17, -6.77), M("gumred"))
B("hg_gumdrop_green_r", (0.53, -1.43, -8.23), (0.67, -1.17, -7.97), M("gumgreen"))
B("hg_gumdrop_red_l", (-0.67, -1.43, -7.03), (-0.53, -1.17, -6.77), M("gumred"))
B("hg_gumdrop_green_l", (-0.67, -1.43, -8.23), (-0.53, -1.17, -7.97), M("gumgreen"))
B("hg_ring", (-0.6, -1.95, -9.1), (0.6, 0.03, -8.75), M("steel_dark"))
B("gas_block", (-0.4, -1.4, -10.0), (0.4, -0.25, -9.15), M("steel_dark"))
B("gas_swivel", (-0.05, -1.7, -9.85), (0.05, -1.4, -9.55), M("steel"))
B("cleaning_rod", (-0.07, -1.38, -10.5), (0.07, -1.25, -9.9), M("steel"))
B("barrel_a", (-0.28, -1.23, -11.05), (0.28, -0.67, -8.6), M("steel"))
B("barrel_b", (-0.3024, -1.2524, -11.01), (0.3024, -0.6476, -8.64), M("steel"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.95, 4.4))
B("muzzle_nut_a", (-0.37, -1.32, -10.8), (0.37, -0.58, -10.6), M("steel_dark"))
B("muzzle_nut_b", (-0.3996, -1.3496, -10.76), (0.3996, -0.5504, -10.64), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.95, 4.4))
B("brake_a", (-0.33, -1.28, -11.25), (0.33, -0.62, -10.75), M("parkerized"))
B("brake_b", (-0.3564, -1.3064, -11.21), (0.3564, -0.5936, -10.79), M("parkerized"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.95, 4.4))
B("brake_low", (-0.3, -1.34, -11.6), (0.3, -0.95, -11.2), M("parkerized"))
B("brake_up", (-0.22, -0.95, -11.45), (0.22, -0.66, -11.2), M("parkerized"))
B("brake_slant", (-0.25, -0.88, -11.7), (0.25, -0.68, -11.2), M("steel_dark"), rotation=(22.5, 0.0, 0.0), origin=(0.0, -0.78, -11.45))
B("fs_base", (-0.3, -0.3, -10.1), (0.3, 0.02, -9.4), M("steel_dark"))
B("fs_post", (-0.08, 0.02, -9.9), (0.08, 0.4, -9.7), M("steel_dark"))
B("fs_ear_r", (0.21, 0.02, -10.0), (0.28, 0.32, -9.6), M("steel_dark"))
B("fs_ear_l", (-0.28, 0.02, -10.0), (-0.21, 0.32, -9.6), M("steel_dark"))
B("rs_base", (-0.47, -0.45, -5.9), (0.47, 0.15, -4.7), M("steel"))
B("rs_leaf", (-0.3, 0.15, -5.55), (0.3, 0.3, -4.1), M("steel_dark"))
B("rs_ear_r", (0.12, 0.3, -4.5), (0.28, 0.5, -4.1), M("steel_dark"))
B("rs_ear_l", (-0.28, 0.3, -4.5), (-0.12, 0.5, -4.1), M("steel_dark"))
B("rs_slider", (-0.35, 0.12, -5.4), (0.35, 0.34, -5.1), M("steel"))

# ---- magazine (curved peppermint, normal AK-47 30-round size): 4 stepped segments curving forward,
# same cross-section as ak47.py's magazine, red base plate
m.part("magazine", (0.0, -1.7, -5.7))
MAG_Z = (-5.0, -5.2, -5.55, -6.05)          # segment centres (z), curving toward the muzzle
for k, zc in enumerate(MAG_Z):
    yt = -1.65 - 0.8 * k
    hw = 0.40 if k % 2 == 0 else 0.42
    B(f"mag_seg{k}", (-hw, yt - 0.85, zc - 0.72), (hw, yt, zc + 0.72), M("mint"), group="magazine")
B("mag_base", (-0.47, -5.05, -6.85), (0.47, -4.87, -5.25), M("red"), group="magazine")
B("mag_lug_rear", (-0.2, -1.85, -4.3), (0.2, -1.55, -4.15), M("steel_dark"), group="magazine")
B("mag_lug_front", (-0.2, -1.85, -5.9), (0.2, -1.55, -5.7), M("steel_dark"), group="magazine")

# ---------------------------------------------------------------- points + placement
m.point("grip", (0.0, -2.7, -2.15))
m.point("support", (0.0, -1.55, -7.0))
m.point("sight_rear", (0.0, 0.4, -4.3))
m.point("sight_front", (0.0, 0.4, -9.8))
m.point("muzzle", (0.0, -0.95, -11.6))

m.casing((0.58, -0.6, -3.0))   # ejection port, right side of the receiver (local build space)
OFF = m.place_gun_at_hip()
m.muzzle_flash()
m.build_arms()


def P(p):
    return v_add(p, OFF)


# full auto ~12 rounds/s (WM fire interval ~0.083 s); the baked shoot is 0.1 s (2 ticks)
m.standard_animations(fire_interval=0.1, kick=0.6, climb=2.2, roll=0.9, casing=True, bolt="charging_handle",
                      bolt_travel=1.8, eye_relief=5.0)

MAG_PT = P((0.0, -3.6, -5.6))
HANDLE_PT = P((1.15, -0.7, -3.05))
Z3 = (0.0, 0.0, 0.0)


def swing(a, t0, t1, amp=(14.0, 0.0, -9.0), period=0.45):
    """Damped pendulum of the bauble about its hook from t0 to t1 (exactly at rest at t1)."""
    n = max(2, int(round((t1 - t0) / 0.05)))
    for i in range(n + 1):
        t = t0 + (t1 - t0) * i / n
        u = i / n
        k = math.exp(-2.5 * u) * (1 - u) * math.sin(2 * math.pi * (t - t0) / period)
        a.key("ornament", t, rot=(amp[0] * k, amp[1] * k, amp[2] * k))


def reload_seq(a):
    """Rock-in AK reload, 1.55 s: cant, left hand rocks the mag out, fetches a new one, hooks it in at
    the front and rocks it back."""
    cant_r, cant_p = (10.0, 36.0, -6.0), (1.2, 3.0, -1.2)
    a.ease("gun", 0.0, 0.22, rot0=Z3, rot1=cant_r, pos0=Z3, pos1=cant_p)
    a.key("gun", 1.12, rot=cant_r, pos=cant_p)
    a.key("gun", 1.2, rot=cant_r, pos=(cant_p[0], cant_p[1] - 0.4, cant_p[2]))
    a.key("gun", 1.26, rot=cant_r, pos=cant_p)
    a.ease("gun", 1.26, 1.55, rot0=cant_r, rot1=Z3, pos0=cant_p, pos1=Z3)

    a.key("magazine", 0.0, rot=Z3, pos=Z3)
    a.ease("magazine", 0.24, 0.36, rot0=Z3, rot1=(26, 0, 0), pos0=Z3, pos1=Z3)
    a.ease("magazine", 0.36, 0.56, rot0=(26, 0, 0), rot1=(40, 0, 12), pos0=Z3, pos1=(-7, -9, 0.8), curve="in")
    a.key("magazine", 0.0, scale=1.0)
    a.key("magazine", 0.56, scale=1.0)
    a.key("magazine", 0.57, scale=0.0)
    a.key("magazine", 0.74, scale=0.0)
    a.key("magazine", 0.75, scale=1.0)
    a.ease("magazine", 0.75, 1.05, rot0=(40, 0, 12), rot1=(26, 0, 0), pos0=(-7, -9, 0.8), pos1=(0, -0.4, 0), curve="out")
    a.ease("magazine", 1.05, 1.2, rot0=(26, 0, 0), rot1=Z3, pos0=(0, -0.4, 0), pos1=Z3)
    a.key("magazine", 1.55, rot=Z3, pos=Z3, scale=1.0)

    a.hand("left", 0.0, "support")
    a.hand("left", 0.22, ("bone", "magazine", MAG_PT))
    a.hand("left", 1.24, ("bone", "magazine", MAG_PT))
    a.hand("left", 1.55, "support")
    swing(a, 0.0, 1.0, amp=(10.0, 0.0, 12.0), period=0.5)
    swing(a, 1.0, 1.55, amp=(8.0, 0.0, -6.0), period=0.35)


def cycle_seq(a, t0, length=0.5):
    """Charging handle pulled and released by the right hand (`length` s, 0.45-0.5)."""
    k = length / 0.5
    a.hand("right", t0, "grip")
    a.hand("right", t0 + 0.1 * k, ("bone", "charging_handle", HANDLE_PT))
    a.hand("right", t0 + 0.34 * k, ("bone", "charging_handle", HANDLE_PT))
    a.hand("right", t0 + 0.5 * k, "grip")
    a.key("charging_handle", t0, pos=Z3)
    a.key("charging_handle", t0 + 0.1 * k, pos=Z3)
    a.ease("charging_handle", t0 + 0.1 * k, t0 + 0.24 * k, pos0=Z3, pos1=(0, 0, 1.8), curve="smooth")
    a.key("charging_handle", t0 + 0.27 * k, pos=(0, 0, 1.8))
    a.ease("charging_handle", t0 + 0.27 * k, t0 + 0.34 * k, pos0=(0, 0, 1.8), pos1=Z3, curve="in")
    a.key("charging_handle", t0 + 0.5 * k, pos=Z3)
    # little gun jolt when the carrier slams home
    a.key("gun", t0, pos=Z3)
    a.key("gun", t0 + 0.34 * k, pos=Z3)
    a.key("gun", t0 + 0.38 * k, pos=(0, 0.05, 0.15))
    a.key("gun", t0 + 0.46 * k, pos=Z3)
    a.key("gun", t0 + 0.5 * k, pos=Z3)


a = m.anim("reload", 1.55, "once")
reload_seq(a)

# baked into the "reload" slot (RELOAD_TICKS 40 = 2.0 s, the same length: real time)
a = m.anim("reload_empty", 2.0, "once")
reload_seq(a)
cycle_seq(a, 1.55, 0.45)
swing(a, 1.85, 2.0, amp=(5.0, 0.0, 3.0), period=0.15)

a = m.anim("firearm", 0.5, "once")
cycle_seq(a, 0.0, 0.5)
swing(a, 0.35, 0.5, amp=(6.0, 0.0, 3.0), period=0.15)

# inspect: show the right side (selector, charging handle), the top, the bauble side, then back
a = m.anim("inspect", 3.0, "once")
poses = [
    (0.0, (0, 0, 0), (0, 0, 0)),
    (0.55, (6, -32, 8), (-1.8, 1.0, 0.6)),
    (1.3, (6, -40, 6), (-2.0, 1.2, 0.8)),
    (1.95, (4, 38, -8), (1.0, 1.6, -1.5)),
    (2.4, (4, 34, -6), (1.0, 1.5, -1.5)),
    (3.0, (0, 0, 0), (0, 0, 0)),
]
for (t0, r0, p0), (t1, r1, p1) in zip(poses, poses[1:]):
    a.ease("gun", t0, t1, rot0=r0, rot1=r1, pos0=p0, pos1=p1)
a.key("charging_handle", 0.0, pos=Z3)
a.key("charging_handle", 0.7, pos=Z3)
a.ease("charging_handle", 0.7, 0.92, pos0=Z3, pos1=(0, 0, 1.8), curve="out")
a.key("charging_handle", 1.02, pos=(0, 0, 1.8))
a.ease("charging_handle", 1.02, 1.12, pos0=(0, 0, 1.8), pos1=Z3, curve="in")
a.key("charging_handle", 3.0, pos=Z3)
a.key("selector", 0.0, rot=Z3)
a.key("selector", 1.35, rot=Z3)
a.ease("selector", 1.35, 1.5, rot0=Z3, rot1=(40, 0, 0), curve="out")
a.ease("selector", 1.7, 1.85, rot0=(40, 0, 0), rot1=Z3, curve="smooth")
a.key("selector", 3.0, rot=Z3)
a.key("trigger", 0.0, rot=Z3)
a.key("trigger", 2.45, rot=Z3)
a.ease("trigger", 2.45, 2.55, rot0=Z3, rot1=(-18, 0, 0))
a.ease("trigger", 2.6, 2.7, rot0=(-18, 0, 0), rot1=Z3)
a.key("trigger", 3.0, rot=Z3)
swing(a, 0.0, 1.3, amp=(8.0, 0.0, 16.0), period=0.6)
swing(a, 1.3, 2.4, amp=(10.0, 0.0, -18.0), period=0.55)
swing(a, 2.4, 3.0, amp=(9.0, 0.0, 10.0), period=0.4)

# trigger squeeze + bauble twitch on every shot
for nm, k in (("shoot", 1.0), ("aiming_shoot", 0.5)):
    s = m.anims[nm]
    s.key("trigger", 0.0, rot=(-15, 0, 0))
    s.key("trigger", s.length, rot=(-15, 0, 0))
    s.key("ornament", 0.0, rot=(5.0 * k, 0.0, -3.0 * k))
    s.key("ornament", 0.05, rot=(9.0 * k, 0.0, -5.0 * k))
    s.key("ornament", s.length, rot=Z3)

# bauble swings with the sprint bob (seamless loop) and settles after equip
sp = m.anims["sprint"]
for i in range(15):
    t = i * 0.05
    ph = 2 * math.pi * t / sp.length
    sp.key("ornament", t, rot=(12.0 * math.sin(2 * ph), 0.0, 9.0 * math.sin(ph)))
swing(m.anims["equip"], 0.0, 0.5, amp=(-12.0, 0.0, 8.0), period=0.3)

# reload with no magazine in the inventory (shared "pat the pouch" beat, see GunModel.reload_fail)
m.reload_fail(cant_rot=(10.0, 36.0, -6.0), cant_pos=(1.2, 3.0, -1.2))

m.write(pack_dir=gunlib.ROOT, item_name="xmas_ak", item_definition=True)
