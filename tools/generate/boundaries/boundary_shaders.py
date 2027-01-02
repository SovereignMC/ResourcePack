#!/usr/bin/env python3
"""Write the SovereignBoundaries wall shader and the pinned-HUD-text shader for every supported client.

Two independent features live here, each one GLSL source shared by all client versions.

1. Boundary walls. SovereignBoundaries draws region walls as client-only ``text_display`` entities whose
background colour has alpha byte 5. The pack overrides the text-background shader: such a
quad is stretched, coloured and animated as a wall, every other quad renders as vanilla.
The contract (colour encoding, corner order, styles, palette) is ``SovereignBoundaries/DESIGN.md``.

2. Fixed-size pinned HUD text. The GUI text vertex shader moves a glyph whose colour carries a
tag (bits in the R/G/B channels, including a lift of 0..3 x 128 layout px), so HUD panels keep a fixed
size in framebuffer pixels whatever the GUI scale and stay anchored to a screen edge. World text is never touched. The contract
(tag, layout space, maths) is ``SovereignTinsel/docs/HUD_PIN.md``; the same maths is mirrored in
``tools/verify/hud_pin_math.py``. Keep the three in step.

Contract version 3 adds a row band: a tagged glyph drawn b * 1024 layout px right of where it belongs
(b = floor((x - hw) / 1024 + 0.5), glyphs of version 1/2 are within +-512 px of the centre, so b = 0) is moved
back by 1024 b and lowered by b px, before the lift. A font then needs one row per 64 screen rows instead of one
per row (PlaneChase HUD fonts, tools/generate/planechase-hud).

3. Player model in a chest GUI. A ``player`` text glyph (1.21.9+) whose colour carries the model tag is moved
over a viewport of chest slots and the fragment shader ray-marches the player's boxes from the bound skin,
looking at the cursor (the glyph sits in a filler item's tooltip). Contract: ``SovereignTinsel/docs/PLAYER_MODEL.md``.

4. Animated Patron tag. GUI glyphs in the Patron colours (and their shadows) get a drifting aurora hue and a
travelling wave; see ``PATRON_VS`` for the colour contract, which the LuckPerms prefix of group patron writes.

5. Onboarding scenes. A tagged 256x256 glyph in a dialog title is stretched over the whole screen and painted as
an animated backdrop (``SC_VS`` / ``SC_FS``; contract ``SovereignHelp/docs/ONBOARDING.md``, textures from
``tools/generate/onboarding/scene_texture.py``).

All versions share the GLSL below (``WALL_VS`` / ``WALL_FS`` / ``HUD_VS`` / ``PM_VS`` / ``PM_FS``); only the vanilla shell
around it differs per client. Edit the GLSL here and rerun:

    python3 -I tools/generate/boundaries/boundary_shaders.py            # write
    python3 -I tools/generate/boundaries/boundary_shaders.py --check    # write nothing, compile

Targets (see README.md for the reasoning behind each):

    assets/minecraft/shaders/core/rendertype_text_background.{vsh,fsh}   1.21.8 - 1.21.11 (base, #version 150)
    format_84/.../core/rendertype_text_background.{vsh,fsh}               26.1 - 26.1.2   (sample_lightmap)
    format_88/.../core/text_background.{vsh,fsh}                          26.2            (IS_SEE_THROUGH)
    format_97/.../core/text.{vsh,fsh}                                     26.3            (shared with all text)

Walls patch the files above (vertex + fragment). HUD pinning and the player model patch the GUI text shaders
(the model needs the fragment shader too):

    assets/minecraft/shaders/core/rendertype_text.{vsh,fsh}               1.21.8 - 1.21.11 (GUI = orthographic ProjMat)
    format_84/.../core/rendertype_text.{vsh,fsh}                          26.1 - 26.1.2   (GUI = orthographic ProjMat)
    format_88/.../core/text.{vsh,fsh}                                     26.2            (#ifdef IS_GUI)
    format_97/.../core/text.{vsh,fsh}                                     26.3            (#ifdef IS_GUI; the file above)

1.21.8 has no ``player`` glyph, so the model path never runs there; the shader is the same file as 1.21.9 - 1.21.11.
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# --------------------------------------------------------------------------------------------
# Shared wall GLSL (GLSL 1.50 compatible; no #version, no I/O declarations)
# --------------------------------------------------------------------------------------------

# Vertex side. `corner` is the DESIGN.md corner code (0 TL, 1 BL, 2 BR, 3 TR); each shell maps
# its own vertex emission order to it. Returns true for a wall vertex.
#   pos     vertex position to project (stretched for endless walls)
#   local   (u, v, camera-relative x, camera-relative z)
#   params  flat: (piece length, wall height or 0 = endless, fade distance, game ticks)
#   code    flat: 256 + blue byte (0 = not a wall)
WALL_VS = """\
bool wallVertex(vec4 color, vec3 position, int corner, float gameTime,
                out vec3 pos, out vec4 local, out vec4 params, out float code) {
    pos = position;
    local = vec4(0.0);
    params = vec4(0.0);
    code = 0.0;
    if (int(floor(color.a * 255.0 + 0.5)) != 5) {
        return false;
    }
    int r = int(floor(color.r * 255.0 + 0.5));
    int g = int(floor(color.g * 255.0 + 0.5));
    int b = int(floor(color.b * 255.0 + 0.5));
    float len = float(r) / 8.0;
    bool endless = g == 0;
    float height = endless ? 0.0 : float(g) * 2.0;
    bool right = corner >= 2;
    bool top = corner == 0 || corner == 3;
    float u = right ? len : 0.0;
    if ((b & 128) != 0) {
        u = len - u;
    }
    float v = top ? (endless ? 1.0 : height) : 0.0;
    float fade = 64.0 * float(min((b >> 2) & 3, 2) + 1);
    if (endless) {
        // The sent quad is exactly 1 block tall: anchor (camera-relative) = bottom y = top y - 1.
        float anchorY = top ? position.y - 1.0 : position.y;
        pos.y = top ? 256.0 : anchorY - 64.0;
        v = top ? 256.0 - anchorY : -64.0;
    }
    local = vec4(u, v, position.x, position.z);
    params = vec4(len, height, fade, gameTime * 24000.0);
    code = 256.0 + float(b);
    return true;
}
"""

# Fragment side: straight (non-premultiplied) RGBA for BlendFunction.TRANSLUCENT.
WALL_FS = """\
vec3 wallPalette(int i) {
    if (i == 0) return vec3(64.0, 255.0, 128.0) / 255.0;   // own town
    if (i == 1) return vec3(32.0, 160.0, 255.0) / 255.0;   // ally town
    if (i == 2) return vec3(220.0, 228.0, 240.0) / 255.0;  // neutral town
    if (i == 3) return vec3(255.0, 120.0, 40.0) / 255.0;   // enemy town
    if (i == 4) return vec3(255.0, 48.0, 48.0) / 255.0;    // PvP region
    if (i == 5) return vec3(255.0, 176.0, 32.0) / 255.0;   // Movecraft region
    return vec3(1.0);                                      // reserved
}

float wallLine(float x, float period, float halfWidth) {
    float d = abs(fract(x / period + 0.5) - 0.5) * period;
    return 1.0 - smoothstep(halfWidth, halfWidth * 2.0, d);
}

vec4 wallColor(vec4 local, vec4 params, float code) {
    int b = int(code + 0.5) - 256;
    int style = b & 3;
    bool back = (b & 128) != 0;
    float u = local.x;
    float v = local.y;
    float len = params.x;
    float height = params.y;
    bool endless = height == 0.0;
    float fade = params.z;
    float ticks = params.w;

    float distFade = 1.0 - smoothstep(0.7 * fade, fade, length(local.zw));
    vec3 col = wallPalette((b >> 4) & 7);
    float a = 0.0;

    if (style == 3) {
        // debug: u red, v green, backface blue
        float vv = endless ? clamp(v / 64.0, 0.0, 1.0) : clamp(v / height, 0.0, 1.0);
        return vec4(clamp(u / len, 0.0, 1.0), vv, back ? 1.0 : 0.0, 0.6 * distFade);
    } else if (style == 1) {
        // forcefield: diagonal stripes, period 2 blocks, scrolling once per 3 s (60 ticks)
        float p = fract((u + v - fract(ticks / 60.0) * 2.0) / 2.0);
        if (p < 0.5) {
            int band = int(p * 8.0);
            a = band == 0 ? 0.67 : (band == 1 ? 0.61 : (band == 2 ? 0.49 : 0.24));
        }
    } else if (style == 2) {
        // grid: lines every 2 blocks, plus a 1.2 block scan band rising every 4 s (80 ticks)
        float w = max(0.03, max(fwidth(u), fwidth(v)));
        float grid = max(wallLine(u, 2.0, w), wallLine(v, 2.0, w));
        float travel = endless ? 64.0 : height;
        float scan = 1.0 - smoothstep(0.0, 0.6, abs(v - fract(ticks / 80.0) * travel));
        a = clamp(grid * 0.28 + scan * 0.3, 0.0, 1.0);
        col = mix(col, vec3(1.0), scan * 0.3);
    } else {
        // curtain: glow strongest at v = 0, fading upward and (endless) 8 blocks below it
        float glow;
        if (v >= 0.0) {
            glow = 0.55 * pow(max(1.0 - v / 56.0, 0.0), 1.6);
            if (endless) {
                glow = max(glow, 0.04);
            }
        } else {
            glow = 0.55 * clamp(1.0 + v / 8.0, 0.0, 1.0);
        }
        float pulse = 0.5 + 0.5 * sin(6.2831853 * ticks / 40.0);
        float base = smoothstep(-0.02, 0.0, v) * (1.0 - smoothstep(0.14, 0.18, v));
        a = clamp(glow + base * (0.5 + 0.2 * pulse), 0.0, 1.0);
        col = mix(col, vec3(1.0), base * 0.35);
    }

    if (!endless) {
        // band / skirt: thin top edge line
        float edge = smoothstep(height - 0.16, height - 0.12, v);
        a = max(a, 0.7 * edge);
        col = mix(col, vec3(1.0), edge * 0.3);
    }
    return vec4(col, a * distFade);
}
"""

# --------------------------------------------------------------------------------------------
# Shared HUD pin GLSL (contract: SovereignTinsel/docs/HUD_PIN.md)
# --------------------------------------------------------------------------------------------

# Call only for the GUI's orthographic projection. `clipPos` is the vanilla clip position
# (ProjMat * ModelViewMat * Position), `color` the vertex colour before any lightmap multiply.
# Returns the clip position to use and writes the colour to draw with. An untagged vertex is
# returned unchanged. The inverse/forward steps use ProjMat's own scale and offset, so the
# GUI's pixel grid (x from the left edge, y from the top edge) needs no sign assumptions.
# Version 3: the row band (see the module docstring) is decoded from x right after x and y are known.
HUD_VS = """\
vec4 hudPin(vec4 clipPos, vec4 color, vec2 screenSize, mat4 projMat, out vec4 outColor) {
    outColor = color;
    int r = int(floor(color.r * 255.0 + 0.5));
    int g = int(floor(color.g * 255.0 + 0.5));
    int b = int(floor(color.b * 255.0 + 0.5));
    if ((g & 15) != 11 || (b & 12) != 4) {
        return clipPos;
    }
    bool side = (r & 1) != 0;
    bool bottom = (r & 2) != 0;
    float size = float(((r >> 2) & 3) + 1);
    int lift = (b & 3) ^ 2;
    float W = 2.0 / abs(projMat[0][0]);
    float H = 2.0 / abs(projMat[1][1]);
    float hw = W * 0.5;
    float gui = max(1.0, floor(screenSize.x / W + 0.5));
    float k = size / gui;
    float shift = floor(hw + 0.01) - 240.0;
    float x = (clipPos.x / clipPos.w - projMat[3][0]) / projMat[0][0];
    float y = (clipPos.y / clipPos.w - projMat[3][1]) / projMat[1][1];
    float nx;
    float ny;
    float band = floor((x - hw) / 1024.0 + 0.5);
    x -= 1024.0 * band;
    y += band;
    y -= 128.0 * float(lift);
    if (!side) {
        nx = hw + k * (x - hw);
    } else if (x >= hw) {
        nx = W - k * (W - (x + shift));
    } else {
        nx = k * (x - shift);
    }
    if (!bottom) {
        ny = k * y;
    } else {
        ny = H - k * (H - y);
    }
    outColor = vec4(vec3(float((r & 240) | 8), float((g & 240) | 8), float((b & 240) | 8)) / 255.0, color.a);
    return vec4((projMat[0][0] * nx + projMat[3][0]) * clipPos.w,
                (projMat[1][1] * ny + projMat[3][1]) * clipPos.w,
                clipPos.z, clipPos.w);
}
"""

# --------------------------------------------------------------------------------------------
# Animated Patron rank tag (GUI text: chat, tablist). Rides along with HUD_VS into every GUI text shader.
# --------------------------------------------------------------------------------------------

# The LuckPerms prefix of group patron writes each letter i (0..7) in colour (0xA0 + 4 i, 0xD3, 0xFD), a light
# sky blue without the pack. The client draws that glyph's shadow in floor(c / 4) = (0x28 + i, 0x34, 0x3F), so
# both quads are recognised and move together. Each gets an aurora hue (sky -> periwinkle/teal, 6 s loop) and
# a travelling wave (1.25 GUI px, 2.4 s loop), snapped to framebuffer pixels. Both loops divide the 1200 s
# GameTime wrap. Call only for the GUI's orthographic projection, before hudPin (the tags never meet: green
# 0xD3 / 0x34 has low nibble 3 / 4, HUD pin needs 11, the player model 13). Returns false, changing nothing,
# for every other vertex.
PATRON_VS = """\
vec3 patronHsl(float h, float s, float l) {
    vec3 k = mod(vec3(0.0, 8.0, 4.0) + h * 12.0, 12.0);
    return l - s * min(l, 1.0 - l) * clamp(min(k - 3.0, 9.0 - k), -1.0, 1.0);
}

