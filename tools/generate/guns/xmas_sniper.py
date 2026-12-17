#!/usr/bin/env python3
"""Christmas sniper ("xmas_sniper", Events pack): candy-cane bolt-action rifle with a brass scope tied
with a ribbon bow and a candy-cane hook under the butt. Run: python3 tools/generate/guns/xmas_sniper.py

Ported from the approved Blockbench design models/guns/xmas/xmas_sniper.bbmodel (same gun-local space:
receiver top-rear at (0,0,0), bore axis at y = -0.5, +X right, +Y up, muzzle toward -Z; 1 px = 55 mm).
Bolt, `firearm` timing contract and scope behaviour are the Remington 700's (remington700.py, README
"Remington 700 firearm timing contract"). Writes into the Events pack (ResourcePack/events) with its own
item definition weapons:xmas_sniper.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gunlib  # noqa: E402
import xmas_common as xc  # noqa: E402
from gunlib import GunModel  # noqa: E402

xc.register()
m = GunModel("xmas_sniper", "Christmas Sniper")

MAT = {   # design material -> gunlib material
    "steel": "x_steel", "steel_dark": "x_steel_dark", "gold": "x_gold", "red": "x_red", "green": "x_green",
    "candy": "x_candy", "cane": "x_cane", "mint": "x_mint", "brass": "x_scope_brass", "glass": "x_glass",
    "ribbon": "x_ribbon_red",
}


def M(name):
    return MAT[name]


def B(name, frm, to, mat, **kw):
    return m.box(name, frm, to, mat, **kw)


BORE = (0.0, -0.5)
m.paint_material("x_candy", xc.diagonal_stripes(pitch=1.25, red=0.32, green=0.08))
m.paint_material("x_cane", xc.spiral(axis=BORE, pitch=1.6, red=0.42))
m.paint_material("x_mint", xc.peppermint(pitch=0.5))
m.paint_material("x_ribbon_red", xc.ribbon_edge)
HOOK_PAINT = xc.peppermint(pitch=0.9, red=0.5)   # candy-cane hook: bands across the bent tube


# ---- bolt
m.part("bolt", (0.0, -0.5, -0.4))
B("bolt_collar_h", (-0.6, -0.7485, -0.8), (0.6, -0.2515, -0.15), M("steel"), group="bolt")
B("bolt_collar_v", (-0.2485, -1.1, -0.72), (0.2485, 0.1, -0.23), M("steel"), group="bolt")
B("bolt_collar_d1", (-0.6, -0.7485, -0.76), (0.6, -0.2515, -0.19), M("steel"), group="bolt", rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("bolt_collar_d2", (-0.2485, -1.1, -0.68), (0.2485, 0.1, -0.27), M("steel"), group="bolt", rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("bolt_body_h", (-0.43, -0.6781, -0.2), (0.43, -0.3219, 0.9), M("steel"), group="bolt")
B("bolt_body_v", (-0.1781, -0.93, -0.12), (0.1781, -0.07, 0.82), M("steel"), group="bolt")
B("bolt_body_d1", (-0.43, -0.6781, -0.16), (0.43, -0.3219, 0.86), M("steel"), group="bolt", rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("bolt_body_d2", (-0.1781, -0.93, -0.08), (0.1781, -0.07, 0.78), M("steel"), group="bolt", rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("bolt_shroud_a", (-0.3, -0.8, 0.85), (0.3, -0.2, 1.45), M("steel_dark"), group="bolt")
B("bolt_shroud_b", (-0.324, -0.824, 0.89), (0.324, -0.176, 1.41), M("steel_dark"), group="bolt", rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("cocking_piece", (-0.06, -0.4, 1.4), (0.06, -0.14, 1.75), M("steel"), group="bolt")
B("safety", (0.1, -0.29, 0.95), (0.45, -0.17, 1.3), M("gold"), group="bolt")
B("handle_root", (0.55, -0.62, -0.6), (1.15, -0.38, -0.3), M("steel"), group="bolt")
B("handle_stem", (0.925, -0.6, -0.15), (2.075, -0.4, 0.05), M("steel"), group="bolt", rotation=(0.0, -45.0, 0.0), origin=(1.5, -0.5, -0.05))
B("handle_knob", (1.75, -0.93, 0.2), (2.25, -0.43, 0.7), M("mint"), group="bolt")
B("handle_knob_rot", (1.78, -1.0, 0.23), (2.22, -0.36, 0.67), M("mint"), group="bolt", rotation=(0.0, 45.0, 0.0), origin=(2.0, -0.68, 0.45))

# ---- trigger
m.part("trigger", (0.0, -1.95, -1.3))
B("trigger_blade", (-0.07, -2.2, -1.38), (0.07, -1.88, -1.24), M("steel"), group="trigger")
B("trigger_hook", (-0.06, -2.28, -1.55), (0.06, -2.12, -1.36), M("steel"), group="trigger")

# ---- magazine
m.part("magazine", (0.0, -1.9, -3.4))
B("mag_body", (-0.33, -2.45, -4.05), (0.33, -1.8, -2.7), M("steel_dark"), group="magazine")
B("mag_base", (-0.37, -2.6, -4.1), (0.37, -2.43, -2.62), M("red"), group="magazine")
B("mag_latch", (-0.1, -2.25, -2.72), (0.1, -1.98, -2.58), M("gold"), group="magazine")
B("forend_front", (-0.42, -1.45, -9.9), (0.42, -0.65, -7.2), M("candy"))
B("forend_rear", (-0.5, -1.6, -7.24), (0.5, -0.62, -4.55), M("candy"))
B("forend_tip", (-0.38, -1.4, -10.25), (0.38, -0.68, -9.86), M("gold"))
B("stock_action", (-0.52, -1.9, -4.55), (0.52, -0.8, 0.29), M("candy"))
B("stock_wrist", (-0.46, -2.05, 0.25), (0.46, -0.82, 1.44), M("candy"))
B("grip_lower", (-0.42, -2.85, 0.45), (0.42, -2.0, 1.4), M("candy"))
B("grip_cap", (-0.45, -3.0, 0.4), (0.45, -2.83, 1.45), M("red"))
B("butt_1", (-0.46, -2.25, 1.44), (0.46, -0.65, 2.1), M("candy"))
B("butt_2", (-0.46, -2.35, 2.1), (0.46, -0.45, 2.7), M("candy"))
B("butt_3", (-0.46, -2.5, 2.7), (0.46, -0.25, 3.3), M("candy"))
B("butt_4", (-0.46, -2.65, 3.3), (0.46, -0.05, 4.15), M("candy"))
B("recoil_pad", (-0.43, -2.7, 4.12), (0.43, 0.0, 4.45), M("red"))
B("cheek_r", (0.46, -0.48, 2.55), (0.52, -0.08, 3.7), M("green"))
B("cheek_l", (-0.52, -0.48, 2.55), (-0.46, -0.08, 3.7), M("green"))
B("hook_0", (-0.4, -3.45, 3.92), (0.4, -2.35, 4.48), M("cane"))
B("hook_1", (-0.35, -3.8253, 3.8553), (0.35, -3.3253, 4.4153), M("cane"), rotation=(22.5, 0.0, 0.0), origin=(0.0, -3.5753, 4.1353))
B("hook_2", (-0.4, -4.101, 3.671), (0.4, -3.601, 4.231), M("cane"), rotation=(45.0, 0.0, 0.0), origin=(0.0, -3.851, 3.951))
B("hook_3", (-0.35, -4.3153, 3.4253), (0.35, -3.7553, 3.9253), M("cane"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -4.0353, 3.6753))
B("hook_4", (-0.4, -4.38, 3.1), (0.4, -3.82, 3.6), M("cane"))
B("hook_5", (-0.35, -4.3153, 2.7747), (0.35, -3.7553, 3.2747), M("cane"), rotation=(22.5, 0.0, 0.0), origin=(0.0, -4.0353, 3.0247))
B("hook_6", (-0.4, -4.101, 2.469), (0.4, -3.601, 3.029), M("cane"), rotation=(-45.0, 0.0, 0.0), origin=(0.0, -3.851, 2.749))
B("hook_7", (-0.35, -3.8253, 2.2847), (0.35, -3.3253, 2.8447), M("cane"), rotation=(-22.5, 0.0, 0.0), origin=(0.0, -3.5753, 2.5647))
B("hook_8", (-0.4, -3.5, 2.22), (0.4, -3.0, 2.78), M("cane"))
B("hook_tip", (-0.35, -3.2, 2.24), (0.35, -2.7, 2.76), M("cane"))
B("stud_front", (-0.07, -1.7, -8.27), (0.07, -1.45, -8.13), M("steel"))
B("stud_front_ring", (-0.2, -1.82, -8.3), (0.2, -1.7, -8.1), M("gold"))
B("barrel_muzzle_a", (-0.3, -0.8, -15.0), (0.3, -0.2, -11.5), M("cane"))
B("barrel_muzzle_b", (-0.324, -0.824, -14.96), (0.324, -0.176, -11.54), M("cane"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("barrel_mid_a", (-0.34, -0.84, -11.5), (0.34, -0.16, -7.09), M("cane"))
B("barrel_mid_b", (-0.3672, -0.8672, -11.46), (0.3672, -0.1328, -7.13), M("cane"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("barrel_breech_h", (-0.4, -0.6657, -7.2), (0.4, -0.3343, -4.4), M("cane"))
B("barrel_breech_v", (-0.1657, -0.9, -7.12), (0.1657, -0.1, -4.48), M("cane"))
B("barrel_breech_d1", (-0.4, -0.6657, -7.16), (0.4, -0.3343, -4.44), M("cane"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("barrel_breech_d2", (-0.1657, -0.9, -7.08), (0.1657, -0.1, -4.52), M("cane"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("crown_a", (-0.37, -0.87, -15.1), (0.37, -0.13, -14.85), M("gold"))
B("crown_b", (-0.3996, -0.8996, -15.06), (0.3996, -0.1004, -14.89), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("barrel_band_h", (-0.41, -0.6698, -11.7), (0.41, -0.3302, -11.3), M("gold"))
B("barrel_band_v", (-0.1698, -0.91, -11.62), (0.1698, -0.09, -11.38), M("gold"))
B("barrel_band_d1", (-0.41, -0.6698, -11.66), (0.41, -0.3302, -11.34), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("barrel_band_d2", (-0.1698, -0.91, -11.58), (0.1698, -0.09, -11.42), M("gold"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("receiver_h", (-0.5, -0.7071, -4.5), (0.5, -0.2929, 0.0), M("steel"))
B("receiver_v", (-0.2071, -1.0, -4.42), (0.2071, 0.0, -0.08), M("steel"))
B("receiver_d1", (-0.5, -0.7071, -4.46), (0.5, -0.2929, -0.04), M("steel"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("receiver_d2", (-0.2071, -1.0, -4.38), (0.2071, 0.0, -0.12), M("steel"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("receiver_ring_h", (-0.56, -0.732, -4.7), (0.56, -0.268, -3.4), M("steel_dark"))
B("receiver_ring_v", (-0.232, -1.06, -4.62), (0.232, 0.06, -3.48), M("steel_dark"))
B("receiver_ring_d1", (-0.56, -0.732, -4.66), (0.56, -0.268, -3.44), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("receiver_ring_d2", (-0.232, -1.06, -4.58), (0.232, 0.06, -3.52), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, -0.5, -4.0))
B("ejection_port", (0.4, -0.68, -3.0), (0.53, -0.22, -1.1), M("steel_dark"))
B("bolt_stop", (-0.68, -0.58, -0.9), (-0.47, -0.36, -0.45), M("steel_dark"))
B("guard_front", (-0.12, -2.45, -2.55), (0.12, -1.88, -2.3), M("gold"))
B("guard_bar", (-0.1, -2.43, -2.32), (0.1, -2.3, -0.13), M("gold"))
B("guard_rear", (-0.12, -2.45, -0.15), (0.12, -1.88, 0.5), M("gold"))
B("scope_tube_h", (-0.4, 0.6843, -5.4), (0.4, 1.0157, -1.0), M("brass"))
B("scope_tube_v", (-0.1657, 0.45, -5.32), (0.1657, 1.25, -1.08), M("brass"))
B("scope_tube_d1", (-0.4, 0.6843, -5.36), (0.4, 1.0157, -1.04), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_tube_d2", (-0.1657, 0.45, -5.28), (0.1657, 1.25, -1.12), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_shoulder_h", (-0.52, 0.6346, -6.05), (0.52, 1.0654, -5.35), M("brass"))
B("scope_shoulder_v", (-0.2154, 0.33, -5.97), (0.2154, 1.37, -5.43), M("brass"))
B("scope_shoulder_d1", (-0.52, 0.6346, -6.01), (0.52, 1.0654, -5.39), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_shoulder_d2", (-0.2154, 0.33, -5.93), (0.2154, 1.37, -5.47), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_objective_h", (-0.64, 0.5849, -7.3), (0.64, 1.1151, -6.0), M("brass"))
B("scope_objective_v", (-0.2651, 0.21, -7.22), (0.2651, 1.49, -6.08), M("brass"))
B("scope_objective_d1", (-0.64, 0.5849, -7.26), (0.64, 1.1151, -6.04), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_objective_d2", (-0.2651, 0.21, -7.18), (0.2651, 1.49, -6.12), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("objective_glass", (-0.5, 0.35, -7.34), (0.5, 1.35, -7.28), M("glass"))
B("scope_power_ring_h", (-0.5, 0.6429, -1.1), (0.5, 1.0571, -0.65), M("steel_dark"))
B("scope_power_ring_v", (-0.2071, 0.35, -1.02), (0.2071, 1.35, -0.73), M("steel_dark"))
B("scope_power_ring_d1", (-0.5, 0.6429, -1.06), (0.5, 1.0571, -0.69), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_power_ring_d2", (-0.2071, 0.35, -0.98), (0.2071, 1.35, -0.77), M("steel_dark"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_eyepiece_h", (-0.46, 0.6595, -0.65), (0.46, 1.0405, -0.4), M("brass"))
B("scope_eyepiece_v", (-0.1905, 0.39, -0.57), (0.1905, 1.31, -0.48), M("brass"))
B("scope_eyepiece_d1", (-0.46, 0.6595, -0.61), (0.46, 1.0405, -0.44), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("scope_eyepiece_d2", (-0.1905, 0.39, -0.53), (0.1905, 1.31, -0.52), M("brass"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("eyepiece_glass", (-0.3, 0.55, -0.45), (0.3, 1.15, -0.38), M("glass"))
B("turret_body", (-0.3, 1.15, -3.95), (0.3, 1.37, -3.25), M("brass"))
B("elev_turret", (-0.2, 1.36, -3.8), (0.2, 1.62, -3.4), M("gold"), rotation=(0.0, 45.0, 0.0), origin=(0.0, 1.49, -3.6))
B("elev_turret_cap", (-0.15, 1.61, -3.75), (0.15, 1.75, -3.45), M("red"))
B("wind_turret", (0.42, 0.65, -3.8), (0.68, 1.05, -3.4), M("gold"))
B("wind_turret_cap", (0.67, 0.7, -3.75), (0.79, 1.0, -3.45), M("red"))
B("ring_base_front", (-0.28, -0.1, -3.78), (0.28, 0.5, -3.42), M("steel_dark"))
B("ring_band_front", (-0.5, 0.43, -3.82), (0.5, 1.29, -3.38), M("steel_dark"))
B("ring_base_rear", (-0.28, -0.1, -1.58), (0.28, 0.5, -1.22), M("steel_dark"))
B("ring_band_rear", (-0.5, 0.43, -1.62), (0.5, 1.29, -1.18), M("steel_dark"))
B("ribbon_band_h", (-0.45, 0.6636, -2.52), (0.45, 1.0364, -2.24), M("ribbon"))
B("ribbon_band_v", (-0.1864, 0.4, -2.44), (0.1864, 1.3, -2.32), M("ribbon"))
B("ribbon_band_d1", (-0.45, 0.6636, -2.48), (0.45, 1.0364, -2.28), M("ribbon"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("ribbon_band_d2", (-0.1864, 0.4, -2.4), (0.1864, 1.3, -2.36), M("ribbon"), rotation=(0.0, 0.0, 45.0), origin=(0.0, 0.85, -4.0))
B("bow_knot", (-0.12, 1.29, -2.52), (0.12, 1.53, -2.24), M("ribbon"))
B("bow_loop_1", (0.07, 1.37, -2.48), (0.57, 1.67, -2.28), M("ribbon"), rotation=(0.0, 0.0, 22.5), origin=(0.32, 1.52, -2.38))
B("bow_loop_2", (-0.57, 1.37, -2.48), (-0.07, 1.67, -2.28), M("ribbon"), rotation=(0.0, 0.0, -22.5), origin=(-0.32, 1.52, -2.38))
B("bow_tail_1", (0.08, 1.31, -2.25), (0.24, 1.37, -1.75), M("ribbon"), rotation=(0.0, -22.5, 0.0), origin=(0.16, 1.34, -2.0))
B("bow_tail_2", (-0.24, 1.32, -2.25), (-0.08, 1.38, -1.75), M("ribbon"), rotation=(0.0, 22.5, 0.0), origin=(-0.16, 1.35, -2.0))

for c in m.cubes:
    if c.name.startswith("hook_"):
        c.painter = HOOK_PAINT

# ------------------------------------------------------------------ points
m.point("grip", (0.05, -1.45, 0.8))
m.point("support", (0.0, -1.7, -5.2))
m.point("sight_rear", (0.0, 0.85, -0.38))     # eyepiece glass
m.point("sight_front", (0.0, 0.85, -7.3))     # objective
m.point("muzzle", (0.0, -0.5, -15.1))
m.point("knob", (2.0, -0.68, 0.45))
m.point("mag_bottom", (0.0, -2.55, -3.4))

m.casing((0.5, -0.45, -2.05))   # ejection port, right side of the receiver (local build space)
m.place_gun_at_hip()
m.muzzle_flash()
m.build_arms()

EYE_RELIEF = 3.0    # scope eyepiece 3 px in front of the eye
# bolt action: no casing and no bolt blowback in shoot (the casing flies in `firearm`)
m.standard_animations(fire_interval=0.2, kick=1.3, climb=7.0, roll=1.8, bolt=None, eye_relief=EYE_RELIEF)

# trigger squeeze in both shoot animations
for nm in ("shoot", "aiming_shoot"):
    a = m.anims[nm]
    a.key("trigger", 0.0, rot=(-20, 0, 0))
    a.key("trigger", 0.05, rot=(-20, 0, 0))
    a.ease("trigger", 0.05, 0.2, rot0=(-20, 0, 0), rot1=(0, 0, 0))   # shoot is 0.2 s long
    a.key("trigger", a.length, rot=(0, 0, 0))

KNOB = m.points["knob"]
MAG_PT = m.points["mag_bottom"]
LIFT = 70.0
PULL = 1.5
Z3 = (0.0, 0.0, 0.0)


def zero(a, *bones):
    for b in bones:
        a.key(b, 0.0, rot=(0, 0, 0), pos=(0, 0, 0))
        a.key(b, a.length, rot=(0, 0, 0), pos=(0, 0, 0))


def cycle(a, t_open, t_close):
    """Bolt cycle: lift+pull from t_open (0.28 s), hold, push+turn down from t_close (0.27 s)."""
    a.key("bolt", t_open, rot=(0, 0, 0), pos=(0, 0, 0))
    a.ease("bolt", t_open, t_open + 0.15, rot0=(0, 0, 0), rot1=(0, 0, LIFT))
    a.ease("bolt", t_open + 0.15, t_open + 0.28, pos0=(0, 0, 0), pos1=(0, 0, PULL))
    a.key("bolt", t_open + 0.28, rot=(0, 0, LIFT), pos=(0, 0, PULL))
    a.key("bolt", t_close, rot=(0, 0, LIFT), pos=(0, 0, PULL))
    a.ease("bolt", t_close, t_close + 0.12, pos0=(0, 0, PULL), pos1=(0, 0, 0), curve="in")
    a.ease("bolt", t_close + 0.12, t_close + 0.27, rot0=(0, 0, LIFT), rot1=(0, 0, 0))


# ------------------------------------------------------------------ reload (2.0 s = RELOAD_TICKS 40)
# bolt open, magazine out and a new one in, bolt closed (chambers a round)
a = m.anim("reload", 2.0, "once")
zero(a, "bolt", "gun", "magazine")
ROLL = (5.0, -6.0, 22.0)
ROLL_P = (-0.5, -0.2, 1.0)
a.ease("gun", 0.0, 0.3, rot0=Z3, rot1=ROLL, pos0=Z3, pos1=ROLL_P)
a.key("gun", 1.6, rot=ROLL, pos=ROLL_P)
a.ease("gun", 1.6, 2.0, rot0=ROLL, rot1=Z3, pos0=ROLL_P, pos1=Z3)
a.hand("right", 0.0, "grip")
a.hand("right", 0.18, "grip")
a.hand("right", 0.4, ("bone", "bolt", KNOB))
a.hand("right", 1.65, ("bone", "bolt", KNOB))
a.hand("right", 1.92, "grip")
cycle(a, 0.3, 1.4)
MAG_AWAY_P, MAG_AWAY_R = (-2.5, -7.0, 1.0), (20.0, 0.0, 12.0)
a.key("magazine", 0.0, scale=1.0)
a.key("magazine", 0.55, rot=Z3, pos=Z3)
a.ease("magazine", 0.55, 0.62, pos0=Z3, pos1=(0.0, -0.3, 0.0), rot0=Z3, rot1=Z3)
a.ease("magazine", 0.62, 0.86, pos0=(0.0, -0.3, 0.0), pos1=MAG_AWAY_P, rot0=Z3, rot1=MAG_AWAY_R, curve="in")
a.key("magazine", 0.86, scale=1.0)
a.key("magazine", 0.87, scale=0.0)
a.key("magazine", 0.99, scale=0.0)
a.key("magazine", 1.0, scale=1.0)
a.ease("magazine", 1.0, 1.25, pos0=MAG_AWAY_P, pos1=(0.0, -0.35, 0.0), rot0=MAG_AWAY_R, rot1=Z3, curve="out")
a.ease("magazine", 1.25, 1.34, pos0=(0.0, -0.35, 0.0), pos1=Z3, rot0=Z3, rot1=Z3)
a.key("magazine", 2.0, scale=1.0)
a.hand("left", 0.0, "support")
a.hand("left", 0.35, "support")
a.hand("left", 0.55, ("bone", "magazine", MAG_PT))
a.hand("left", 1.36, ("bone", "magazine", MAG_PT))
a.hand("left", 1.68, "support")

# ------------------------------------------------------------------ inspect (3.0 s)
a = m.anim("inspect", 3.0, "once")
zero(a, "bolt", "gun")
POSE_R = ((-4.0, -35.0, 8.0), (-0.6, 0.6, 2.2))
POSE_L = ((-4.0, 25.0, -8.0), (0.5, 0.8, 0.5))
a.ease("gun", 0.0, 0.5, rot0=(0, 0, 0), rot1=POSE_R[0], pos0=(0, 0, 0), pos1=POSE_R[1])
a.key("gun", 1.7, rot=POSE_R[0], pos=POSE_R[1])
a.ease("gun", 1.7, 2.3, rot0=POSE_R[0], rot1=POSE_L[0], pos0=POSE_R[1], pos1=POSE_L[1])
a.key("gun", 2.55, rot=POSE_L[0], pos=POSE_L[1])
a.ease("gun", 2.55, 3.0, rot0=POSE_L[0], rot1=(0, 0, 0), pos0=POSE_L[1], pos1=(0, 0, 0))
a.hand("right", 0.0, "grip")
a.hand("right", 0.5, "grip")
a.hand("right", 0.68, ("bone", "bolt", KNOB))
a.hand("right", 1.55, ("bone", "bolt", KNOB))
a.hand("right", 1.8, "grip")
cycle(a, 0.7, 1.1)

# reload/inspect gun keys use the Remington 700 numbers, which were tuned about the receiver front on the
# bore (the Remington's local origin); re-express them about the grip
m.repivot_gun_keys(old_pivot=(0.0, -0.5, -4.0))

# ------------------------------------------------------------------ firearm (bolt cycle, 0.8 s, hip pose)
# Remington 700 contract: the plugin unscopes 4 ticks after the shot and starts this; WeaponMechanics plays
# the bolt sounds at 7 / 10 / 13 / 15 ticks after the shot (animation 0.15 / 0.30 / 0.45 / 0.55 s) and the
# cycle ends at tick 20 (animation 0.8 s; WM Open 13 / Close 7). Written after repivot_gun_keys().
a = m.anim("firearm", 0.8, "once")
zero(a, "bolt", "gun", "casing")
CANT = ((0.0, 0.0, 8.0), (-0.3, 0.0, 0.4))     # gun cants toward the player while the bolt is worked
a.ease("gun", 0.0, 0.15, rot0=Z3, rot1=CANT[0], pos0=Z3, pos1=CANT[1])
a.key("gun", 0.7, rot=CANT[0], pos=CANT[1])
a.ease("gun", 0.7, 0.8, rot0=CANT[0], rot1=Z3, pos0=CANT[1], pos1=Z3)
a.hand("right", 0.0, "grip")
a.hand("right", 0.15, ("bone", "bolt", KNOB))
a.hand("right", 0.7, ("bone", "bolt", KNOB))
a.hand("right", 0.8, "grip")
a.ease("bolt", 0.15, 0.30, rot0=Z3, rot1=(0, 0, LIFT))                     # lift  (click at 0.15)
a.ease("bolt", 0.30, 0.45, pos0=Z3, pos1=(0, 0, PULL), rot0=(0, 0, LIFT), rot1=(0, 0, LIFT))   # pull (0.30)
a.ease("bolt", 0.45, 0.55, pos0=(0, 0, PULL), pos1=Z3, rot0=(0, 0, LIFT), rot1=(0, 0, LIFT), curve="in")  # push (0.45)
a.ease("bolt", 0.55, 0.70, rot0=(0, 0, LIFT), rot1=Z3, pos0=Z3, pos1=Z3)  # turn down, lock (0.55)
m.casing_keys(a, 0.35, 0.6, dist=4.5, arc=1.8, direction=(0.7, 1.0, 0.1))
# reload with no magazine in the inventory (shared "pat the pouch" beat, see GunModel.reload_fail)
m.reload_fail()

m.write(pack_dir=gunlib.EVENTS_PACK, item_name="xmas_sniper", item_definition=True)
