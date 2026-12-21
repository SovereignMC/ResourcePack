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

uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 vertexColor;
out vec2 texCoord0;
out vec2 pmLocal;
flat out vec4 pmRect;
flat out vec4 pmParams;

@HUD_VS@
@PM_VS@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
    vec4 hudColor = Color;
    pmLocal = vec2(0.0);
    pmRect = vec4(0.0);
    pmParams = vec4(0.0);
    if (abs(ProjMat[2][3]) < 1e-5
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

out vec4 fragColor;

@PM_FS@
void main() {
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
#endif

#ifdef IS_GUI
@HUD_VS@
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
    if (!playerModelVertex(gl_Position, Color, UV0, ProjMat, GameTime, gl_Position, pmLocal, pmRect, pmParams)) {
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
#endif

out vec4 fragColor;

#ifdef IS_GUI
@PM_FS@
#endif

void main() {
#ifdef IS_GUI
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

@HUD_VS@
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
    if (!playerModelVertex(gl_Position, Color, UV0, ProjMat, GameTime, gl_Position, pmLocal, pmRect, pmParams)) {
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
#endif

void main() {
#ifdef IS_GUI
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
                          vsh=lambda h: fill(V263_VSH, HEADER=h, WALL_VS=WALL_VS, HUD_VS=HUD_VS, PM_VS=PM_VS),
                          fsh=lambda h: fill(V263_FSH, HEADER=h, WALL_FS=WALL_FS, PM_FS=PM_FS))
    # pinned HUD text and the player model: GUI text shaders (26.3 is the file above)
    def hud_classic(version: str, light_inc: str, light: str):
        return (lambda h: fill(HUD_CLASSIC_VSH, VERSION=version, HEADER=h, LIGHT_INC=light_inc, LIGHT=light,
                               HUD_VS=HUD_VS, PM_VS=PM_VS),
                lambda h: fill(HUD_CLASSIC_FSH, VERSION=version, HEADER=h, PM_FS=PM_FS))

    for key, d, ver, (vsh, fsh) in (
        ("hud_base", ".", "1.21.8 - 1.21.11", hud_classic("150", "", LIGHT_150)),
        ("hud_format_84", "format_84", "26.1 - 26.1.2",
         hud_classic("330", "#moj_import <minecraft:sample_lightmap.glsl>\n", LIGHT_261)),
    ):
        t[key] = dict(dir=d, name="rendertype_text", title=ver, vanilla="rendertype_text", vsh=vsh, fsh=fsh,
                      header=HUD_HEADER)
    t["hud_format_88"] = dict(dir="format_88", name="text", title="26.2", vanilla="text", header=HUD_HEADER,
                              vsh=lambda h: fill(HUD_V262_VSH, HEADER=h, HUD_VS=HUD_VS, PM_VS=PM_VS),
                              fsh=lambda h: fill(HUD_V262_FSH, HEADER=h, PM_FS=PM_FS))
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