bool patronVertex(vec4 clipPos, vec4 color, vec2 screenSize, mat4 projMat, float gameTime,
                  out vec4 outPos, out vec4 outColor) {
    outPos = clipPos;
    outColor = color;
    int r = int(floor(color.r * 255.0 + 0.5));
    int g = int(floor(color.g * 255.0 + 0.5));
    int b = int(floor(color.b * 255.0 + 0.5));
    bool front = g == 211 && b == 253 && (r & 227) == 160;
    bool shadow = g == 52 && b == 63 && (r & 248) == 40;
    if (!front && !shadow) {
        return false;
    }
    float i = float(front ? (r >> 2) & 7 : r & 7);
    float t = gameTime * 1200.0;
    float hue = 212.0 + 34.0 * sin(6.2831853 * t / 6.0 + 0.55 * i);
    vec3 rgb = patronHsl(hue / 360.0, 0.78, 0.76);
    outColor = vec4(shadow ? floor(rgb * 63.75) / 255.0 : rgb, color.a);
    float W = 2.0 / abs(projMat[0][0]);
    float gui = max(1.0, floor(screenSize.x / W + 0.5));
    float dy = floor(1.25 * sin(6.2831853 * t / 2.4 - 0.75 * i) * gui + 0.5) / gui;
    outPos = vec4(clipPos.x, clipPos.y + projMat[1][1] * dy * clipPos.w, clipPos.z, clipPos.w);
    return true;
}
"""
HUD_VS += "\n" + PATRON_VS

# --------------------------------------------------------------------------------------------
# Shared player model GLSL (contract: SovereignTinsel/docs/PLAYER_MODEL.md)
# --------------------------------------------------------------------------------------------

# Vertex side. Call only for the GUI's orthographic projection, before hudPin (the two tags never
# meet). A `player` text glyph (hat off) whose colour carries the model tag is moved over the
# chest viewport the tag names; a dialog glyph carries its viewport in its shadow colour (the
# shadow quad draws the model, the main quad is hidden). Returns false, changing nothing, for
# every other vertex.
#   local   smooth: GUI px inside the viewport
#   rect    flat: (viewport width, height, cursor x, cursor y), GUI px, cursor relative to the viewport
#   params  flat: (1 + role, slim, game ticks, 0); params.x == 0 means "not a model"
PM_VS = """\
bool playerModelVertex(vec4 clipPos, vec4 color, vec2 uv, mat4 projMat, float gameTime,
                       out vec4 outPos, out vec2 local, out vec4 rect, out vec4 params) {
    outPos = clipPos;
    local = vec2(0.0);
    rect = vec4(0.0);
    params = vec4(0.0);
    int r = int(floor(color.r * 255.0 + 0.5));
    int g = int(floor(color.g * 255.0 + 0.5));
    int b = int(floor(color.b * 255.0 + 0.5));
    int a = int(floor(color.a * 255.0 + 0.5));
    // dialog shadow quad: alpha 0x60..0x6F; chest or hidden main quad: model tag in green
    bool dialog = (a >> 4) == 6;
    if (!dialog && ((g & 15) != 13 || (b & 3) > 2)) {
        return false;
    }
    // only the skin's face quad of a player glyph: u and v each 8/64 or 16/64
    vec2 q = uv * 64.0;
    bool uLo = abs(q.x - 8.0) < 0.01;
    bool uHi = abs(q.x - 16.0) < 0.01;
    bool vLo = abs(q.y - 8.0) < 0.01;
    bool vHi = abs(q.y - 16.0) < 0.01;
    if (!(uLo || uHi) || !(vLo || vHi)) {
        return false;
    }
    if (!dialog && (b & 3) == 2) {
        // the main quad of a dialog glyph: its shadow draws the model, the face is hidden
        outPos = vec4(-4.0 * clipPos.w, -4.0 * clipPos.w, clipPos.z, clipPos.w);
        return true;
    }
    float W = 2.0 / abs(projMat[0][0]);
    float H = 2.0 / abs(projMat[1][1]);
    float Wi = ceil(W - 0.01);
    float Hi = ceil(H - 0.01);
    vec2 corner = vec2(uHi ? 1.0 : 0.0, vHi ? 1.0 : 0.0);
    // top-left of the glyph's main quad (a shadow quad sits 1 px right and down of it)
    vec2 glyph = vec2((clipPos.x / clipPos.w - projMat[3][0]) / projMat[0][0],
                      (clipPos.y / clipPos.w - projMat[3][1]) / projMat[1][1]) - corner * 8.0
                 - (dialog ? vec2(1.0) : vec2(0.0));
    vec2 origin;
    vec2 size;
    int role;
    int slim;
    if (dialog) {
        int lines = (a & 15) + 4;
        int dx = r >= 128 ? r - 256 : r;
        int bodyBelow = g | ((b & 1) << 8);
        slim = (b >> 1) & 1;
        role = (b >> 2) & 1;
        int line = b >> 3;
        size = vec2(6.0 * float(lines), 9.0 * float(lines));
        origin = vec2(floor(Wi * 0.5) + 4.0 * float(dx),
                      clamp(Hi - float(bodyBelow), 33.0, 63.0) + 4.0 + 9.0 * float(line));
        if (origin.x < 0.0 || origin.y < 0.0 || origin.x + size.x > Wi || origin.y + size.y > Hi) {
            return false;
        }
    } else {
        role = b & 3;
        slim = (g >> 4) & 1;
        int col = r >> 4;
        int width = (r & 15) + 1;
        int row = g >> 5;
        int height = (b >> 5) + 1;
        int rows = ((b >> 2) & 7) + 1;
        if (col + width > 9 || row + height > rows || rows > 6) {
            return false;
        }
        origin = vec2(floor((Wi - 176.0) * 0.5) + 7.0 + 18.0 * float(col),
                      floor((Hi - float(114 + 18 * rows)) * 0.5) + 17.0 + 18.0 * float(row));
        size = vec2(18.0 * float(width), 18.0 * float(height));
    }
    vec2 mouse = origin + size * 0.5;
    if (role == 1) {
        // tooltip at (mouse.x + 12, mouse.y - 12), glyph top 1 px above the line; flipped left at the right edge
        mouse = vec2(glyph.x > Wi - 7.99 ? glyph.x + 20.0 : glyph.x - 12.0, glyph.y + 13.0);
    }
    if (dialog) {
        // Fading text (chat, titles) runs through alpha 0x60..0x6F too, so any player head in it reads as a
        // dialog shadow for a frame or two. A real one also sits where the kit puts it: the still glyph on the
        // box's first line at the box's left edge (top 1 px above the line), the tracking glyph's cursor within
        // one box size of the box. Anything else is hidden, not drawn as text or as a model.
        bool placed = role == 0
            ? all(lessThanEqual(abs(glyph - origin + vec2(0.0, 1.0)), vec2(3.0)))
            : all(greaterThanEqual(mouse, origin - size)) && all(lessThanEqual(mouse, origin + 2.0 * size));
        if (!placed) {
            outPos = vec4(-4.0 * clipPos.w, -4.0 * clipPos.w, clipPos.z, clipPos.w);
            return true;
        }
    }
    vec2 p = origin + corner * size;
    outPos = vec4((projMat[0][0] * p.x + projMat[3][0]) * clipPos.w,
                  (projMat[1][1] * p.y + projMat[3][1]) * clipPos.w,
                  clipPos.z, clipPos.w);
    local = corner * size;
    rect = vec4(size, mouse - origin);
    params = vec4(float(role + 1), float(slim), gameTime * 24000.0, 0.0);
    return true;
}
"""

# Fragment side: the viewport panel and the ray-marched player model (orthographic, vanilla
# PlayerModel boxes and skin UVs, vanilla GUI entity lighting). Space: x right, y down, z into
# the screen, model units (1/16 block); the model faces -z. Opaque output.
PM_FS = """\
vec3 pmRotX(vec3 p, float a) {
    float c = cos(a);
    float s = sin(a);
    return vec3(p.x, p.y * c + p.z * s, -p.y * s + p.z * c);
}

vec3 pmRotY(vec3 p, float a) {
    float c = cos(a);
    float s = sin(a);
    return vec3(p.x * c - p.z * s, p.y, p.x * s + p.z * c);
}

vec3 pmRotZ(vec3 p, float a) {
    float c = cos(a);
    float s = sin(a);
    return vec3(p.x * c - p.y * s, p.x * s + p.y * c, p.z);
}

// look = (body yaw, whole-model pitch about model y 8); rot = part rotation (x, then y, then z)
vec3 pmToScreen(vec3 v, vec3 rot, vec2 look) {
    return pmRotX(pmRotY(pmRotZ(pmRotY(pmRotX(v, rot.x), rot.y), rot.z), look.x), look.y);
}

float pmCell(float f, float n) {
    return min(floor(clamp(f, 0.0, 1.0) * n), n - 1.0);
}

// skin texel of the face hit at local point h: axis 0/1/2 = x/y/z, side -1/+1 = the face's outward normal
vec4 pmTexel(sampler2D skin, vec3 h, int axis, float side, vec3 lo, vec3 hi, vec3 sz, vec2 tex) {
    vec3 f = (h - lo) / (hi - lo);
    vec2 uv;
    if (axis == 2) {
        uv = side < 0.0 ? vec2(tex.x + sz.z + pmCell(f.x, sz.x), tex.y + sz.z + pmCell(f.y, sz.y))
                        : vec2(tex.x + 2.0 * sz.z + sz.x + pmCell(1.0 - f.x, sz.x), tex.y + sz.z + pmCell(f.y, sz.y));
    } else if (axis == 0) {
        uv = side < 0.0 ? vec2(tex.x + pmCell(1.0 - f.z, sz.z), tex.y + sz.z + pmCell(f.y, sz.y))
                        : vec2(tex.x + sz.z + sz.x + pmCell(f.z, sz.z), tex.y + sz.z + pmCell(f.y, sz.y));
    } else {
        uv = side < 0.0 ? vec2(tex.x + sz.z + pmCell(f.x, sz.x), tex.y + pmCell(1.0 - f.z, sz.z))
                        : vec2(tex.x + sz.z + sz.x + pmCell(f.x, sz.x), tex.y + pmCell(1.0 - f.z, sz.z));
    }
    return texelFetch(skin, ivec2(uv), 0);
}

// vanilla Lighting.Entry.ENTITY_IN_UI with minecraft_mix_light (here z points into the screen)
float pmLight(vec3 n) {
    vec3 l0 = vec3(0.2, -1.0, -1.0) * 0.7001400420;
    vec3 l1 = vec3(-0.2, -1.0, 0.0) * 0.9805806757;
    return min(1.0, 0.4 + 0.6 * (max(dot(n, l0), 0.0) + max(dot(n, l1), 0.0)));
}

int pmAxis(vec3 t, float v) {
    return t.x == v ? 0 : (t.y == v ? 1 : 2);
}

// Ray (o, d) in part space against the box lo..hi (inflated for an outer layer); keeps the nearest
// opaque hit. An outer-layer texel with alpha < 0.5 lets the ray through to the box's far inner face.
void pmBox(sampler2D skin, vec3 o, vec3 d, vec3 lo, vec3 hi, vec3 sz, vec2 tex, bool outer, mat3 toScreen,
           inout float bestT, inout vec3 best) {
    vec3 dd = vec3(abs(d.x) < 1e-6 ? 1e-6 : d.x, abs(d.y) < 1e-6 ? 1e-6 : d.y, abs(d.z) < 1e-6 ? 1e-6 : d.z);
    vec3 t0 = (lo - o) / dd;
    vec3 t1 = (hi - o) / dd;
    vec3 tmin = min(t0, t1);
    vec3 tmax = max(t0, t1);
    float tn = max(max(tmin.x, tmin.y), tmin.z);
    float tf = min(min(tmax.x, tmax.y), tmax.z);
    if (tn > tf || tn >= bestT) {
        return;
    }
    int a = pmAxis(tmin, tn);
    float side = dd[a] > 0.0 ? -1.0 : 1.0;
    vec4 c = pmTexel(skin, o + d * tn, a, side, lo, hi, sz, tex);
    vec3 n = vec3(0.0);
    if (!outer || c.a >= 0.5) {
        n[a] = side;
        bestT = tn;
        best = c.rgb * pmLight(toScreen * n);
        return;
    }
    if (tf >= bestT) {
        return;
    }
    a = pmAxis(tmax, tf);
    side = dd[a] > 0.0 ? 1.0 : -1.0;
    c = pmTexel(skin, o + d * tf, a, side, lo, hi, sz, tex);
    if (c.a >= 0.5) {
        n[a] = side;
        bestT = tf;
        best = c.rgb * pmLight(toScreen * n);
    }
}

// One model part: pivot and rotation, its base box (lo, size, skin offset) and outer box (skin offset, growth).
void pmPart(sampler2D skin, vec3 so, vec3 sd, vec2 look, vec3 pivot, vec3 rot, vec3 lo, vec3 sz,
            vec2 tex, vec2 outerTex, float grow, inout float bestT, inout vec3 best) {
    mat3 m = mat3(pmToScreen(vec3(1.0, 0.0, 0.0), rot, look),
                  pmToScreen(vec3(0.0, 1.0, 0.0), rot, look),
                  pmToScreen(vec3(0.0, 0.0, 1.0), rot, look));
    vec3 centre = vec3(0.0, 8.0, 0.0);
    vec3 ps = centre + pmToScreen(pivot - centre, vec3(0.0), look);
    mat3 mt = transpose(m);
    vec3 o = mt * (so - ps);
    vec3 d = mt * sd;
    pmBox(skin, o, d, lo, lo + sz, sz, tex, false, m, bestT, best);
    pmBox(skin, o, d, lo - grow, lo + sz + grow, sz, outerTex, true, m, bestT, best);
}

