#!/usr/bin/env python3
"""Christmas LMG ("xmas_lmg", main pack): belt-fed machine gun in green furniture with a gift-wrapped
ammo box, perforated shroud, holly on the shroud and a scroll on the stock.
Run: python3 tools/generate/guns/xmas_lmg.py

Ported from the approved Blockbench design models/guns/xmas/xmas_lmg.bbmodel (same gun-local space:
receiver top-rear at (0,0,0), +X right, +Y up, muzzle toward -Z; 1 px = 55 mm). Approved change: the feed
cover hinges at its front edge like a real belt-fed gun. Writes into the main pack (Nations only gets that one)
with its own item definition assets/weapons/items/xmas_lmg.json (item_model weapons:xmas_lmg).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunlib  # noqa: E402
import xmas_common as xc  # noqa: E402
from gunlib import GunModel, v_add  # noqa: E402

xc.register()
m = GunModel("xmas_lmg", "Christmas LMG")

MAT = {   # design material -> gunlib material
    "gunmetal": "x_gunmetal", "steel": "x_steel", "steel_dark": "x_steel_dark", "gold": "x_gold",
    "polymer": "x_polymer", "polymerdark": "x_polymer_dark", "red": "x_red", "parchment": "x_parchment",
    "shroud": "x_shroud", "holly": "x_holly", "berry": "x_berry", "present": "x_present",
    "ribbon": "x_ribbon_green", "brass": "x_brass", "copper": "x_copper",
}


def M(name):
    return MAT[name]


def B(name, frm, to, mat, **kw):
    return m.box(name, frm, to, mat, **kw)


m.paint_material("x_shroud", xc.shroud_slots(z_pitch=0.7, z_len=0.3))
m.paint_material("x_present", xc.present_dots)
m.paint_material("x_ribbon_green", xc.ribbon_edge)


# ---- feed_cover
# hinged at its FRONT edge (approved change): the rear lifts with a negative X rotation
m.part("feed_cover", (0.0, -0.04, -4.45))
B("cover", (-0.56, -0.45, -4.4), (0.56, -0.02, -0.6), M("gunmetal"), group="feed_cover")
B("cover_rib", (-0.2, -0.05, -4.2), (0.2, 0.05, -0.8), M("steel_dark"), group="feed_cover")
B("cover_latch", (-0.3, -0.3, -0.68), (0.3, 0.12, -0.5), M("gold"), group="feed_cover")
B("cover_front_lip", (-0.5, -0.3, -4.52), (0.5, -0.06, -4.38), M("steel_dark"), group="feed_cover")

# ---- charging_handle
m.part("charging_handle", (0.62, -0.95, -3.8))
B("ch_stalk", (0.6, -1.02, -3.95), (1.0, -0.88, -3.65), M("steel"), group="charging_handle")
B("ch_knob", (1.0, -1.15, -4.05), (1.25, -0.75, -3.55), M("red"), group="charging_handle")

# ---- trigger
m.part("trigger", (0.0, -1.65, -0.1))
B("trigger_blade", (-0.07, -2.225, -0.2), (0.07, -1.675, -0.04), M("steel"), group="trigger", rotation=(-22.5, 0.0, 0.0), origin=(0.0, -1.95, -0.12))

# ---- magazine
m.part("magazine", (-0.9, -1.55, -3.0))
B("present_box", (-1.9, -3.8, -4.4), (0.1, -1.55, -1.6), M("present"), group="magazine")
B("ribbon_ring_z", (-1.94, -3.85, -3.93), (0.14, -1.5, -3.57), M("ribbon"), group="magazine")
B("ribbon_ring_x", (-1.48, -3.9, -4.44), (-1.12, -1.45, -1.56), M("ribbon"), group="magazine")
B("bow_knot", (-1.45, -1.43, -3.9), (-1.15, -1.17, -3.6), M("ribbon"), group="magazine")
B("bow_loop_f", (-1.47, -1.31, -4.36), (-1.13, -1.05, -3.86), M("ribbon"), group="magazine", rotation=(22.5, 0.0, 0.0), origin=(-1.3, -1.18, -4.11))
B("bow_loop_b", (-1.47, -1.31, -3.64), (-1.13, -1.05, -3.14), M("ribbon"), group="magazine", rotation=(-22.5, 0.0, 0.0), origin=(-1.3, -1.18, -3.39))
B("bow_tail", (-1.275, -1.455, -3.98), (-0.825, -1.405, -3.82), M("ribbon"), group="magazine", rotation=(0.0, 22.5, 0.0), origin=(-1.05, -1.43, -3.9))
# belt of rounds leaving the box toward the left feed port (own bone: laid in during the reload)
m.part("belt", (-1.0, -1.55, -2.9), parent="magazine")
B("round_case_0", (-1.12, -1.54, -3.25), (-0.88, -1.3, -2.45), M("brass"), group="belt")
B("round_tip_0", (-1.085, -1.505, -3.56), (-0.915, -1.335, -3.24), M("copper"), group="belt")
B("round_case_1", (-1.02, -1.3, -3.22), (-0.78, -1.06, -2.48), M("brass"), group="belt")
B("round_tip_1", (-0.985, -1.265, -3.56), (-0.815, -1.095, -3.24), M("copper"), group="belt")
B("round_case_2", (-0.92, -1.08, -3.25), (-0.68, -0.84, -2.45), M("brass"), group="belt")
B("round_tip_2", (-0.885, -1.045, -3.56), (-0.715, -0.875, -3.24), M("copper"), group="belt")
B("round_case_3", (-0.88, -0.88, -3.22), (-0.64, -0.64, -2.48), M("brass"), group="belt")
B("round_tip_3", (-0.845, -0.845, -3.56), (-0.675, -0.675, -3.24), M("copper"), group="belt")
B("belt_link_a", (-1.01, -1.575, -2.65), (-0.71, -0.625, -2.55), M("steel_dark"), group="belt", rotation=(0.0, 0.0, -22.5), origin=(-0.86, -1.1, -2.6))
B("belt_link_b", (-1.01, -1.575, -3.1), (-0.71, -0.625, -3.0), M("steel_dark"), group="belt", rotation=(0.0, 0.0, -22.5), origin=(-0.86, -1.1, -3.05))
B("recv_body", (-0.6, -1.6, -5.6), (0.6, -0.42, 0.0), M("gunmetal"))
B("recv_rear_top", (-0.5, -0.5, -0.62), (0.5, -0.1, -0.06), M("gunmetal"))
B("trunnion", (-0.66, -1.5, -6.05), (0.66, -0.2, -5.45), M("steel_dark"))
B("feed_port", (-0.65, -1.05, -3.4), (-0.58, -0.5, -2.2), M("steel_dark"))
B("ch_slot", (0.58, -1.06, -5.2), (0.65, -0.84, -2.4), M("steel_dark"))
B("rivet_r0", (0.58, -1.42, -1.07), (0.66, -1.28, -0.93), M("steel"))
B("rivet_l0", (-0.66, -1.42, -1.07), (-0.58, -1.28, -0.93), M("steel"))
B("rivet_r1", (0.58, -1.42, -4.87), (0.66, -1.28, -4.73), M("steel"))
B("rivet_l1", (-0.66, -1.42, -4.87), (-0.58, -1.28, -4.73), M("steel"))
B("rivet_r2", (0.58, -0.72, -1.07), (0.66, -0.58, -0.93), M("steel"))
B("rivet_l2", (-0.66, -0.72, -1.07), (-0.58, -0.58, -0.93), M("steel"))
B("rivet_r3", (0.58, -0.72, -4.87), (0.66, -0.58, -4.73), M("steel"))
B("rivet_l3", (-0.66, -0.72, -4.87), (-0.58, -0.58, -4.73), M("steel"))
B("rs_base", (-0.32, -0.12, -0.5), (0.32, 0.15, -0.08), M("steel_dark"))
B("rs_ear_r", (0.12, 0.15, -0.45), (0.28, 0.72, -0.25), M("steel_dark"))
B("rs_ear_l", (-0.28, 0.15, -0.45), (-0.12, 0.72, -0.25), M("steel_dark"))
B("rs_bottom", (-0.13, 0.15, -0.42), (0.13, 0.38, -0.28), M("steel"))
B("rs_top", (-0.13, 0.62, -0.42), (0.13, 0.7, -0.28), M("steel"))
B("stock_a", (-0.45, -1.5, -0.05), (0.45, -0.35, 1.8), M("polymer"))
B("stock_b", (-0.48, -2.0, 1.8), (0.48, -0.3, 3.4), M("polymer"))
B("stock_c", (-0.48, -2.5, 3.4), (0.48, -0.25, 4.3), M("polymer"))
B("butt_pad", (-0.5, -2.62, 4.3), (0.5, -0.13, 4.6), M("red"))
B("cheek_riser", (-0.36, -0.32, 2.0), (0.36, -0.12, 3.9), M("polymerdark"))
B("stock_strap", (-0.52, -2.1, 3.45), (0.52, -1.9, 3.6), M("gold"))
B("scroll_sheet_r", (0.49, -1.62, 2.0), (0.53, -0.62, 3.2), M("parchment"))
B("scroll_roll_a_r", (0.45, -1.7, 1.89), (0.65, -0.54, 2.05), M("parchment"))
B("scroll_roll_b_r", (0.45, -1.7, 3.15), (0.65, -0.54, 3.31), M("parchment"))
B("scroll_sheet_l", (-0.53, -1.62, 2.0), (-0.49, -0.62, 3.2), M("parchment"))
B("scroll_roll_a_l", (-0.65, -1.7, 1.89), (-0.45, -0.54, 2.05), M("parchment"))
B("scroll_roll_b_l", (-0.65, -1.7, 3.15), (-0.45, -0.54, 3.31), M("parchment"))
B("grip", (-0.4, -3.4, 0.5), (0.4, -1.5, 1.5), M("polymer"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -2.45, 1.0))
B("grip_cap", (-0.43, -3.46, 0.81), (0.43, -3.28, 1.93), M("red"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -3.37, 1.37))
B("guard_bottom", (-0.18, -2.38, -0.65), (0.18, -2.22, 0.5), M("steel_dark"))
B("guard_front", (-0.15, -2.34, -0.75), (0.15, -1.55, -0.6), M("steel_dark"))
B("handguard", (-0.58, -1.55, -9.2), (0.58, -1.05, -5.85), M("polymer"))
B("hg_groove_r0", (0.58, -1.45, -6.5), (0.62, -1.15, -6.3), M("polymerdark"))
B("hg_groove_l0", (-0.62, -1.45, -6.5), (-0.58, -1.15, -6.3), M("polymerdark"))
B("hg_groove_r1", (0.58, -1.45, -7.2), (0.62, -1.15, -7.0), M("polymerdark"))
B("hg_groove_l1", (-0.62, -1.45, -7.2), (-0.58, -1.15, -7.0), M("polymerdark"))
B("hg_groove_r2", (0.58, -1.45, -7.9), (0.62, -1.15, -7.7), M("polymerdark"))
B("hg_groove_l2", (-0.62, -1.45, -7.9), (-0.58, -1.15, -7.7), M("polymerdark"))
B("hg_groove_r3", (0.58, -1.45, -8.6), (0.62, -1.15, -8.4), M("polymerdark"))
B("hg_groove_l3", (-0.62, -1.45, -8.6), (-0.58, -1.15, -8.4), M("polymerdark"))
B("shroud_h", (-0.62, -0.9568, -10.4), (0.62, -0.4432, -5.9), M("shroud"))
B("shroud_v", (-0.2568, -1.32, -10.32), (0.2568, -0.08, -5.98), M("shroud"))
B("shroud_d1", (-0.62, -0.9568, -10.36), (0.62, -0.4432, -5.94), M("shroud"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("shroud_d2", (-0.2568, -1.32, -10.28), (0.2568, -0.08, -6.02), M("shroud"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("shroud_cap_h", (-0.68, -0.9817, -10.65), (0.68, -0.4183, -10.3), M("gold"))
B("shroud_cap_v", (-0.2817, -1.38, -10.57), (0.2817, -0.02, -10.38), M("gold"))
B("shroud_cap_d1", (-0.68, -0.9817, -10.61), (0.68, -0.4183, -10.34), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("shroud_cap_d2", (-0.2817, -1.38, -10.53), (0.2817, -0.02, -10.42), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("barrel_a", (-0.33, -1.03, -13.65), (0.33, -0.37, -10.5), M("steel"))
B("barrel_b", (-0.3564, -1.0564, -13.61), (0.3564, -0.3436, -10.54), M("steel"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("flash_hider_h", (-0.4, -0.8657, -14.6), (0.4, -0.5343, -13.6), M("steel_dark"))
B("flash_hider_v", (-0.1657, -1.1, -14.52), (0.1657, -0.3, -13.68), M("steel_dark"))
B("flash_hider_d1", (-0.4, -0.8657, -14.56), (0.4, -0.5343, -13.64), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("flash_hider_d2", (-0.1657, -1.1, -14.48), (0.1657, -0.3, -13.72), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("hider_band_h", (-0.47, -0.8947, -13.9), (0.47, -0.5053, -13.4), M("gold"))
B("hider_band_v", (-0.1947, -1.17, -13.82), (0.1947, -0.23, -13.48), M("gold"))
B("hider_band_d1", (-0.47, -0.8947, -13.86), (0.47, -0.5053, -13.44), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("hider_band_d2", (-0.1947, -1.17, -13.78), (0.1947, -0.23, -13.52), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.7, 0.0))
B("gas_block", (-0.4, -1.6, -11.4), (0.4, -0.92, -10.25), M("steel_dark"))
B("fs_base", (-0.42, -1.1, -12.95), (0.42, -0.3, -12.4), M("steel_dark"))
B("fs_tower", (-0.2, -0.32, -12.85), (0.2, 0.05, -12.5), M("steel_dark"))
B("fs_post", (-0.06, 0.05, -12.75), (0.06, 0.5, -12.61), M("steel_dark"))
B("fs_ear_r", (0.25, -0.32, -12.9), (0.36, 0.42, -12.45), M("steel_dark"))
B("fs_ear_l", (-0.36, -0.32, -12.9), (-0.25, 0.42, -12.45), M("steel_dark"))
B("bipod_mount", (-0.47, -1.78, -11.3), (0.47, -1.55, -10.6), M("steel_dark"))
B("bipod_leg_r", (0.16, -1.9, -10.95), (0.32, -1.74, -7.6), M("steel"))
B("bipod_leg_l", (-0.32, -1.9, -10.95), (-0.16, -1.74, -7.6), M("steel"))
B("bipod_foot_r", (0.12, -2.0, -7.78), (0.4, -1.8, -7.42), M("steel_dark"))
B("bipod_foot_l", (-0.4, -2.0, -7.78), (-0.12, -1.8, -7.42), M("steel_dark"))
B("bipod_tie", (-0.3, -1.88, -9.0), (0.3, -1.76, -8.8), M("gold"))
B("handle_base", (-0.55, -0.3, -8.35), (-0.18, 0.0, -7.35), M("steel_dark"))
B("handle_arm_front", (-0.8, -0.27, -8.26), (-0.6, 0.63, -8.04), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(-0.7, 0.18, -8.15))
B("handle_arm_rear", (-0.8, -0.27, -7.66), (-0.6, 0.63, -7.44), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(-0.7, 0.18, -7.55))
B("handle_grip", (-1.19, 0.37, -8.5), (-0.89, 0.67, -7.2), M("polymer"))
B("holly_leaf_a0", (0.04, -0.09, -6.8), (0.26, 0.0, -6.2), M("holly"), rotation=(0.0, 45.0, 0.0), origin=(0.15, -0.045, -6.5))
B("holly_leaf_b0", (-0.26, -0.12, -6.8), (-0.04, 0.05, -6.2), M("holly"), rotation=(0.0, -45.0, 0.0), origin=(-0.15, -0.035, -6.5))
B("holly_leaf_c0", (-0.11, -0.16, -7.3), (0.11, -0.04, -6.7), M("holly"))
B("berry_a0", (-0.025, -0.045, -6.765), (0.145, 0.125, -6.595), M("berry"))
B("berry_b0", (-0.165, -0.045, -6.695), (-0.015, 0.105, -6.545), M("berry"))
B("berry_c0", (-0.08, -0.02, -6.61), (0.08, 0.14, -6.45), M("berry"))
B("holly_leaf_a1", (0.04, -0.09, -9.7), (0.26, 0.0, -9.1), M("holly"), rotation=(0.0, 45.0, 0.0), origin=(0.15, -0.045, -9.4))
B("holly_leaf_b1", (-0.26, -0.12, -9.7), (-0.04, 0.05, -9.1), M("holly"), rotation=(0.0, -45.0, 0.0), origin=(-0.15, -0.035, -9.4))
B("holly_leaf_c1", (-0.11, -0.16, -10.2), (0.11, -0.04, -9.6), M("holly"))
B("berry_a1", (-0.025, -0.045, -9.665), (0.145, 0.125, -9.495), M("berry"))
B("berry_b1", (-0.165, -0.045, -9.595), (-0.015, 0.105, -9.445), M("berry"))
B("berry_c1", (-0.08, -0.02, -9.51), (0.08, 0.14, -9.35), M("berry"))

for c in m.cubes:
    if c.name.startswith("scroll_sheet"):
        c.painter = xc.scroll_ink

# ---------------------------------------------------------------- points + placement
m.point("grip", (0.0, -2.45, 1.0))
m.point("support", (0.0, -1.6, -7.2))
m.point("sight_rear", (0.0, 0.5, -0.35))
m.point("sight_front", (0.0, 0.5, -12.68))
m.point("muzzle", (0.0, -0.7, -14.6))

m.casing((0.62, -1.3, -2.8), direction=(0.8, -0.45, 0.3))   # right side, ejected down and out
OFF = m.place_gun_at_hip()
m.muzzle_flash(size=2.6)
m.build_arms()


def P(p):
    return v_add(p, OFF)


# full auto ~15 rounds/s; heavier gun: more kick at the hip, less in ADS
m.standard_animations(fire_interval=0.1, kick=0.75, climb=2.6, roll=1.1, casing=True, bolt=None,
                      eye_relief=5.0, ads_kick_scale=0.35)

Z3 = (0.0, 0.0, 0.0)
COVER_PT = P((0.0, 0.12, -2.4))          # middle of the feed cover (lifted / pressed there), carried by feed_cover
BOX_PT = P((-1.95, -2.7, -3.0))          # left face of the present box, carried by magazine
BELT_PT = P((-0.85, -1.0, -2.9))         # top round of the belt, carried by belt
HANDLE_PT = P((1.15, -0.95, -3.8))       # charging handle knob, carried by charging_handle
OPEN = (-65.0, 0.0, 0.0)                 # feed cover open (rear up, front hinge)
BELT_OUT = (0.0, 0.0, 40.0)              # fresh belt hanging out of the new box
PULL = (0.0, 0.0, 1.6)
CH_R, CH_P = (2.0, -6.0, 10.0), (0.2, 0.6, 2.4)   # gun pose while the right hand works the handle


def charge(a, t0, gun_from=None, gun_from_p=None, length=0.6):
    """Right hand pulls the charging handle and lets it fly (`length` s); the gun comes in toward the
    camera and rolls a little so the hand reaches the handle, then returns to rest at t0 + length."""
    k = length / 0.6
    r0, p0 = gun_from or Z3, gun_from_p or Z3
    a.ease("gun", t0, t0 + 0.15 * k, rot0=r0, rot1=CH_R, pos0=p0, pos1=CH_P)
    a.key("gun", t0 + 0.36 * k, rot=CH_R, pos=CH_P)
    a.key("gun", t0 + 0.4 * k, rot=CH_R, pos=(CH_P[0], CH_P[1] + 0.06, CH_P[2] + 0.2))   # bolt slams home
    a.ease("gun", t0 + 0.44 * k, t0 + 0.6 * k, rot0=CH_R, rot1=Z3, pos0=CH_P, pos1=Z3)
    a.hand("right", t0, "grip")
    a.hand("right", t0 + 0.14 * k, ("bone", "charging_handle", HANDLE_PT))
    a.hand("right", t0 + 0.38 * k, ("bone", "charging_handle", HANDLE_PT))
    a.hand("right", t0 + 0.56 * k, "grip")
    a.key("charging_handle", t0, pos=Z3)
    a.key("charging_handle", t0 + 0.16 * k, pos=Z3)
    a.ease("charging_handle", t0 + 0.16 * k, t0 + 0.3 * k, pos0=Z3, pos1=PULL, curve="smooth")
    a.key("charging_handle", t0 + 0.34 * k, pos=PULL)
    a.ease("charging_handle", t0 + 0.34 * k, t0 + 0.4 * k, pos0=PULL, pos1=Z3, curve="in")
    a.key("charging_handle", t0 + length, pos=Z3)


# ------------------------------------------------------------------ reload (4.0 s = RELOAD_TICKS 80)
a = m.anim("reload", 4.0, "once")
CANT_R, CANT_P = (8.0, 26.0, -8.0), (-1.8, 0.2, 1.2)
a.ease("gun", 0.0, 0.35, rot0=Z3, rot1=CANT_R, pos0=Z3, pos1=CANT_P)
a.key("gun", 2.45, rot=CANT_R, pos=CANT_P)
a.key("gun", 2.5, rot=CANT_R, pos=(CANT_P[0], CANT_P[1] + 0.25, CANT_P[2]))      # box seated
a.key("gun", 2.56, rot=CANT_R, pos=CANT_P)
a.key("gun", 3.2, rot=CANT_R, pos=CANT_P)
a.key("gun", 3.26, rot=CANT_R, pos=(CANT_P[0], CANT_P[1] - 0.2, CANT_P[2]))      # cover slammed
a.key("gun", 3.32, rot=CANT_R, pos=CANT_P)
charge(a, 3.32, gun_from=CANT_R, gun_from_p=CANT_P, length=0.68)
a.key("gun", 4.0, rot=Z3, pos=Z3)

# feed cover: open 0.45-0.75, closed again 2.95-3.2
a.key("feed_cover", 0.0, rot=Z3)
a.key("feed_cover", 0.45, rot=Z3)
a.ease("feed_cover", 0.45, 0.75, rot0=Z3, rot1=OPEN, curve="out")
a.key("feed_cover", 2.95, rot=OPEN)
a.ease("feed_cover", 2.95, 3.2, rot0=OPEN, rot1=Z3, curve="in")
a.key("feed_cover", 4.0, rot=Z3)

# present box: unlatch, drop away, a new one comes in and seats
AWAY_P, AWAY_R = (-4.0, -8.5, 1.0), (10.0, 0.0, 28.0)
a.key("magazine", 0.0, rot=Z3, pos=Z3, scale=1.0)
a.key("magazine", 0.95, rot=Z3, pos=Z3)
a.ease("magazine", 0.95, 1.05, pos0=Z3, pos1=(0.0, -0.35, 0.0), rot0=Z3, rot1=Z3)
a.ease("magazine", 1.05, 1.45, pos0=(0.0, -0.35, 0.0), pos1=AWAY_P, rot0=Z3, rot1=AWAY_R, curve="in")
a.key("magazine", 1.45, scale=1.0)
a.key("magazine", 1.46, scale=0.0)
a.key("magazine", 1.84, scale=0.0)
a.key("magazine", 1.85, scale=1.0)
a.ease("magazine", 1.85, 2.3, pos0=AWAY_P, pos1=(0.0, -0.4, 0.0), rot0=AWAY_R, rot1=Z3, curve="out")
a.ease("magazine", 2.3, 2.45, pos0=(0.0, -0.4, 0.0), pos1=Z3, rot0=Z3, rot1=Z3)
a.key("magazine", 4.0, rot=Z3, pos=Z3, scale=1.0)
# belt: hangs out of the new box, laid onto the feed tray 2.5-2.85
a.key("belt", 0.0, rot=Z3)
a.key("belt", 1.45, rot=Z3)
a.key("belt", 1.46, rot=BELT_OUT)
a.key("belt", 2.5, rot=BELT_OUT)
a.ease("belt", 2.5, 2.85, rot0=BELT_OUT, rot1=Z3, curve="smooth")
a.key("belt", 4.0, rot=Z3)

a.hand("left", 0.0, "support")
a.hand("left", 0.4, ("bone", "feed_cover", COVER_PT))
a.hand("left", 0.6, ("bone", "feed_cover", COVER_PT))
a.hand("left", 0.95, ("bone", "magazine", BOX_PT))
a.hand("left", 2.45, ("bone", "magazine", BOX_PT))
a.hand("left", 2.55, ("bone", "belt", BELT_PT))
a.hand("left", 2.85, ("bone", "belt", BELT_PT))
a.hand("left", 2.95, ("bone", "feed_cover", COVER_PT))
a.hand("left", 3.22, ("bone", "feed_cover", COVER_PT))
a.hand("left", 3.6, "support")

# ------------------------------------------------------------------ firearm (charging handle, 0.6 s)
a = m.anim("firearm", 0.6, "once")
charge(a, 0.0)

# ------------------------------------------------------------------ inspect (3.0 s)
a = m.anim("inspect", 3.0, "once")
poses = [
    (0.0, Z3, Z3),
    (0.55, (8.0, -10.0, 32.0), (-1.2, 1.4, 1.6)),     # rolled: right side (charging handle) up
    (1.25, (8.0, -12.0, 36.0), (-1.3, 1.5, 1.7)),
    (1.9, (6.0, 28.0, -10.0), (-0.6, 1.0, 1.0)),
    (2.45, (6.0, 25.0, -8.0), (-0.6, 0.9, 1.0)),
    (3.0, Z3, Z3),
]
for (t0, r0, p0), (t1, r1, p1) in zip(poses, poses[1:]):
    a.ease("gun", t0, t1, rot0=r0, rot1=r1, pos0=p0, pos1=p1)
# peek under the feed cover while the left side faces the camera
a.key("feed_cover", 0.0, rot=Z3)
a.key("feed_cover", 1.95, rot=Z3)
a.ease("feed_cover", 1.95, 2.15, rot0=Z3, rot1=(-28.0, 0.0, 0.0), curve="out")
a.ease("feed_cover", 2.3, 2.42, rot0=(-28.0, 0.0, 0.0), rot1=Z3, curve="in")
a.key("feed_cover", 3.0, rot=Z3)
a.hand("left", 0.0, "support")
a.hand("left", 1.85, "support")
a.hand("left", 1.95, ("bone", "feed_cover", COVER_PT))
a.hand("left", 2.42, ("bone", "feed_cover", COVER_PT))
a.hand("left", 2.75, "support")
a.key("trigger", 0.0, rot=Z3)
a.key("trigger", 2.5, rot=Z3)
a.ease("trigger", 2.5, 2.6, rot0=Z3, rot1=(-18, 0, 0))
a.ease("trigger", 2.65, 2.75, rot0=(-18, 0, 0), rot1=Z3)
a.key("trigger", 3.0, rot=Z3)

# trigger held + belt twitch on every shot
for nm, k in (("shoot", 1.0), ("aiming_shoot", 0.5)):
    s = m.anims[nm]
    s.key("trigger", 0.0, rot=(-15, 0, 0))
    s.key("trigger", s.length, rot=(-15, 0, 0))
    s.key("belt", 0.0, rot=(0.0, 0.0, -3.0 * k))
    s.key("belt", 0.05, rot=(0.0, 0.0, -5.0 * k))
    s.key("belt", s.length, rot=Z3)

# reload with no ammo box in the inventory (shared "pat the pouch" beat, see GunModel.reload_fail)
m.reload_fail(cant_rot=(8.0, 24.0, -8.0), cant_pos=(0.6, 2.0, 0.6))

m.write(pack_dir=gunlib.ROOT, item_name="xmas_lmg", item_definition=True)