vec4 playerModelColor(sampler2D skin, vec2 local, vec4 rect, vec4 params) {
    vec2 size = rect.xy;
    bool left = local.x < 1.0;
    bool top = local.y < 1.0;
    bool right = local.x >= size.x - 1.0;
    bool bottom = local.y >= size.y - 1.0;
    // the vanilla inventory's entity box: black, 1 px bevel
    if ((top && right) || (bottom && left)) {
        return vec4(vec3(139.0 / 255.0), 1.0);
    }
    if (top || left) {
        return vec4(vec3(55.0 / 255.0), 1.0);
    }
    if (bottom || right) {
        return vec4(1.0);
    }
    vec2 c = size * 0.5;
    float k = max(0.25, min((size.y - 4.0) / 33.0, (size.x - 4.0) / 20.0));
    float deg20 = 20.0 * 0.0174532925;
    vec2 look = vec2(atan((rect.z - c.x) / 40.0), atan((c.y - rect.w) / 40.0)) * deg20;
    float t = params.z;
    float swayZ = cos(t * 0.09) * 0.05 + 0.05;
    float swayX = sin(t * 0.067) * 0.05;
    bool slim = params.y > 0.5;
    float arm = slim ? 3.0 : 4.0;

    vec3 so = vec3((local - c) / k + vec2(0.0, 8.0), -64.0);
    vec3 sd = vec3(0.0, 0.0, 1.0);
    float bestT = 1e9;
    vec3 best = vec3(0.0);
    // head: relative yaw and pitch equal to the body's
    pmPart(skin, so, sd, look, vec3(0.0), vec3(look.y, look.x, 0.0), vec3(-4.0, -8.0, -4.0), vec3(8.0),
           vec2(0.0, 0.0), vec2(32.0, 0.0), 0.5, bestT, best);
    pmPart(skin, so, sd, look, vec3(0.0), vec3(0.0), vec3(-4.0, 0.0, -2.0), vec3(8.0, 12.0, 4.0),
           vec2(16.0, 16.0), vec2(16.0, 32.0), 0.25, bestT, best);
    // arms: AnimationUtils.bobArms (vanilla xRot is the opposite sense of pmRotX)
    pmPart(skin, so, sd, look, vec3(-5.0, 2.0, 0.0), vec3(-swayX, 0.0, swayZ), vec3(slim ? -2.0 : -3.0, -2.0, -2.0),
           vec3(arm, 12.0, 4.0), vec2(40.0, 16.0), vec2(40.0, 32.0), 0.25, bestT, best);
    pmPart(skin, so, sd, look, vec3(5.0, 2.0, 0.0), vec3(swayX, 0.0, -swayZ), vec3(-1.0, -2.0, -2.0),
           vec3(arm, 12.0, 4.0), vec2(32.0, 48.0), vec2(48.0, 48.0), 0.25, bestT, best);
    pmPart(skin, so, sd, look, vec3(-1.9, 12.0, 0.0), vec3(0.0), vec3(-2.0, 0.0, -2.0), vec3(4.0, 12.0, 4.0),
           vec2(0.0, 16.0), vec2(0.0, 32.0), 0.25, bestT, best);
    pmPart(skin, so, sd, look, vec3(1.9, 12.0, 0.0), vec3(0.0), vec3(-2.0, 0.0, -2.0), vec3(4.0, 12.0, 4.0),
           vec2(16.0, 48.0), vec2(0.0, 48.0), 0.25, bestT, best);
    return vec4(best, 1.0);
}
"""

# --------------------------------------------------------------------------------------------
# Shared onboarding scene GLSL (contract: SovereignHelp/docs/ONBOARDING.md, "Pack scene contract")
# --------------------------------------------------------------------------------------------

# Vertex side. Call only for the GUI's orthographic projection, before the player model and hudPin.
# A scene glyph is recognised by all of: colour #5A S9 PP (scene S <= 6; or that colour's default shadow),
# a UV at exactly 0 or 1 of the atlas page (FontTexture insets 0.01 texel) and the magic texel at
# (255, 255) of that page, which only scene_texture.py's 256x256 image has. The colour test comes first, so
# ordinary text never samples anything. The quad is mapped to the whole screen (the right third when
# the glyph is not at the top, i.e. in a tooltip); the shadow quad is collapsed. Returns false,
# changing nothing, for every other vertex.
#   pos   smooth: position from the screen centre, in screen heights, y down
#   view  flat: (aspect, one framebuffer pixel, half width of the dialog column, hover)
#   info  flat: (1 + scene, parameter byte, GameTime, alpha); info.x == 0 means "not a scene"
SC_VS = """\
bool sceneVertex(vec4 clipPos, vec4 color, vec2 uv, sampler2D page, vec2 screenSize, mat4 projMat, float gameTime,
                 out vec4 outPos, out vec2 pos, out vec4 view, out vec4 info) {
    outPos = clipPos;
    pos = vec2(0.0);
    view = vec4(0.0);
    info = vec4(0.0);
    ivec3 c = ivec3(floor(color.rgb * 255.0 + 0.5));
    bool front = c.r == 90 && (c.g & 15) == 9 && c.g <= 137;
    bool shadow = c.r == 22 && (c.g & 3) == 2 && c.g <= 34 && c.b <= 63;
    if (!front && !shadow) {
        return false;
    }
    vec2 q = uv * 256.0;
    bvec2 lo = lessThan(abs(q), vec2(0.02));
    bvec2 hi = lessThan(abs(q - 256.0), vec2(0.02));
    if (!(lo.x || hi.x) || !(lo.y || hi.y)) {
        return false;
    }
    ivec4 magic = ivec4(floor(texelFetch(page, ivec2(255), 0) * 255.0 + 0.5));
    // scenes 0..6 live on the scene page, 7 and 8 on the Signal pages (one more in blue)
    bool signal = (shadow ? c.g : c.g / 4) >= 30;
    if (magic != ivec4(195, 90, signal ? 159 : 158, 255)) {
        return false;
    }
    if (shadow) {
        outPos = vec4(-4.0 * clipPos.w, -4.0 * clipPos.w, clipPos.z, clipPos.w);
        return true;
    }
    float W = 2.0 / abs(projMat[0][0]);
    float H = 2.0 / abs(projMat[1][1]);
    vec2 corner = vec2(hi.x ? 1.0 : 0.0, hi.y ? 1.0 : 0.0);
    if (signal) {
        // always the whole screen; pos is in GUI px from the top left and the parameter says what is hovered
        pos = vec2(W, H) * corner;
        outPos = vec4((projMat[0][0] * pos.x + projMat[3][0]) * clipPos.w,
                      (projMat[1][1] * pos.y + projMat[3][1]) * clipPos.w,
                      clipPos.z, clipPos.w);
        view = vec4(W, H, H / max(screenSize.y, 1.0), 0.0);
        info = vec4(float((c.g >> 4) + 1), float(c.b), gameTime, color.a);
        return true;
    }
    // a dialog title puts the quad's top at GUI y 0 (ascent 18); a tooltip puts it at the cursor, lower down
    float top = (clipPos.y / clipPos.w - projMat[3][1]) / projMat[1][1] - corner.y * 256.0;
    float hover = top > 6.0 ? 1.0 : 0.0;
    float left = hover > 0.5 ? W * (2.0 / 3.0) : 0.0;
    vec2 p = vec2(mix(left, W, corner.x), H * corner.y);
    outPos = vec4((projMat[0][0] * p.x + projMat[3][0]) * clipPos.w,
                  (projMat[1][1] * p.y + projMat[3][1]) * clipPos.w,
                  clipPos.z, clipPos.w);
    pos = (p - vec2(W, H) * 0.5) / H;
    view = vec4(W / H, 1.0 / max(screenSize.y, 1.0), 160.0 / H, hover);
    info = vec4(float((c.g >> 4) + 1), float(c.b), gameTime, color.a);
    return true;
}
"""

# Signal screens (contract: SovereignHelp/docs/ONBOARDING.md). p is in GUI px from the top left; view is (GUI
# width, GUI height, GUI px per framebuffer px). The pages hold distance fields (signal_texture.py). Clicks and
# hovers belong to the dialog body, so whatever can be clicked is placed from sgBodyTop: a body of SG_LINES
# lines above a footer with an exit button. The hover version of a screen is the same glyph in a tooltip, drawn
# over everything (which also hides the text tooltip's own box); it is transparent wherever a vanilla widget
# shows (footer bar, warning button).
SG_FS = """\
const vec3 SG_INK = vec3(14.0, 11.0, 22.0) / 255.0;
const vec3 SG_BLUE = vec3(43.0, 43.0, 255.0) / 255.0;
const vec3 SG_LAGOON = vec3(0.0, 196.0, 167.0) / 255.0;
const vec3 SG_RED = vec3(255.0, 59.0, 31.0) / 255.0;
const vec3 SG_YELLOW = vec3(217.0, 242.0, 28.0) / 255.0;
const vec3 SG_R = vec3(1.0, 0.0, 0.0);
const vec3 SG_G = vec3(0.0, 1.0, 0.0);
const vec3 SG_B = vec3(0.0, 0.0, 1.0);

// top of the first of 18 body lines: header 33, footer 33, 4 px of padding, 30 px of slack when there is room
float sgBodyTop(float H) {
    return clamp(H - 203.0, 33.0, 63.0) + 4.0;
}

float sgFetch(sampler2D page, ivec2 t, vec3 plane) {
    return dot(texelFetch(page, t, 0).rgb, plane);
}

// bilinear read inside the cell (256 wide, `rows` high, from `row`); t in texels from the cell's corner
float sgRead(sampler2D page, vec3 plane, vec2 t, int row, int rows) {
    t = clamp(t, vec2(0.5), vec2(255.5, float(rows) - 0.5)) - 0.5;
    ivec2 i = ivec2(floor(t));
    vec2 f = t - vec2(i);
    ivec2 j = min(i + 1, ivec2(255, rows - 1));
    return mix(mix(sgFetch(page, ivec2(i.x, row + i.y), plane), sgFetch(page, ivec2(j.x, row + i.y), plane), f.x),
               mix(sgFetch(page, ivec2(i.x, row + j.y), plane), sgFetch(page, ivec2(j.x, row + j.y), plane), f.x), f.y);
}

// coverage of a field value; `texels` per framebuffer pixel
float sgEdge(float v, float texels) {
    return clamp(0.5 + (v * 255.0 - 128.0) / 127.0 * 4.0 / texels, 0.0, 1.0);
}

// A string: q in GUI px from the left end of its baseline box (bottom of the cell), `scale` texels per GUI px.
float sgText(sampler2D page, vec3 plane, vec2 q, float scale, float px, int row, int rows, int chunks) {
    vec2 t = vec2(q.x * scale + 4.0, q.y * scale + float(rows) - 4.0);
    float wide = 256.0 + 248.0 * float(chunks - 1);
    if (t.x < 0.0 || t.y < 0.0 || t.x >= wide || t.y >= float(rows)) {
        return 0.0;
    }
    if (chunks > 1 && t.x >= 252.0) {
        t.x -= 248.0;
        row += rows;
    }
    return sgEdge(sgRead(page, plane, t, row, rows), scale * px);
}

// a slab from x0 to x1 (at its middle height) between y0 and y1, leaning right by `lean` per px
float sgSlab(vec2 p, float x0, float x1, float y0, float y1, float lean, float px) {
    float x = p.x + (p.y - 0.5 * (y0 + y1)) * lean;
    return scCover(max(max(x0 - x, x - x1), max(y0 - p.y, p.y - y1)), px);
}

vec3 sgQuarters(vec2 d) {
    float a = fract((atan(d.x, -d.y) - 0.2094) / SC_TAU);
    return a < 84.0 / 360.0 ? SG_YELLOW : a < 168.0 / 360.0 ? SG_RED : a < 270.0 / 360.0 ? SG_BLUE : SG_LAGOON;
}

// the halftone Earth; q from the centre in radii, y down. Dots sit still on the screen and the map turns below.
float sgGlobe(sampler2D page, vec2 q, float px, float time) {
    const vec2 CELL = vec2(0.0215, 0.0215 * 1.7320508);
    float best = 0.0;
    for (int k = 0; k < 2; k++) {
        vec2 shift = float(k) * 0.5 * CELL;
        vec2 c = (floor((q - shift) / CELL) + 0.5) * CELL + shift;
        float r2 = dot(c, c);
        if (r2 > 0.965) {
            continue;
        }
        vec3 n = vec3(c.x, -c.y, sqrt(1.0 - r2));
        const float CL = 0.9336;  // the view looks down from 21 degrees north
        const float SL = 0.3584;
        vec3 m = vec3(n.x, n.y * CL + n.z * SL, n.z * CL - n.y * SL);
        float lon = atan(m.x, m.z) + 0.30 - SC_TAU * scCyc(time, 4.0);
        float lat = asin(clamp(m.y, -1.0, 1.0));
        vec2 uv = vec2(fract(lon / SC_TAU + 0.5), 0.5 - lat / 3.14159265);
        float land = smoothstep(0.35, 0.65, scMap(page, uv, 0, 1.0).r);
        float light = clamp(dot(n, vec3(-0.35, 0.42, 0.84)), 0.0, 1.0);
        float size = mix(0.16, 0.40 + 0.20 * light, land) * CELL.x;
        best = max(best, scCover(length(q - c) - size, px) * mix(0.34, 1.0, land));
    }
    return best;
}

vec4 sgTitle(sampler2D page, vec2 p, vec4 view, vec4 info) {
    float px = view.z;
    float cx = view.x * 0.5;
    float T = sgBodyTop(view.y);
    bool hover = info.y > 0.5;
    float left = cx - 197.0;

    // the Start button: 100 x 28 over body lines 14..17
    float push = hover ? 5.0 : 0.0;
    float by = T + 130.0;
    float start = sgSlab(p, left + push, left + 100.0 + push, by, by + 28.0, 0.21, px);
    float word = sgText(page, SG_B, p - vec2(left + 29.0 + push, by + 21.0), 90.0 / 19.0, px, 0, 80, 1);
    vec3 button = hover ? mix(vec3(1.0), SG_INK, word) : mix(SG_INK, vec3(1.0), word);
    if (hover && (p.y >= view.y - 33.0 || (abs(p.x - cx - 5.0) < 13.0 && abs(p.y - 16.0) < 13.0))) {
        return vec4(0.0);  // the footer buttons and the warning button stay visible
    }

    vec2 centre = vec2(cx + 0.479 * view.y, 0.5 * view.y);
    float R = 0.452 * view.y;
    vec2 d = p - centre;
    float e = px * 0.25;
    vec3 col = 0.25 * (sgQuarters(d + vec2(e, e)) + sgQuarters(d + vec2(-e, e))
                     + sgQuarters(d + vec2(e, -e)) + sgQuarters(d - vec2(e, e)));
    float disc = scCover(length(d) - R, px);
    if (disc > 0.0) {
        col = mix(col, mix(SG_INK, vec3(1.0), sgGlobe(page, d / R, px / R, info.z)), disc);
    }
    col = mix(col, SG_INK, sgSlab(p, -1000.0, cx + 76.0, T + 12.0, T + 94.0, 0.21, px));
    col = mix(col, vec3(1.0), sgText(page, SG_G, p - vec2(left, T + 68.0), 122.0 / 54.0, px, 0, 128, 2));
    col = mix(col, vec3(1.0), sgText(page, SG_R, p - vec2(left + 1.0, T + 88.0), 24.0 / 11.5, px, 128, 38, 1));
    col = mix(col, vec3(1.0), sgSlab(p, -1000.0, cx - 40.0, T + 101.0, T + 123.0, 0.21, px));
    col = mix(col, SG_INK, sgText(page, SG_R, p - vec2(left, T + 117.0), 25.0 / 8.6, px, 166, 36, 2));
    col = mix(col, button, start);
    return vec4(col, info.w);
}

vec3 sgGround(int i) {
    return i == 0 ? SG_BLUE : i == 1 ? SG_LAGOON : i == 2 ? SG_RED : SG_YELLOW;
}

// left edge of column i from the centre; the hovered one (hot, or -1) is 1.6 units wide
float sgColumn(int i, int hot, float unit) {
    return -200.0 + unit * (float(i) + (hot >= 0 && i > hot ? 0.6 : 0.0));
}

// Parameter: bits 0..1 the poster (its page), bits 2..4 the hovered poster + 1 or 0, bits 5..6 its state
// (0 open, 1 finished, 2 not available). Each poster paints only its own column; the first one also paints the
// heading and the footer bar. Columns are 100 px of the 400 px body, skewed about its middle line.
vec4 sgPoster(sampler2D page, vec2 p, vec4 view, vec4 info) {
    const float LEAN = 0.14;
    int param = int(info.y + 0.5);
    int me = param & 3;
    int hot = ((param >> 2) & 7) - 1;
    int state = (param >> 5) & 3;
    float px = view.z;
    float cx = view.x * 0.5;
    float floorY = view.y - 33.0;
    float axis = sgBodyTop(view.y) + 81.0;

    if (p.y >= floorY) {
        return hot < 0 && me == 0 ? vec4(SG_INK, info.w) : vec4(0.0);
    }
    float x = p.x - cx + (p.y - axis) * LEAN;
    float unit = hot < 0 ? 100.0 : 400.0 / 4.6;
    if (p.y < 40.0) {
        // heading slab: the same in every version, with the dialog's warning button on it
        float slab = sgSlab(p, -1000.0, cx + 28.0, 5.0, 35.0, 0.21, px);
        float tag = sgSlab(p, cx + 40.0, cx + 152.0, 11.0, 29.0, 0.21, px);
        float over = max(slab, tag);
        if (me == 0 && over > 0.0 && (hot < 0 || over < 1.0)) {
            float a = sgText(page, SG_R, p - vec2(cx - 197.0, 29.0), 38.0 / 25.0, px, 212, 43, 1);
            float b = sgText(page, SG_G, p - vec2(cx + 48.0, 25.1), 23.0 / 9.3, px, 212, 43, 1);
            vec3 col = tag > 0.0 ? mix(vec3(1.0), SG_INK, b) : mix(SG_INK, vec3(1.0), a);
            // the soft edge blends with the column behind it, which leaves this pixel to the heading
            int under = 0;
            for (int i = 1; i < 4; i++) {
                under += x >= sgColumn(i, hot, unit) ? 1 : 0;
            }
            vec3 back = sgGround(under);
            back = hot >= 0 && under != hot ? mix(back, SG_INK, 0.30) : back;
            return vec4(mix(back, col, over), info.w);
        }
        if (over > 0.0) {
            return vec4(0.0);
        }
    }

    float x0 = sgColumn(me, hot, unit);
    float x1 = x0 + unit * (me == hot ? 1.6 : 1.0);
    // each column keeps the pixel centres from half a pixel left of its edge and blends that one pixel
    float halfPx = 0.5 * px;
    if ((me > 0 && x < x0 - halfPx) || (me < 3 && x >= x1 - halfPx)) {
        return vec4(0.0);
    }

    vec3 ground = sgGround(me);
    vec3 ink = me == 0 ? vec3(1.0) : SG_INK;
    vec3 col = ground;

    // text block, from the floor up; every line starts on the slanted edge
    float from = cx + x0 + 9.0;
    float textTop = floorY - 62.0;

    // the picture, in units of its SVG, filling the space above the text
    float h = min(textTop - 44.0, 165.0);
    float unitPx = 620.0 / h;
    float middle = (me == hot ? 0.5 : 0.56) * (x1 - x0) + x0;
    float drift = sin(SC_TAU * scCyc(info.z, 300.0) + float(me));
    vec2 q = vec2(p.x - cx - middle + (textTop - 0.5 * h - axis) * LEAN, p.y - textTop + h) * unitPx;
    q.x += me == 0 ? 440.0 : me == 1 ? 400.0 : me == 2 ? 440.0 : 470.0;
    vec2 body = q + vec2(0.0, me < 2 ? drift * 7.0 : 0.0);
    vec2 t = (body + vec2(45.0, 0.0)) * (256.0 / 930.0);
    float texels = unitPx * px * (256.0 / 930.0);
    if (t.x > 0.0 && t.x < 256.0 && t.y > 0.0 && t.y < 176.0) {
        float shape = sgEdge(sgRead(page, SG_R, t, 0, 176), texels);
        float white = sgEdge(sgRead(page, SG_G, t, 0, 176), texels);
        // dividing by the shape keeps ink out of an edge that white shares with the ground
        col = mix(col, mix(SG_INK, vec3(1.0), clamp(white / max(shape, 0.01), 0.0, 1.0)), shape);
    }
    if (me < 2 && q.y < 600.0) {
        float roll = SC_TAU * (q.x / 234.0 - scCyc(info.z, 240.0));
        col = mix(col, vec3(1.0), scCover((484.0 - 21.0 * sin(roll) - q.y) / unitPx, px));
        col = mix(col, SG_INK, scCover((542.0 - 17.0 * sin(roll) - q.y) / unitPx, px));
        col = mix(col, ground, scCover((596.0 - q.y) / unitPx, px));
    }

    float y = floorY - 42.0;
    col = mix(col, ink, sgText(page, SG_B, p - vec2(from - (y - axis) * LEAN, y), 45.0 / 14.2, px, 0, 60, 1));
    y = floorY - 31.0;
    vec2 at = p - vec2(from - (y - axis) * LEAN, y);
    float small = 26.0 / 9.6;
    float line = state == 0 ? sgText(page, SG_B, at, small, px, 60, 36, 1)
               : state == 1 ? sgText(page, SG_R, at, small, px, 176, 36, 1)
                            : sgText(page, SG_G, at, small, px, 176, 36, 1);
    col = mix(col, ink, line);
    if (me == hot) {
        y = floorY - 18.0;
        small = 28.0 / 8.4;
        col = mix(col, ink, sgText(page, SG_B, p - vec2(from - (y - axis) * LEAN, y), small, px, 96, 38, 2));
        y = floorY - 7.0;
        col = mix(col, ink, sgText(page, SG_B, p - vec2(from - (y - axis) * LEAN, y), small, px, 172, 38, 2));
    }
    if (state > 0) {
        col = mix(vec3(dot(col, vec3(0.30, 0.55, 0.15))), col, 0.25);
    }
    if (hot >= 0 && me != hot) {
        col = mix(col, SG_INK, 0.30);
    }
    if (me > 0 && x < x0 + halfPx) {
        vec3 back = sgGround(me - 1);
        back = hot >= 0 && me - 1 != hot ? mix(back, SG_INK, 0.30) : back;
        col = mix(back, col, (x - x0) / px + 0.5);
    }
    return vec4(col, info.w);
}
"""

# Fragment side. Coordinates: p from the screen centre in screen heights, y down. Every animation is an
# integer number of cycles per GameTime day (24000 ticks = 1200 s), so the wrap is seamless. No
# derivatives and no filtered sampling: the map is read with texelFetch.
SC_FS = """\
const float SC_TAU = 6.28318530718;

// fract of an integer number of cycles over the 1200 s GameTime day
float scCyc(float time, float cycles) {
    return fract(time * cycles);
}

float scWave(float time, float cycles, float phase) {
    return sin(SC_TAU * fract(time * cycles) + phase);
}

float scHash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}

float scNoise(vec2 p) {
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(scHash(i), scHash(i + vec2(1.0, 0.0)), f.x),
               mix(scHash(i + vec2(0.0, 1.0)), scHash(i + vec2(1.0, 1.0)), f.x), f.y);
}

float scFbm(vec2 p) {
    return 0.57 * scNoise(p) + 0.29 * scNoise(p * 2.13 + 7.1) + 0.14 * scNoise(p * 4.37 + 3.7);
}

// coverage of a signed distance (negative inside), one pixel wide
float scCover(float d, float px) {
    return clamp(0.5 - d / px, 0.0, 1.0);
}

float scBox(vec2 p, vec2 b) {
    vec2 d = abs(p) - b;
    return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
}

float scSegment(vec2 p, vec2 a, vec2 b) {
    vec2 pa = p - a;
    vec2 ba = b - a;
    return length(pa - ba * clamp(dot(pa, ba) / dot(ba, ba), 0.0, 1.0));
}

float scStars(vec2 p, float px, float time, float cell) {
    vec2 g = floor(p / cell);
    float h = scHash(g);
    if (h < 0.87) {
        return 0.0;
    }
    vec2 centre = (g + 0.2 + 0.6 * vec2(scHash(g + 17.3), scHash(g + 41.9))) * cell;
    float size = max(px * (0.7 + 1.1 * fract(h * 37.0)), 0.0007);
    float bright = 0.25 + 0.75 * pow(fract(h * 91.0), 3.0);
    // gentle twinkle, at most 0.25 Hz
    bright *= 0.85 + 0.15 * scWave(time, 60.0 + floor(h * 240.0), h * 50.0);
    float d = length(p - centre);
    return bright * (1.0 - smoothstep(size * 0.35, size * 1.3, d));
}

vec3 scSpace(vec2 p, float px, float time) {
    vec3 col = mix(vec3(0.016, 0.024, 0.055), vec3(0.030, 0.045, 0.095), clamp(p.y + 0.5, 0.0, 1.0));
    float band = exp(-7.0 * pow(p.y * 0.9 + p.x * 0.34 - 0.05, 2.0));
    float cloud = scFbm(p * 3.4 + 11.0);
    col += band * cloud * cloud * vec3(0.055, 0.050, 0.105);
    col += vec3(0.0, 0.022, 0.035) * smoothstep(0.45, 0.85, scFbm(p * 2.1 + 40.0));
    col += scStars(p, px, time, 0.034) * vec3(0.80, 0.85, 1.0);
    col += scStars(p + 3.17, px, time, 0.015) * 0.32 * (0.4 + band) * vec3(0.9, 0.88, 1.0);
    return col;
}

// bilinear by hand: x wraps, y stays inside the 128 rows that start at row0
vec3 scMap(sampler2D map, vec2 uv, int row0, float sharpen) {
    vec2 t = vec2(uv.x * 256.0, clamp(uv.y * 128.0, 0.5, 126.5)) - 0.5;
    ivec2 i = ivec2(floor(t));
    vec2 f = clamp((t - vec2(i) - 0.5) * sharpen + 0.5, 0.0, 1.0);
    int x0 = i.x & 255;
    int x1 = (i.x + 1) & 255;
    int y0 = row0 + i.y;
    vec3 a = texelFetch(map, ivec2(x0, y0), 0).rgb;
    vec3 b = texelFetch(map, ivec2(x1, y0), 0).rgb;
    vec3 c = texelFetch(map, ivec2(x0, y0 + 1), 0).rgb;
    vec3 d = texelFetch(map, ivec2(x1, y0 + 1), 0).rgb;
    return mix(mix(a, b, f.x), mix(c, d, f.x), f.y);
}

// noise on the map, periodic in u
float scMapNoise(vec2 uv, vec2 cells) {
    vec2 p = uv * cells;
    vec2 i = floor(p);
    vec2 f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    float x0 = mod(i.x, cells.x);
    float x1 = mod(i.x + 1.0, cells.x);
    return mix(mix(scHash(vec2(x0, i.y)), scHash(vec2(x1, i.y)), f.x),
               mix(scHash(vec2(x0, i.y + 1.0)), scHash(vec2(x1, i.y + 1.0)), f.x), f.y);
}

// The Earth over `col`: an orthographic ray against a sphere of radius R at `centre`; the point facing the
// viewer is (lat0, lon0); sun is the view-space light direction (x right, y up, z to the viewer).
vec3 scPlanet(sampler2D map, vec3 col, vec2 p, float px, vec2 centre, float R, float lat0, float lon0,
              vec3 sun, float time) {
    vec2 q = (p - centre) / R;
    q.y = -q.y;
    float r2 = dot(q, q);
    float r = sqrt(r2);
    float toSun = dot(q / max(r, 1e-4), sun.xy) * 0.5 + 0.5;
    if (r > 1.0) {
        float h = (r - 1.0) * R;
        float halo = exp(-h / (0.022 * R + 0.006)) * 0.75 + exp(-h / (0.13 * R)) * 0.22;
        return col + halo * (0.12 + 0.88 * toSun * toSun) * vec3(0.20, 0.46, 0.95)
             + vec3(0.25, 0.45, 0.8) * scCover(h - px, px * 2.0) * toSun * 0.4;
    }
    vec3 n = vec3(q, sqrt(1.0 - r2));
    float cl = cos(lat0);
    float sl = sin(lat0);
    vec3 m = vec3(n.x, n.y * cl + n.z * sl, n.z * cl - n.y * sl);
    float lat = asin(clamp(m.y, -1.0, 1.0));
    float lon = atan(m.x, m.z) + lon0;
    vec2 uv = vec2(fract(lon / SC_TAU + 0.5), 0.5 - lat / 3.14159265);

    vec3 day = scMap(map, uv, 0, 1.2);
    vec3 low = scMap(map, uv, 128, 1.0);
    float water = low.b;
    float grain = scMapNoise(uv, vec2(768.0, 384.0)) + 0.5 * scMapNoise(uv, vec2(1792.0, 896.0)) - 0.75;
    day *= 1.0 + grain * mix(0.16, 0.07, water);

    // clouds drift one extra turn per day relative to the ground
    vec2 cuv = vec2(fract(uv.x + scCyc(time, 1.0)), uv.y);
    float cloud = scMap(map, cuv, 128, 1.0).r;
    float puff = scMapNoise(cuv, vec2(128.0, 64.0)) * 0.65 + scMapNoise(cuv, vec2(384.0, 192.0)) * 0.35;
    float polar = 1.0 - smoothstep(0.95, 1.30, abs(lat));
    cloud = smoothstep(0.08, 0.95, cloud * (0.20 + 1.60 * puff)) * polar;
    float shadow = scMap(map, cuv + vec2(0.006 * sun.x, -0.008 * sun.y), 128, 1.0).r * polar;

    float nl = dot(n, sun);
    float light = smoothstep(-0.14, 0.42, nl);
    vec3 lit = day * (0.10 + 0.98 * light) * (1.0 - 0.30 * shadow);
    vec3 halfway = normalize(sun + vec3(0.0, 0.0, 1.0));
    float gloss = max(dot(n, halfway), 0.0);
    lit += water * (1.0 - cloud) * light * (pow(gloss, 60.0) * 0.38 + pow(gloss, 8.0) * 0.07) * vec3(1.0, 0.92, 0.75);
    lit = mix(lit, vec3(0.93, 0.95, 0.98) * (0.05 + 0.98 * light), cloud * 0.88);
    // warm light along the terminator
    lit *= mix(vec3(1.0), vec3(1.18, 0.86, 0.66), smoothstep(0.35, 0.0, abs(nl - 0.08)) * 0.7);
    float dark = 1.0 - smoothstep(-0.18, 0.12, nl);
    vec3 night = day * vec3(0.045, 0.06, 0.12) + vec3(0.008, 0.012, 0.030);
    lit = mix(lit, max(lit, night), dark);
    float city = low.g * (0.55 + 0.9 * scMapNoise(uv, vec2(768.0, 384.0)));
    lit += vec3(1.0, 0.70, 0.34) * city * city * dark * (1.0 - 0.75 * cloud) * 1.7;

    float rim = 1.0 - n.z;
    lit = mix(lit, vec3(0.30, 0.58, 1.0) * (0.06 + light), clamp(rim * rim * rim * 0.95 + 0.05 * rim, 0.0, 1.0));
    float edge = clamp((1.0 - r) * R / px + 0.5, 0.0, 1.0);
    return mix(col + vec3(0.20, 0.46, 0.95) * (0.12 + 0.88 * toSun * toSun) * 0.9, lit, edge);
}

vec3 scEarth(sampler2D map, vec2 p, vec4 view, float time, float scene, float param) {
    float px = view.y;
    float A = view.x;
    vec3 col = scSpace(p, px, time);
    // the ground turns eastwards, four turns per day (300 s each)
    float spin = -SC_TAU * scCyc(time, 4.0);
    if (scene < 0.5) {
        vec2 centre = vec2(max(A * 0.5 - 0.30, 0.46), 0.03);
        return scPlanet(map, col, p, px, centre, 0.40, 0.33, spin + 0.2, normalize(vec3(0.62, 0.34, 0.66)), time);
    }
    if (scene < 1.5) {
        vec2 centre = vec2(0.0, 0.94);
        return scPlanet(map, col, p, px, centre, 0.82, 0.22, spin + 0.2, normalize(vec3(-0.83, 0.50, 0.24)), time);
    }
    // landing: North America, South America, Europe, Middle East, India, South East Asia, East Asia, Oceania
    int region = int(min(param, 7.0) + 0.5);
    vec2 at = region == 0 ? vec2(42.0, -98.0) : region == 1 ? vec2(-16.0, -60.0) : region == 2 ? vec2(48.0, 14.0)
            : region == 3 ? vec2(27.0, 44.0) : region == 4 ? vec2(21.0, 79.0) : region == 5 ? vec2(4.0, 110.0)
            : region == 6 ? vec2(35.0, 116.0) : vec2(-26.0, 140.0);
    float R = 0.34;
    vec2 centre = vec2(max(A * 0.5 - 0.21, 0.54), 0.13);
    float sway = 0.05 * scWave(time, 60.0, 0.0);
    col = scPlanet(map, col, p, px, centre, R, radians(at.x) * 0.9, radians(at.y) + sway,
                   normalize(vec3(0.30, 0.34, 0.89)), time);
    // marker over the continent: a steady dot and a slow expanding ring (0.5 Hz)
    float sn = sin(radians(at.x) * 0.1);
    vec2 mark = centre + R * vec2(-sin(sway) * cos(radians(at.x)), -sn);
    float d = length(p - mark);
    float t = scCyc(time, 600.0);
    float ring = scCover(abs(d - 0.030 - 0.09 * t) - 0.0040, px) * (1.0 - t);
    float dot_ = scCover(d - 0.015, px) + scCover(abs(d - 0.030) - 0.0035, px);
    col = mix(col, vec3(0.02, 0.04, 0.08), scCover(d - 0.040, px) * 0.6);
    col = mix(col, vec3(1.0, 0.78, 0.25), clamp(dot_ + ring, 0.0, 1.0));
    return col;
}

// height of the open sea's swell (world units), and its slope
vec2 scSwell(vec2 w, float time, float fine) {
    vec2 slope = vec2(0.0);
    float a1 = dot(w, vec2(1.7, 3.1)) + SC_TAU * scCyc(time, 190.0);
    float a2 = dot(w, vec2(-4.3, 5.2)) + SC_TAU * scCyc(time, 310.0);
    float a3 = dot(w, vec2(9.0, 11.0)) + SC_TAU * scCyc(time, 520.0);
    float a4 = dot(w, vec2(-19.0, 17.0)) + SC_TAU * scCyc(time, 760.0);
    slope += vec2(1.7, 3.1) * cos(a1) * 0.022;
    slope += vec2(-4.3, 5.2) * cos(a2) * 0.011;
    slope += vec2(9.0, 11.0) * cos(a3) * 0.0050 * fine;
    slope += vec2(-19.0, 17.0) * cos(a4) * 0.0028 * fine * fine;
    return slope;
}

// corvette, bow to the left: q in ship lengths, waterline at y = 0, y up
float scCorvette(vec2 q) {
    // hull: raked bow, flat transom
    float hull = max(max(q.y - 0.052 - 0.018 * smoothstep(-0.2, -0.5, q.x), -q.y - 0.004),
                     max(-q.x - 0.50 + (0.06 - q.y) * 0.9, q.x - 0.47 - q.y * 0.3));
    float d = hull;
    d = min(d, scBox(q - vec2(0.02, 0.078), vec2(0.17, 0.028)));
    d = min(d, scBox(q - vec2(-0.045, 0.120), vec2(0.075, 0.022)));
    // mast, yard, radar
    d = min(d, scBox(q - vec2(0.0, 0.19), vec2(0.008, 0.075)));
    d = min(d, scBox(q - vec2(0.0, 0.215), vec2(0.050, 0.004)));
    d = min(d, scBox(q - vec2(0.0, 0.272), vec2(0.022, 0.007)));
    // funnel
    d = min(d, scBox(q - vec2(0.12 - (q.y - 0.13) * 0.25, 0.128), vec2(0.030, 0.032)));
    // fore gun: turret and barrel
    d = min(d, scBox(q - vec2(-0.29, 0.082), vec2(0.040, 0.018)));
    d = min(d, scSegment(q, vec2(-0.31, 0.090), vec2(-0.42, 0.104)) - 0.0065);
    // aft deckhouse and stern mast
    d = min(d, scBox(q - vec2(0.27, 0.068), vec2(0.055, 0.018)));
    d = min(d, scBox(q - vec2(0.42, 0.100), vec2(0.004, 0.048)));
    return d;
}

vec3 scSea(vec2 p, vec4 view, float time) {
    float px = view.y;
    float A = view.x;
    float horizon = 0.07;
    vec2 moon = vec2(A * 0.5 - 0.13, -0.29);
    vec3 col;
    if (p.y < horizon) {
        float h = clamp((horizon - p.y) / 0.6, 0.0, 1.0);
        col = mix(vec3(0.19, 0.38, 0.50), vec3(0.020, 0.042, 0.100), pow(h, 0.50));
        col += vec3(0.20, 0.14, 0.09) * exp(-(horizon - p.y) * 16.0) * exp(-pow((p.x - moon.x) * 1.4, 2.0));
        float wisps = smoothstep(0.50, 0.82, scFbm(vec2(p.x * 2.2 + 3.0 * 0.0, p.y * 11.0)));
        col = mix(col, vec3(0.09, 0.15, 0.24), wisps * 0.6 * smoothstep(0.0, 0.15, horizon - p.y));
        col += scStars(p, px, time, 0.04) * smoothstep(0.08, 0.35, horizon - p.y) * (1.0 - wisps) * vec3(0.8, 0.85, 1.0);
        float d = length(p - moon);
        col += vec3(0.95, 0.90, 0.76) * scCover(d - 0.042, px) * (0.85 + 0.15 * scNoise(p * 90.0));
        col += vec3(0.35, 0.40, 0.45) * exp(-d * 13.0) * 0.6;
        // a far coast
        float land = horizon - p.y - 0.035 * scFbm(vec2(p.x * 7.0, 2.0)) * smoothstep(0.1, -0.5, p.x);
        col = mix(col, vec3(0.045, 0.090, 0.145), scCover(land, px));
    } else {
        float depth = p.y - horizon;
        float z = 0.16 / (depth + 0.006);
        vec2 w = vec2(p.x * z, z);
        float fine = clamp(depth * 9.0, 0.0, 1.0);
        vec2 slope = scSwell(w, time, fine);
        float tilt = slope.y * 1.6;
        float fres = clamp(0.62 - depth * 1.25 + tilt * 1.4 + slope.x * 0.3, 0.0, 1.0);
        col = mix(vec3(0.008, 0.035, 0.062), vec3(0.11, 0.23, 0.33), fres);
        col += vec3(0.0, 0.030, 0.036) * clamp(tilt * 5.0, 0.0, 1.0);
        // glitter under the moon
        float spread = 0.025 + depth * 0.42;
        float path = exp(-pow((p.x - moon.x + slope.x * 0.25) / spread, 2.0));
        float sparkle = smoothstep(0.55, 0.95, scNoise(vec2(w.x * 26.0, w.y * 26.0 + scCyc(time, 1.0) * 1800.0)));
        col += vec3(0.80, 0.74, 0.55) * path * (0.10 + 0.75 * sparkle * clamp(0.5 + tilt * 6.0, 0.0, 1.0))
             * (1.0 - 0.5 * fine) * exp(-depth * 4.5);
        col = mix(col, vec3(0.17, 0.33, 0.43), exp(-depth * 34.0));
    }
    // the corvette steams slowly left and right of its station, rising on the swell
    float len = 0.56;
    float sx = max(A * 0.5 - 0.34, 0.50) + 0.11 * scWave(time, 4.0, 0.0);
    float line = horizon + 0.140 + 0.005 * scWave(time, 200.0, 0.0);
    float pitch = 0.016 * scWave(time, 170.0, 1.3);
    vec2 q = vec2(p.x - sx, line - p.y) / len;
    q = vec2(q.x - q.y * pitch, q.y + q.x * pitch);
    // reflection, broken by the swell
    if (q.y < 0.0) {
        float wob = 0.012 * scWave(time, 420.0, p.y * 190.0) + 0.008 * scWave(time, 650.0, p.y * 410.0 + p.x * 20.0);
        float mirror = scCorvette(vec2(q.x + wob * (-q.y * 9.0), -q.y * 1.15));
        col *= 1.0 - 0.55 * scCover(mirror * len, px * 3.0) * exp(q.y * 6.0);
        // wake
        float wake = exp(-pow(q.y * 55.0, 2.0)) * smoothstep(-0.55, 0.4, q.x) * exp(-max(q.x - 0.5, 0.0) * 2.5);
        col += vec3(0.30, 0.40, 0.45) * wake * (0.4 + 0.6 * scNoise(vec2(q.x * 40.0 - scCyc(time, 1.0) * 2400.0, q.y * 200.0)));
    }
    float ship = scCover(scCorvette(q) * len, px);
    vec3 hullCol = mix(vec3(0.008, 0.018, 0.034), vec3(0.040, 0.075, 0.115), smoothstep(0.0, 0.13, q.y));
    // moonlight along the upper edges
    hullCol += vec3(0.30, 0.38, 0.45) * ship * (1.0 - scCover(scCorvette(q + vec2(-0.004, 0.006)) * len, px));
    col = mix(col, hullCol, ship);
    // lit windows and masthead lamp
    vec2 wq = vec2(mod(q.x + 0.012, 0.042) - 0.021, q.y - 0.078);
    float windows = scCover(scBox(wq, vec2(0.006, 0.0045)) * len, px) * step(abs(q.x - 0.02), 0.14)
                  * step(0.3, scHash(vec2(floor((q.x + 0.012) / 0.042), 5.0)));
    col = mix(col, vec3(1.0, 0.76, 0.40), windows);
    vec2 lamp = q - vec2(0.0, 0.29);
    col += vec3(1.0, 0.55, 0.35) * exp(-length(lamp) * len * 320.0) * 0.8;
    return col;
}

vec3 scDusk(vec2 p, vec4 view, float time) {
    float px = view.y;
    float A = view.x;
    float horizon = 0.03;
    vec2 sun = vec2(-max(A * 0.5 - 0.17, 0.60), horizon - 0.105);
    float below = step(horizon, p.y);
    // the water mirrors the sky, bent by slow ripples
    vec2 s = p;
    float depth = max(p.y - horizon, 0.0);
    float ripple = 0.0;
    vec2 bob = vec2(max(A * 0.5 - 0.34, 0.46), 0.25 + 0.007 * scWave(time, 400.0, 0.0));
    float ringT = scCyc(time, 400.0);
    if (below > 0.5) {
        float z = 1.0 / (depth + 0.03);
        ripple = sin(z * 5.3 + p.x * z * 0.9 + SC_TAU * scCyc(time, 330.0)) * 0.55
               + sin(z * 9.1 - p.x * z * 2.3 + SC_TAU * scCyc(time, 470.0)) * 0.30
               + (scNoise(vec2(p.x * z * 3.0, z * 6.0 + scWave(time, 120.0, 0.0) * 2.0)) - 0.5) * 1.4;
        vec2 e = (p - vec2(bob.x, 0.262)) * vec2(1.0, 3.3);
        float d = length(e);
        float rings = sin(d * 130.0 - SC_TAU * ringT * 2.0) * exp(-d * 9.0) * smoothstep(0.012, 0.05, d);
        ripple += rings * 1.6;
        s = vec2(p.x + ripple * 0.010 * min(depth * 6.0, 1.0), horizon - depth * 0.85 + ripple * 0.012 * min(depth * 8.0, 1.0));
    }
    float h = clamp((horizon - s.y) / 0.56, 0.0, 1.0);
    vec3 col = mix(vec3(0.98, 0.50, 0.22), vec3(0.55, 0.22, 0.36), smoothstep(0.0, 0.28, h));
    col = mix(col, vec3(0.17, 0.11, 0.30), smoothstep(0.20, 0.62, h));
    col = mix(col, vec3(0.045, 0.045, 0.14), smoothstep(0.55, 1.0, h));
    float near = exp(-pow((s.x - sun.x) * 1.25, 2.0));
    col *= 0.62 + 0.38 * near;
    float streak = smoothstep(0.48, 0.80, scFbm(vec2(s.x * 2.6 + 9.0, s.y * 17.0)));
    col = mix(col, mix(vec3(0.20, 0.09, 0.20), vec3(0.96, 0.46, 0.30), near * (1.0 - h)), streak * 0.55 * smoothstep(0.03, 0.2, h));
    float ds = length(s - sun);
    col += vec3(1.0, 0.55, 0.25) * exp(-ds * 9.0) * 0.45;
    col = mix(col, vec3(1.0, 0.82, 0.52), scCover(ds - 0.070, px * (1.0 + 5.0 * below)));
    col += scStars(s, px, time, 0.045) * smoothstep(0.5, 0.9, h) * (1.0 - below) * vec3(0.8, 0.85, 1.0);
    // two ridges on the far shore
    float far = horizon - 0.030 - 0.085 * scFbm(vec2(s.x * 3.1 + 2.0, 1.0));
    col = mix(col, vec3(0.20, 0.09, 0.22), scCover(far - s.y, px));
    float firs = 0.022 * abs(fract(s.x * 46.0 + scHash(vec2(floor(s.x * 46.0), 3.0))) - 0.5);
    float ridge = horizon - 0.008 - 0.070 * scFbm(vec2(s.x * 5.0 + 31.0, 4.0)) * smoothstep(0.0, 0.55, abs(s.x - 0.1)) - firs;
    col = mix(col, vec3(0.055, 0.030, 0.085), scCover(ridge - s.y, px));
    if (below > 0.5) {
        col = mix(col, vec3(0.018, 0.022, 0.060), clamp(0.20 + depth * 1.25, 0.0, 0.85));
        col += vec3(0.50, 0.25, 0.18) * smoothstep(0.55, 1.2, ripple) * exp(-pow((p.x - sun.x) * 3.0, 2.0)) * 0.8;
        col *= 1.0 + 0.10 * ripple * min(depth * 5.0, 1.0);
    }
    // the angler's rod from the bottom right, bending towards the float
    vec2 butt = vec2(A * 0.5 + 0.02, 0.52);
    vec2 knee = vec2(mix(butt.x, bob.x, 0.42), 0.10);
    vec2 tip = vec2(bob.x + 0.10, -0.075 + 0.004 * scWave(time, 400.0, 0.6));
    float rod = min(scSegment(p, butt, knee) - 0.0075, scSegment(p, knee, tip) - 0.0032);
    float line = scSegment(p, tip, mix(tip, bob, 0.5) + vec2(-0.028, 0.02)) ;
    line = min(line, scSegment(p, mix(tip, bob, 0.5) + vec2(-0.028, 0.02), bob - vec2(0.0, 0.028)));
    col = mix(col, vec3(0.88, 0.70, 0.62), scCover(line - px * 0.55, px) * 0.75);
    col = mix(col, vec3(0.016, 0.010, 0.026), scCover(rod, px));
    // float: red cap, white body, dark stick, half in the water
    vec2 f = (p - bob) * 0.72;
    float body = scCover(length(f * vec2(1.0, 0.82)) - 0.017, px) * (1.0 - scCover(0.010 - f.y, px));
    col = mix(col, f.y < -0.002 ? vec3(0.95, 0.22, 0.16) : vec3(0.93, 0.90, 0.86), body);
    col = mix(col, vec3(0.95, 0.30, 0.18), scCover(scSegment(f, vec2(0.0, -0.016), vec2(0.0, -0.036)) - 0.0022, px));
    return col;
}

// one target board at c with radius r on a post
vec3 scTarget(vec3 col, vec2 p, float px, vec2 c, float r, float lit) {
    vec2 off = p - c;
    if (abs(off.x) > r * 1.15 || off.y < -r * 1.15 || off.y > r * 3.2) {
        return col;
    }
    float post = scBox(p - vec2(c.x, c.y + r * 2.0), vec2(r * 0.09, r * 1.1));
    col = mix(col, vec3(0.030, 0.030, 0.038), scCover(post, px));
    float d = length(p - c);
    float ring = floor(d / r * 5.0);
    vec3 face = mod(ring, 2.0) < 0.5 ? vec3(0.62, 0.11, 0.09) : vec3(0.70, 0.68, 0.62);
    face *= (0.46 + 0.36 * lit) * (1.0 - 0.35 * clamp((p.y - c.y) / r, -1.0, 1.0));
    col = mix(col, face, scCover(d - r, px));
    return mix(col, vec3(0.75, 0.70, 0.60) * 0.6, scCover(abs(d - r) - r * 0.035, px));
}

vec3 scRange(vec2 p, vec4 view, float time) {
    float px = view.y;
    float A = view.x;
    float horizon = 0.02;
    float side = max(A * 0.5 - 0.30, 0.45);
    vec3 col = mix(vec3(0.022, 0.032, 0.062), vec3(0.17, 0.145, 0.165), smoothstep(-0.5, horizon, p.y));
    if (p.y < 0.0) {
        col += scStars(p, px, time, 0.05) * smoothstep(0.0, -0.35, p.y) * 0.6;
    }
    // earth berm behind the targets
    float slopeLight = exp(-pow((abs(p.x) - side) * 2.6, 2.0));
    if (p.y > -0.20 && p.y <= horizon + px) {
        float berm = horizon - 0.11 - 0.07 * scFbm(vec2(p.x * 2.6, 7.0));
        vec3 earth = vec3(0.085, 0.062, 0.050) + vec3(0.11, 0.075, 0.040) * slopeLight * smoothstep(berm, horizon, p.y)
                   + 0.035 * scFbm(p * 38.0);
        col = mix(col, earth, scCover(berm - p.y, px));
    }
    if (p.y > horizon) {
        float depth = p.y - horizon;
        float z = 0.2 / (depth + 0.01);
        float x = p.x * z;
        col = vec3(0.090, 0.074, 0.062) * (0.75 + 0.5 * depth) + 0.022 * scNoise(vec2(x * 22.0, z * 22.0));
        col += vec3(0.11, 0.080, 0.045) * slopeLight * exp(-depth * 4.0);
        // lane lines in perspective
        float lane = abs(fract(x * 1.25 + 0.5) - 0.5) / 1.25 / z;
        col += vec3(0.22, 0.18, 0.11) * scCover(lane - 0.0022, px) * smoothstep(0.02, 0.2, depth);
    }
    // lamps over the berm
    for (int i = 0; i < 2; i++) {
        float lx = i == 0 ? -side - 0.17 : side + 0.17;
        col = mix(col, vec3(0.02), scCover(scBox(p - vec2(lx, -0.14), vec2(0.005, 0.18)), px));
        vec2 l = p - vec2(lx, -0.32);
        col += vec3(1.0, 0.82, 0.55) * (exp(-length(l) * 34.0) * 0.85 + exp(-length(l * vec2(1.0, 0.6)) * 6.0) * 0.11);
    }
    // roof edge of the firing line and its posts
    col = mix(col, vec3(0.022, 0.018, 0.018), scCover(p.y + 0.440, px));
    col = mix(col, vec3(0.085, 0.064, 0.048), scCover(abs(p.y + 0.440) - 0.004, px));
    vec2 strip = vec2(mod(p.x + 0.20, 0.40) - 0.20, p.y + 0.432);
    col += vec3(0.60, 0.45, 0.26) * (scCover(scBox(strip, vec2(0.055, 0.003)), px)
                                     + 0.16 * exp(-scBox(strip, vec2(0.055, 0.003)) * 55.0) * step(-0.004, strip.y));
    col = mix(col, vec3(0.022, 0.018, 0.018), scCover(abs(abs(p.x) - side - 0.36) - 0.022, px));
    // one shot a second, alternating sides; the muzzle flare fades over a quarter second
    float shots = time * 1200.0;
    float shot = mod(floor(shots), 1200.0);
    float age = fract(shots);
    float dir = mod(shot, 2.0) < 0.5 ? -1.0 : 1.0;
    float pick = mod(shot, 6.0);
    vec2 t0 = vec2(dir * side, 0.015);
    vec2 t1 = vec2(dir * (side + 0.24), -0.035);
    vec2 t2 = vec2(dir * (side - 0.20), -0.050);
    vec2 aim = pick < 2.0 ? t0 : pick < 4.0 ? t1 : t2;
    for (int i = 0; i < 2; i++) {
        float d_ = i == 0 ? -1.0 : 1.0;
        col = scTarget(col, p, px, vec2(d_ * (side + 0.24), -0.035), 0.050, 0.2);
        col = scTarget(col, p, px, vec2(d_ * (side - 0.20), -0.050), 0.036, 0.0);
        col = scTarget(col, p, px, vec2(d_ * side, 0.015), 0.096, 0.8);
    }
    vec2 hit = aim + (vec2(scHash(vec2(shot, 1.0)), scHash(vec2(shot, 2.0))) - 0.5) * 0.06;
    // earlier holes stay on the boards for a moment
    for (int i = 1; i < (abs(p.y + 0.015) < 0.11 ? 6 : 1); i++) {
        float old = mod(shot - float(i), 1200.0);
        float od = mod(old, 2.0) < 0.5 ? -1.0 : 1.0;
        float op = mod(old, 6.0);
        vec2 oa = op < 2.0 ? vec2(od * side, 0.015)
                : op < 4.0 ? vec2(od * (side + 0.24), -0.035) : vec2(od * (side - 0.20), -0.050);
        vec2 oh = oa + (vec2(scHash(vec2(old, 1.0)), scHash(vec2(old, 2.0))) - 0.5) * 0.06;
        col = mix(col, vec3(0.008), scCover(length(p - oh) - 0.0055, px));
    }
    vec2 muzzle = vec2(dir * (side - 0.10), 0.43);
    float flare = exp(-age * 9.0);
    // tracer: a short bright streak flying to the target in 0.12 s, leaving a faint trail
    float head = clamp(age / 0.12, 0.0, 1.0);
    vec2 a = mix(muzzle, hit, max(head - 0.45, 0.0));
    vec2 b = mix(muzzle, hit, head);
    float fly = 1.0 - smoothstep(0.12, 0.20, age);
    col += vec3(1.0, 0.72, 0.30) * fly * (scCover(scSegment(p, a, b) - 0.0022, px * 1.5)
                                          + 0.30 * exp(-scSegment(p, a, b) * 90.0));
    col += vec3(0.9, 0.55, 0.25) * exp(-scSegment(p, muzzle, hit) * 420.0) * 0.22 * exp(-age * 3.5) * head;
    // muzzle glow and impact spark
    vec2 m = p - muzzle;
    col += vec3(1.0, 0.66, 0.28) * flare * (exp(-length(m) * 22.0) * 0.75 + exp(-length(m) * 6.0) * 0.16);
    float since = max(age - 0.12, 0.0);
    vec2 k = p - hit;
    float star = exp(-length(k) * 120.0) + 0.6 * exp(-(abs(k.x) * 40.0 + abs(k.y) * 500.0))
               + 0.6 * exp(-(abs(k.y) * 40.0 + abs(k.x) * 500.0));
    col += vec3(1.0, 0.80, 0.45) * star * step(0.12, age) * exp(-since * 9.0);
    col = mix(col, vec3(0.008), scCover(length(k) - 0.0055, px) * step(0.12, age));
    return col;
}

// gear outline: teeth of depth 0.16 r around radius r, turned by angle, with spokes
float scGear(vec2 q, float r, float teeth, float angle) {
    float d = length(q);
    float a = atan(q.y, q.x) + angle;
    float tooth = clamp(cos(a * teeth) * 2.2 + 0.0, -1.0, 1.0);
    float outer = d - r * (1.0 + 0.085 * tooth);
    float hole = max(d - r * 0.70, -(d - r * 0.27));
    // five spokes
    float arm = abs(sin((a * 5.0) * 0.5)) * d - r * 0.11;
    hole = max(hole, arm);
    outer = max(outer, -hole);
    return max(outer, -(d - r * 0.10));
}

vec3 scGearPaint(vec3 col, vec2 p, float px, vec2 c, float r, float teeth, float angle, vec3 tone) {
    vec2 q = p - c;
    if (dot(q, q) > r * r * 1.5) {
        return col;
    }
    float d = scGear(q, r, teeth, angle);
    float lip = scGear(q + vec2(0.004, 0.006), r, teeth, angle);
    vec3 face = tone * (0.75 - 0.6 * q.y / r * 0.35) * (0.97 + 0.03 * sin(length(q) * 150.0));
    // light catches the upper left edge
    face += vec3(0.20, 0.13, 0.05) * scCover(-lip, px * 2.0);
    col = mix(col, vec3(0.012, 0.008, 0.008), scCover(scGear(q - vec2(0.012, 0.016), r, teeth, angle), px * 4.0) * 0.55);
    return mix(col, face, scCover(d, px));
}

vec3 scFactory(vec2 p, vec4 view, float time) {
    float px = view.y;
    float A = view.x;
    float side = A * 0.5;
    vec3 col = mix(vec3(0.055, 0.042, 0.078), vec3(0.50, 0.23, 0.095), smoothstep(-0.45, 0.22, p.y));
    col += vec3(0.20, 0.09, 0.02) * exp(-length((p - vec2(side - 0.45, 0.30)) * vec2(1.0, 1.4)) * 4.0);
    // smoke drifting over the roofs
    float smoke = scFbm(vec2(p.x * 3.0 - scCyc(time, 1.0) * 240.0, p.y * 4.5 + scWave(time, 40.0, 0.0) * 0.3));
    col = mix(col, vec3(0.25, 0.17, 0.17), smoothstep(0.45, 0.8, smoke) * 0.6 * smoothstep(0.1, -0.2, p.y));
    // back row: saw-tooth roofs and chimneys
    float cell = floor(p.x * 4.2);
    float inCell = fract(p.x * 4.2);
    float roof = 0.10 - 0.10 * scHash(vec2(cell, 8.0)) - 0.045 * inCell;
    col = mix(col, vec3(0.135, 0.070, 0.066), scCover(roof - p.y, px));
    float chimneyH = 0.10 + 0.14 * scHash(vec2(cell, 9.0));
    float chimney = scBox(vec2((inCell - 0.72) / 4.2, p.y - (0.06 - chimneyH * 0.5)), vec2(0.016, chimneyH));
    if (scHash(vec2(cell, 4.0)) > 0.45) {
        col = mix(col, vec3(0.105, 0.055, 0.056), scCover(chimney, px));
        // a slow warning lamp on top (0.5 Hz)
        vec2 tipAt = vec2((inCell - 0.72) / 4.2, p.y - (0.06 - chimneyH * 1.5 - 0.008));
        col += vec3(0.9, 0.18, 0.10) * exp(-length(tipAt) * 240.0) * (0.55 + 0.45 * scWave(time, 600.0, cell));
    }
    // front hall with lit windows
    float front = 0.23 - 0.05 * step(0.5, fract(p.x * 1.6 + 0.2));
    col = mix(col, vec3(0.045, 0.028, 0.032), scCover(front - p.y, px));
    vec2 wg = vec2(p.x / 0.052, (p.y - 0.265) / 0.062);
    vec2 wc = (fract(wg) - 0.5) * vec2(0.052, 0.062);
    float on = scHash(floor(wg) + 21.0);
    float bay = step(0.30, fract(p.x * 2.3 + 0.1));
    if (p.y > 0.265 && p.y < 0.45 && on > 0.30 && bay > 0.5) {
        float glow = 0.55 + 0.45 * fract(on * 13.0);
        col = mix(col, vec3(0.80, 0.46, 0.17) * glow, scCover(scBox(wc, vec2(0.011, 0.017)), px));
    }
    // two meshing gear trains (module r / teeth is equal, the small one turns 16/10 as fast)
    vec3 brass = vec3(0.50, 0.32, 0.13);
    vec3 iron = vec3(0.29, 0.23, 0.23);
    vec2 g1 = vec2(side - 0.16, 0.20);
    float turn = SC_TAU * scCyc(time, 30.0);
    vec2 g2 = g1 + 0.3575 * vec2(-0.797, -0.604);
    // direction from g1 to g2 is 3.79 rad: a tooth of the big gear meets a gap of the small one
    col = scGearPaint(col, p, px, g1, 0.22, 16.0, turn + 0.0, brass);
    col = scGearPaint(col, p, px, g2, 0.1375, 10.0, -turn * 1.6 + 0.5796 * 1.0, iron);
    vec2 g3 = vec2(-side + 0.12, -0.14);
    vec2 g4 = g3 + 0.26 * vec2(0.45, 0.893);
    col = scGearPaint(col, p, px, g3, 0.16, 14.0, -turn, iron);
    col = scGearPaint(col, p, px, g4, 0.1029, 9.0, turn * (14.0 / 9.0) + 0.2, brass);
    // sparks thrown from where the big gears meet: 14 of them, each on a 1.5 s loop
    vec2 origin = g1 + 0.22 * vec2(-0.797, -0.604);
    vec2 o = p - origin;
    col += vec3(1.0, 0.55, 0.18) * exp(-length(o) * 38.0) * (0.30 + 0.05 * scWave(time, 900.0, 0.0));
    if (dot(o, o) < 0.16) {
        for (int i = 0; i < 14; i++) {
            float fi = float(i);
            float t = fract(time * 800.0 + scHash(vec2(fi, 6.0)));
            float life = t * 1.5;
            float ang = -2.6 + 1.9 * scHash(vec2(fi, 2.0));
            float speed = 0.16 + 0.20 * scHash(vec2(fi, 3.0));
            vec2 v = vec2(cos(ang), sin(ang)) * speed;
            vec2 at = v * life + vec2(0.0, 0.22 * life * life);
            vec2 tail = at - (v + vec2(0.0, 0.44 * life)) * 0.05;
            float fade = (1.0 - t) * (1.0 - t);
            col += vec3(1.0, 0.70, 0.28) * fade * scCover(scSegment(o, tail, at) - 0.0014, px * 1.5);
        }
    }
    return col;
}

@SG_FS@
vec4 sceneColor(sampler2D map, vec2 p, vec4 view, vec4 info) {
    int scene = int(info.x + 0.5) - 1;
    if (scene == 7) {
        return sgTitle(map, p, view, info);
    }
    if (scene == 8) {
        return sgPoster(map, p, view, info);
    }
    float time = info.z;
    vec3 col;
    if (scene <= 1 || scene == 6) {
        col = scEarth(map, p, view, time, float(scene), info.y);
    } else if (scene == 2) {
        col = scSea(p, view, time);
    } else if (scene == 3) {
        col = scDusk(p, view, time);
    } else if (scene == 4) {
        col = scRange(p, view, time);
    } else {
        col = scFactory(p, view, time);
    }
    col = clamp(col, 0.0, 1.0);
    col *= 1.0 - 0.38 * smoothstep(0.45, 1.15, length(p * vec2(0.72, 1.0)));
    // The dialog column: soft-capped below 0.28 so white text keeps more than 7:1 contrast.
    float panel = 1.0 - smoothstep(view.z, view.z * 1.40, abs(p.x));
    vec3 calm = min(col, 0.15) + 0.14 * (1.0 - exp(-max(col - 0.15, 0.0) / 0.22));
    col = mix(col, calm, panel);
    // interleaved gradient noise against banding
    float grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    col += (grain - 0.5) / 255.0;
    float alpha = info.w;
    if (view.w > 0.5) {
        // tooltip version: 45 % in the right third, soft left edge, weaker over the dialog column
        float edge = smoothstep(view.x / 6.0, view.x / 6.0 + 0.10, p.x);
        alpha *= 0.45 * edge * (1.0 - 0.6 * panel);
    }
    return vec4(col, alpha);
}
"""

SC_FS = SC_FS.replace("@SG_FS@", SG_FS)

# --------------------------------------------------------------------------------------------
# Per-version shells
# --------------------------------------------------------------------------------------------

HEADER = """\
// SovereignMC boundary wall shader, port of vanilla {vanilla} ({version}).
// GENERATED by tools/generate/boundaries/boundary_shaders.py: edit the generator, not this file.
// A text_display background whose alpha byte is 5 is a boundary wall (contract:
// SovereignBoundaries/DESIGN.md); every other quad renders exactly like vanilla.
"""

HUD_HEADER = """\
// SovereignMC pinned HUD text, port of vanilla {vanilla} ({version}).
// GENERATED by tools/generate/boundaries/boundary_shaders.py: edit the generator, not this file.
// GUI text whose colour carries the HUD tag is drawn at a fixed size and pinned to a screen
// edge (contract: SovereignTinsel/docs/HUD_PIN.md). A GUI player-head glyph carrying the model tag
// becomes a 3D player model in a chest viewport (SovereignTinsel/docs/PLAYER_MODEL.md).
// The tagged onboarding glyph is stretched over the screen as an animated scene
// (SovereignHelp/docs/ONBOARDING.md, "Pack scene contract").
// Glyphs in the Patron tag colours are animated (aurora hue + wave, see the generator's PATRON_VS).
// All other text renders exactly like vanilla.
"""

# GUI text vertex shader, 1.21.8 - 26.1.2: GUI and world text share core/rendertype_text, so the
# GUI is recognised by its orthographic projection (ProjMat[2][3] is 0 there, -1 in the world).
# Placeholders: @HEADER@ @VERSION@ @LIGHT_INC@ @LIGHT@ @HUD_VS@
HUD_CLASSIC_VSH = """\
#version @VERSION@

@HEADER@
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
@LIGHT_INC@#moj_import <minecraft:globals.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV2;

uniform sampler2D Sampler0;
uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 vertexColor;
out vec2 texCoord0;
out vec2 pmLocal;
flat out vec4 pmRect;
flat out vec4 pmParams;
out vec2 scPos;
flat out vec4 scView;
flat out vec4 scInfo;

@HUD_VS@
@SC_VS@
@PM_VS@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
    vec4 hudColor = Color;
    pmLocal = vec2(0.0);
    pmRect = vec4(0.0);
    pmParams = vec4(0.0);
    scPos = vec2(0.0);
    scView = vec4(0.0);
    scInfo = vec4(0.0);
    if (abs(ProjMat[2][3]) < 1e-5
            && !sceneVertex(gl_Position, Color, UV0, Sampler0, ScreenSize, ProjMat, GameTime, gl_Position, scPos, scView, scInfo)
            && !playerModelVertex(gl_Position, Color, UV0, ProjMat, GameTime, gl_Position, pmLocal, pmRect, pmParams)) {
        if (!patronVertex(gl_Position, Color, ScreenSize, ProjMat, GameTime, gl_Position, hudColor)) {
            gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, hudColor);
        }
    }

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = hudColor * @LIGHT@;
    texCoord0 = UV0;
}
"""

# GUI text fragment shader, 1.21.8 - 26.1.2 (vanilla rendertype_text.fsh plus the player model).
# Placeholders: @HEADER@ @VERSION@ @PM_FS@
HUD_CLASSIC_FSH = """\
#version @VERSION@

@HEADER@
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec4 vertexColor;
in vec2 texCoord0;
in vec2 pmLocal;
flat in vec4 pmRect;
flat in vec4 pmParams;
in vec2 scPos;
flat in vec4 scView;
flat in vec4 scInfo;

out vec4 fragColor;

@PM_FS@
@SC_FS@
void main() {
    if (scInfo.x > 0.5) {
        fragColor = sceneColor(Sampler0, scPos, scView, scInfo) * vec4(1.0, 1.0, 1.0, ColorModulator.a);
        return;
    }
    if (pmParams.x > 0.5) {
        fragColor = playerModelColor(Sampler0, pmLocal, pmRect, pmParams);
        return;
    }
    vec4 color = texture(Sampler0, texCoord0) * vertexColor * ColorModulator;
    if (color.a < 0.1) {
        discard;
    }
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
"""

# 26.2: core/text is vanilla's, compiled with IS_GUI for the GUI pipelines.
HUD_V262_VSH = """\
#version 330

@HEADER@
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:sample_lightmap.glsl>
#endif

#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#ifdef IS_GUI
#moj_import <minecraft:globals.glsl>
#endif

in vec3 Position;
in vec4 Color;
in vec2 UV0;
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
in ivec2 UV2;
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
uniform sampler2D Sampler2;
out float sphericalVertexDistance;
out float cylindricalVertexDistance;
#endif

out vec4 vertexColor;
out vec2 texCoord0;
#ifdef IS_GUI
out vec2 pmLocal;
flat out vec4 pmRect;
flat out vec4 pmParams;
out vec2 scPos;
flat out vec4 scView;
flat out vec4 scInfo;
#endif

#ifdef IS_GUI
uniform sampler2D Sampler0;

@HUD_VS@
@SC_VS@
@PM_VS@
#endif

void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#elif defined(IS_GUI)
    vertexColor = Color;
    pmLocal = vec2(0.0);
    pmRect = vec4(0.0);
    pmParams = vec4(0.0);
    if (!sceneVertex(gl_Position, Color, UV0, Sampler0, ScreenSize, ProjMat, GameTime, gl_Position, scPos, scView, scInfo)
            && !playerModelVertex(gl_Position, Color, UV0, ProjMat, GameTime, gl_Position, pmLocal, pmRect, pmParams)) {
        if (!patronVertex(gl_Position, Color, ScreenSize, ProjMat, GameTime, gl_Position, vertexColor)) {
            gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, vertexColor);
        }
    }
#else
    vertexColor = Color;
#endif
    texCoord0 = UV0;
}
"""

# 26.2: vanilla core/text.fsh plus the player model in the GUI variants.
HUD_V262_FSH = """\
#version 330

@HEADER@
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#moj_import <minecraft:fog.glsl>
#endif

#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
in float sphericalVertexDistance;
in float cylindricalVertexDistance;
#endif

in vec4 vertexColor;
in vec2 texCoord0;
#ifdef IS_GUI
in vec2 pmLocal;
flat in vec4 pmRect;
flat in vec4 pmParams;
in vec2 scPos;
flat in vec4 scView;
flat in vec4 scInfo;
#endif

out vec4 fragColor;

#ifdef IS_GUI
@PM_FS@
@SC_FS@
#endif

void main() {
#ifdef IS_GUI
    if (scInfo.x > 0.5) {
        fragColor = sceneColor(Sampler0, scPos, scView, scInfo) * vec4(1.0, 1.0, 1.0, ColorModulator.a);
        return;
    }
    if (pmParams.x > 0.5) {
        fragColor = playerModelColor(Sampler0, pmLocal, pmRect, pmParams);
        return;
    }
#endif

#ifdef IS_GRAYSCALE
    vec4 texColor = texture(Sampler0, texCoord0).rrrr;
#else
    vec4 texColor = texture(Sampler0, texCoord0);
#endif

#ifdef IS_SEE_THROUGH
    vec4 color = texColor * vertexColor;
#else
    vec4 color = texColor * vertexColor * ColorModulator;
#endif
    if (color.a < 0.1) {
        discard;
    }

#ifdef IS_SEE_THROUGH
    fragColor = color * ColorModulator;
#elif defined(IS_GUI)
    fragColor = color;
#else
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
#endif
}
"""

# 1.21.8 - 1.21.11 (base) and 26.1 - 26.1.2: one vertex shader, one fragment shader.
# Placeholders: @HEADER@ @VERSION@ @LIGHT_INC@ @LIGHT@ @TEX0@ @WALL_VS@ @WALL_FS@
CLASSIC_VSH = """\
#version @VERSION@

@HEADER@
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
@LIGHT_INC@#moj_import <minecraft:globals.glsl>

in vec3 Position;
in vec4 Color;
in ivec2 UV2;

uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 vertexColor;
out vec4 wallLocal;
flat out vec4 wallParams;
flat out float wallCode;

@WALL_VS@
void main() {
    // corner order of the vanilla background quad: TL, BL, BR, TR (= DESIGN.md corner codes)
    vec3 wallPos;
    wallVertex(Color, Position, gl_VertexID % 4, GameTime, wallPos, wallLocal, wallParams, wallCode);
    gl_Position = ProjMat * ModelViewMat * vec4(wallPos, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * @LIGHT@;
}
"""

CLASSIC_FSH = """\
#version @VERSION@

@HEADER@
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec4 vertexColor;
@TEX0@in vec4 wallLocal;
flat in vec4 wallParams;
flat in float wallCode;

out vec4 fragColor;

@WALL_FS@
void main() {
    if (wallCode > 0.0) {
        vec4 wall = wallColor(wallLocal, wallParams, wallCode);
        if (wall.a < 0.004) {
            discard;
        }
        fragColor = wall;
        return;
    }
    vec4 color = vertexColor * ColorModulator;
    if (color.a < 0.1) {
        discard;
    }
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
"""

# 26.2: core/text_background with IS_SEE_THROUGH; the wall path only exists without it.
V262_VSH = """\
#version 330

@HEADER@
#ifndef IS_SEE_THROUGH
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:sample_lightmap.glsl>
#moj_import <minecraft:globals.glsl>
#endif

#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>

in vec3 Position;
in vec4 Color;
#ifndef IS_SEE_THROUGH
in ivec2 UV2;
uniform sampler2D Sampler2;
out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 wallLocal;
flat out vec4 wallParams;
flat out float wallCode;
#endif

out vec4 vertexColor;

#ifndef IS_SEE_THROUGH
@WALL_VS@
#endif

void main() {
#ifndef IS_SEE_THROUGH
    // corner order of the vanilla background quad: TL, BL, BR, TR (= DESIGN.md corner codes)
    vec3 wallPos;
    wallVertex(Color, Position, gl_VertexID % 4, GameTime, wallPos, wallLocal, wallParams, wallCode);
    gl_Position = ProjMat * ModelViewMat * vec4(wallPos, 1.0);
#else
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
#endif

#ifndef IS_SEE_THROUGH
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#else
    vertexColor = Color;
#endif
}
"""

V262_FSH = """\
#version 330

@HEADER@
#ifndef IS_SEE_THROUGH
#moj_import <minecraft:fog.glsl>
#endif

#moj_import <minecraft:dynamictransforms.glsl>

#ifndef IS_SEE_THROUGH
in float sphericalVertexDistance;
in float cylindricalVertexDistance;
in vec4 wallLocal;
flat in vec4 wallParams;
flat in float wallCode;
#endif

in vec4 vertexColor;

out vec4 fragColor;

#ifndef IS_SEE_THROUGH
@WALL_FS@
#endif

void main() {
#ifndef IS_SEE_THROUGH
    if (wallCode > 0.0) {
        vec4 wall = wallColor(wallLocal, wallParams, wallCode);
        if (wall.a < 0.004) {
            discard;
        }
        fragColor = wall;
        return;
    }
#endif

#ifdef IS_SEE_THROUGH
    vec4 color = vertexColor;
#else
    vec4 color = vertexColor * ColorModulator;
#endif
    if (color.a < 0.1) {
        discard;
    }

#ifdef IS_SEE_THROUGH
    fragColor = color * ColorModulator;
#else
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
#endif
}
"""

# 26.3: no text_background shader. The background is the font's white "effect" glyph drawn
# through core/text (colour texture, polygon-offset variant for non-see-through displays), so
# this file serves all text. The wall path only exists for the world, non-see-through,
# non-grayscale variants (the white glyph is a colour glyph) and keys on alpha byte 5.
# The effect quad is emitted BL, BR, TR, TL (BakedSheetGlyph.buildEffect), one step ahead of
# the 26.2 order. The corner is read from the UVs, not the vertex index: 26.x draws from a shared
# StagedVertexBuffer whose base vertex (byte offset / vertex size) need not be a multiple of 4, and
# gl_VertexIndex includes it. buildEffect gives the four vertices (u0,v0) (u0,v1) (u1,v1) (u1,v0),
# and FontTexture insets glyph UVs by 0.01 texel, so fract(uv * size) is 0.01 (low) or 0.99 (high).
V263_VSH = """\
#version 330
#extension GL_ARB_separate_shader_objects : require

@HEADER@
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH) && !defined(IS_GRAYSCALE)
#define BOUNDARY_WALL
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#include <minecraft:fog.glsl>
#include <minecraft:sample_lightmap.glsl>
#endif

#include <minecraft:dynamictransforms.glsl>
#include <minecraft:projection.glsl>
#if defined(BOUNDARY_WALL) || defined(IS_GUI)
#include <minecraft:globals.glsl>
#endif

layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
layout(location = 3) in ivec2 UV2;
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
uniform sampler2D Sampler2;
layout(location = 0) out float sphericalVertexDistance;
layout(location = 1) out float cylindricalVertexDistance;
#endif

layout(location = 2) out vec4 vertexColor;
layout(location = 3) out vec2 texCoord0;
#ifdef BOUNDARY_WALL
layout(location = 4) out vec4 wallLocal;
layout(location = 5) flat out vec4 wallParams;
layout(location = 6) flat out float wallCode;

uniform sampler2D Sampler0;

// DESIGN.md corner code (0 TL, 1 BL, 2 BR, 3 TR) of a white-glyph vertex, from its UV
int wallCorner(vec2 uv) {
    vec2 f = fract(uv * vec2(textureSize(Sampler0, 0)));
    bool uHi = f.x > 0.5;
    bool vHi = f.y > 0.5;
    // emission index: 0 (u0,v0) BL, 1 (u0,v1) BR, 2 (u1,v1) TR, 3 (u1,v0) TL
    int index = uHi ? (vHi ? 2 : 3) : (vHi ? 1 : 0);
    return (index + 1) % 4;
}

@WALL_VS@
#endif

#ifdef IS_GUI
layout(location = 7) out vec2 pmLocal;
layout(location = 8) flat out vec4 pmRect;
layout(location = 9) flat out vec4 pmParams;
layout(location = 10) out vec2 scPos;
layout(location = 11) flat out vec4 scView;
layout(location = 12) flat out vec4 scInfo;

uniform sampler2D Sampler0;

@HUD_VS@
@SC_VS@
@PM_VS@
#endif

void main() {
#ifdef BOUNDARY_WALL
    vec3 wallPos;
    wallVertex(Color, Position, wallCorner(UV0), GameTime, wallPos, wallLocal, wallParams, wallCode);
    gl_Position = ProjMat * ModelViewMat * vec4(wallPos, 1.0);
#else
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#elif defined(IS_GUI)
    vertexColor = Color;
    pmLocal = vec2(0.0);
    pmRect = vec4(0.0);
    pmParams = vec4(0.0);
    if (!sceneVertex(gl_Position, Color, UV0, Sampler0, ScreenSize, ProjMat, GameTime, gl_Position, scPos, scView, scInfo)
            && !playerModelVertex(gl_Position, Color, UV0, ProjMat, GameTime, gl_Position, pmLocal, pmRect, pmParams)) {
        if (!patronVertex(gl_Position, Color, ScreenSize, ProjMat, GameTime, gl_Position, vertexColor)) {
            gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, vertexColor);
        }
    }
#else
    vertexColor = Color;
#endif
    texCoord0 = UV0;
}
"""

V263_FSH = """\
#version 330
#extension GL_ARB_separate_shader_objects : require

@HEADER@
#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH) && !defined(IS_GRAYSCALE)
#define BOUNDARY_WALL
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
#include <minecraft:fog.glsl>
#endif

#include <minecraft:dynamictransforms.glsl>
#include <minecraft:oit.glsl>

uniform sampler2D Sampler0;

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
layout(location = 0) in float sphericalVertexDistance;
layout(location = 1) in float cylindricalVertexDistance;
#endif

layout(location = 2) in vec4 vertexColor;
layout(location = 3) in vec2 texCoord0;
#ifdef BOUNDARY_WALL
layout(location = 4) in vec4 wallLocal;
layout(location = 5) flat in vec4 wallParams;
layout(location = 6) flat in float wallCode;
#endif
#ifdef IS_GUI
layout(location = 7) in vec2 pmLocal;
layout(location = 8) flat in vec4 pmRect;
layout(location = 9) flat in vec4 pmParams;
layout(location = 10) in vec2 scPos;
layout(location = 11) flat in vec4 scView;
layout(location = 12) flat in vec4 scInfo;
#endif

#ifndef OIT_ALPHA_ONLY
layout(location = 0) out vec4 fragColor;
#endif

vec4 calculateFinalColor(vec4 color) {
    #ifdef OIT_ACCUMULATE
    color = sampleColorForAccumulation(color);
    #endif

    #if !defined(IS_SEE_THROUGH) && !defined(IS_GUI)

    #ifdef OIT_ACCUMULATE
    vec4 fogColor = vec4(FogColor.rgb * color.a, FogColor.a);
    #else
    vec4 fogColor = FogColor;
    #endif

    color = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, fogColor);
    #endif

    return color;
}

#ifdef BOUNDARY_WALL
@WALL_FS@
#endif

#ifdef IS_GUI
@PM_FS@
@SC_FS@
#endif

void main() {
#ifdef IS_GUI
    if (scInfo.x > 0.5) {
        fragColor = sceneColor(Sampler0, scPos, scView, scInfo) * vec4(1.0, 1.0, 1.0, ColorModulator.a);
        return;
    }
    if (pmParams.x > 0.5) {
        fragColor = playerModelColor(Sampler0, pmLocal, pmRect, pmParams);
        return;
    }
#endif
#ifdef BOUNDARY_WALL
    if (wallCode > 0.0) {
        // wall: own fade, no lightmap, no fog
        vec4 wall = wallColor(wallLocal, wallParams, wallCode);
        if (wall.a < 0.004) {
            discard;
        }
        #ifdef OIT_ALPHA_ONLY
        executeAlphaOnlyPhase(gl_FragCoord.z, wall.a);
        #else
        #ifdef OIT_ACCUMULATE
        wall = sampleColorForAccumulation(wall);
        #endif
        fragColor = wall;
        #endif
        return;
    }
#endif

    #ifdef IS_GRAYSCALE
    vec4 texColor = texture(Sampler0, texCoord0).rrrr;
    #else
    vec4 texColor = texture(Sampler0, texCoord0);
    #endif

    vec4 color = texColor * vertexColor * ColorModulator;

    if (color.a < 0.1) {
        discard;
    }

    #ifdef OIT_ALPHA_ONLY
    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);
    #else
    fragColor = calculateFinalColor(color);
    #endif
}
"""

LIGHT_150 = "texelFetch(Sampler2, UV2 / 16, 0)"
LIGHT_261 = "sample_lightmap(Sampler2, UV2)"


def fill(template: str, **kw: str) -> str:
    out = template
    for k, v in kw.items():
        out = out.replace(f"@{k}@", v)
    return out


def targets() -> dict[str, dict]:
    """key -> {dir, name, vsh, fsh, title, vanilla}"""
    def classic(version: str, light_inc: str, light: str, tex0: str):
        return (
            lambda h: fill(CLASSIC_VSH, VERSION=version, HEADER=h, LIGHT_INC=light_inc, LIGHT=light, WALL_VS=WALL_VS),
            lambda h: fill(CLASSIC_FSH, VERSION=version, HEADER=h, TEX0=tex0, WALL_FS=WALL_FS),
        )

    t = {}
    v, f = classic("150", "", LIGHT_150, "in vec2 texCoord0;\n")
    t["base"] = dict(dir=".", name="rendertype_text_background", title="1.21.8 - 1.21.11",
                     vanilla="rendertype_text_background", vsh=v, fsh=f)
    v, f = classic("330", "#moj_import <minecraft:sample_lightmap.glsl>\n", LIGHT_261, "")
    t["format_84"] = dict(dir="format_84", name="rendertype_text_background", title="26.1 - 26.1.2",
                          vanilla="rendertype_text_background", vsh=v, fsh=f)
    t["format_88"] = dict(dir="format_88", name="text_background", title="26.2", vanilla="text_background",
                          vsh=lambda h: fill(V262_VSH, HEADER=h, WALL_VS=WALL_VS),
                          fsh=lambda h: fill(V262_FSH, HEADER=h, WALL_FS=WALL_FS))
    t["format_97"] = dict(dir="format_97", name="text", title="26.3", vanilla="text",
                          vsh=lambda h: fill(V263_VSH, HEADER=h, WALL_VS=WALL_VS, HUD_VS=HUD_VS, SC_VS=SC_VS, PM_VS=PM_VS),
                          fsh=lambda h: fill(V263_FSH, HEADER=h, WALL_FS=WALL_FS, PM_FS=PM_FS, SC_FS=SC_FS))
    # pinned HUD text and the player model: GUI text shaders (26.3 is the file above)
    def hud_classic(version: str, light_inc: str, light: str):
        return (lambda h: fill(HUD_CLASSIC_VSH, VERSION=version, HEADER=h, LIGHT_INC=light_inc, LIGHT=light,
                               HUD_VS=HUD_VS, SC_VS=SC_VS, PM_VS=PM_VS),
                lambda h: fill(HUD_CLASSIC_FSH, VERSION=version, HEADER=h, PM_FS=PM_FS, SC_FS=SC_FS))

    for key, d, ver, (vsh, fsh) in (
        ("hud_base", ".", "1.21.8 - 1.21.11", hud_classic("150", "", LIGHT_150)),
        ("hud_format_84", "format_84", "26.1 - 26.1.2",
         hud_classic("330", "#moj_import <minecraft:sample_lightmap.glsl>\n", LIGHT_261)),
    ):
        t[key] = dict(dir=d, name="rendertype_text", title=ver, vanilla="rendertype_text", vsh=vsh, fsh=fsh,
                      header=HUD_HEADER)
    t["hud_format_88"] = dict(dir="format_88", name="text", title="26.2", vanilla="text", header=HUD_HEADER,
                              vsh=lambda h: fill(HUD_V262_VSH, HEADER=h, HUD_VS=HUD_VS, SC_VS=SC_VS, PM_VS=PM_VS),
                              fsh=lambda h: fill(HUD_V262_FSH, HEADER=h, PM_FS=PM_FS, SC_FS=SC_FS))
    return t


def out_dir(root: Path, tgt: dict) -> Path:
    base = root if tgt["dir"] == "." else root / tgt["dir"]
    return base / "assets/minecraft/shaders/core"


def render(tgt: dict) -> tuple[str, str]:
    h = tgt.get("header", HEADER).format(vanilla=tgt["vanilla"], version=tgt["title"])
    return tgt["vsh"](h), (tgt["fsh"](h) if tgt["fsh"] else None)


# --------------------------------------------------------------------------------------------
# --check: expand the client's includes and compile with glslangValidator / glslc
# --------------------------------------------------------------------------------------------

# check name -> (client jar candidates, include dir override key)
CLIENTS = {
    "1.21.8": "1.21.8",
    "1.21.11": "1.21.11",
    "26.1.2": "26.1.2",
    "26.2": "26.2",
    "26.3": "26.3",
}
# target key -> clients whose includes it must compile against
TARGET_CLIENTS = {
    "base": ["1.21.8", "1.21.11"],
    "format_84": ["26.1.2"],
    "format_88": ["26.2"],
    "format_97": ["26.3"],
    "hud_base": ["1.21.8", "1.21.11"],
    "hud_format_84": ["26.1.2"],
    "hud_format_88": ["26.2"],
}
# target key -> list of define sets (each a list of NAME or NAME=VALUE)
VARIANTS = {
    "base": [[]],
    "format_84": [[]],
    "format_88": [[], ["IS_SEE_THROUGH"]],
    "hud_base": [[]],
    "hud_format_84": [[]],
    "hud_format_88": [[], ["IS_SEE_THROUGH"], ["IS_SEE_THROUGH", "IS_GRAYSCALE"], ["IS_GUI"], ["IS_GUI", "IS_GRAYSCALE"]],
}
_OIT = ["OIT", "OIT_COEFF_COUNT=8", "OIT_WAVELET_RANK=2", "OIT_COEFF_ATTACHMENT_COUNT=2"]
_V263_BASES = [[], ["IS_GRAYSCALE"], ["IS_SEE_THROUGH"], ["IS_SEE_THROUGH", "IS_GRAYSCALE"], ["IS_GUI"], ["IS_GUI", "IS_GRAYSCALE"]]
VARIANTS["format_97"] = (
    [b for b in _V263_BASES]
    + [_OIT + ["OIT_ALPHA_ONLY", "OIT_DEPTH_BOUNDS"] + b for b in _V263_BASES[:1]]
    + [_OIT + ["OIT_ALPHA_ONLY", "OIT_TRANSMITTANCE"] + b for b in _V263_BASES[:1]]
    + [_OIT + ["OIT_ACCUMULATE"] + b for b in _V263_BASES[:1]]
)

INC_RE = re.compile(r"^[ \t]*#(?:moj_import|include)\s*<([^>]+)>[ \t]*$", re.M)


def expand(text: str, inc_dir: Path, seen: set[str] | None = None) -> str:
    """Inline every <minecraft:x> include (each include file once, `#version` stripped)."""
    seen = set() if seen is None else seen

    def repl(m: re.Match) -> str:
        ns, _, name = m.group(1).partition(":")
        if ns != "minecraft":
            raise SystemExit(f"unexpected include namespace in {m.group(0)}")
        if name in seen:
            return ""
        seen.add(name)
        body = (inc_dir / name).read_text()
        body = re.sub(r"^#version.*$", "", body, flags=re.M)
        return expand(body, inc_dir, seen)

    # includes inside #if blocks are expanded in place; a repeated include under a different
    # branch would be dropped, so keep each include file once per source like the guards do
    return INC_RE.sub(repl, text)


def find_includes(client: str, work: Path, overrides: dict[str, str]) -> Path | None:
    src = overrides.get(client)
    cands = [Path(src)] if src else []
    cands += [Path.home() / f".minecraft/versions/{client}/{client}.jar"]
    for c in cands:
        if c.is_dir():
            return c
        if c.is_file():
            d = work / f"inc-{client}"
            if not d.exists():
                with zipfile.ZipFile(c) as z:
                    for n in z.namelist():
                        if n.startswith("assets/minecraft/shaders/include/") and not n.endswith("/"):
                            z.extract(n, d)
            return d / "assets/minecraft/shaders/include"
    return None


def run_one(tool: list[str], src: str, work: Path, label: str) -> tuple[bool, str]:
    f = work / label
    f.write_text(src)
    p = subprocess.run(tool + [str(f)], capture_output=True, text=True)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def check(root: Path, overrides: dict[str, str], strict: bool, keep: Path | None) -> int:
    tg = targets()
    failures = 0
    skipped = 0
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        for key, tgt in tg.items():
            vsh, fsh = render(tgt)
            for client in TARGET_CLIENTS[key]:
                inc = find_includes(client, work, overrides)
                if inc is None or not inc.is_dir():
                    print(f"SKIP {key} against {client}: no client jar / include dir (use --includes {client}=PATH)")
                    skipped += 1
                    continue
                for di, defs in enumerate(VARIANTS[key]):
                    for stage, text, ext in (("vert", vsh, "vsh"), ("frag", fsh, "fsh")):
                        if text is None:
                            continue
                        vulkan = key == "format_97"
                        src = expand(text, inc)
                        tag = f"{key}-{client}-v{di}.{ext}"
                        label = f"{key}/{client}/{ext} [{' '.join(defs) or 'no defines'}]"
                        if vulkan:
                            # shaderc semantics: GLSL 4.50, Vulkan 1.2, auto-bound uniforms
                            tool = ["glslc", f"-fshader-stage={stage}", "--target-env=vulkan1.2",
                                    "-fauto-bind-uniforms", "-DRENDERPEARL_DEPTH_IS_ZERO_TO_ONE=1",
                                    "-o", "/dev/null"] + [f"-D{d}" for d in defs]
                        else:
                            body = src
                            pre = "".join(f"#define {d.replace('=', ' ')}\n" for d in defs)
                            # defines must follow #version
                            body = re.sub(r"^(#version[^\n]*\n)", lambda m: m.group(1) + pre, body, count=1, flags=re.M)
                            src = body
                            tool = ["glslangValidator", "-S", stage]
                        ok, out = run_one(tool, src, work, tag)
                        if keep is not None:
                            keep.mkdir(parents=True, exist_ok=True)
                            shutil.copy(work / tag, keep / tag)
                        print(("ok   " if ok else "FAIL ") + label)
                        if not ok:
                            failures += 1
                            print("     " + out.replace("\n", "\n     "))
    if strict and skipped:
        print(f"{skipped} target(s) skipped (--strict)")
        failures += skipped
    return failures


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=ROOT, help="pack root (default: this checkout)")
    ap.add_argument("--check", action="store_true",
                    help="write nothing; compile every file in memory against each client's includes")
    ap.add_argument("--includes", action="append", default=[], metavar="VERSION=PATH",
                    help="client jar or shaders/include dir for a version (1.21.8, 1.21.11, 26.1.2, 26.2, 26.3); "
                         "default ~/.minecraft/versions/<v>/<v>.jar")
    ap.add_argument("--strict", action="store_true", help="--check fails when a client's includes are missing")
    ap.add_argument("--keep", type=Path, help="--check: copy the expanded sources here")
    args = ap.parse_args()

    if args.check:
        ov = dict(s.split("=", 1) for s in args.includes)
        bad = check(args.root, ov, args.strict, args.keep)
        sys.exit(1 if bad else 0)

    for key, tgt in targets().items():
        out = out_dir(args.root, tgt)
        out.mkdir(parents=True, exist_ok=True)
        vsh, fsh = render(tgt)
        (out / f"{tgt['name']}.vsh").write_text(vsh)
        if fsh is None:
            print(f"wrote {out.relative_to(args.root)}/{tgt['name']}.vsh")
            continue
        (out / f"{tgt['name']}.fsh").write_text(fsh)
        print(f"wrote {out.relative_to(args.root)}/{tgt['name']}.{{vsh,fsh}}")


if __name__ == "__main__":
    main()
