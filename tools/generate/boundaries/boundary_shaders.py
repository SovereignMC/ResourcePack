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

All versions share the GLSL below (``WALL_VS`` / ``WALL_FS`` / ``HUD_VS``); only the vanilla shell
around it differs per client. Edit the GLSL here and rerun:

    python3 -I tools/generate/boundaries/boundary_shaders.py            # write
    python3 -I tools/generate/boundaries/boundary_shaders.py --check    # write nothing, compile

Targets (see README.md for the reasoning behind each):

    assets/minecraft/shaders/core/rendertype_text_background.{vsh,fsh}   1.21.8 - 1.21.11 (base, #version 150)
    format_84/.../core/rendertype_text_background.{vsh,fsh}               26.1 - 26.1.2   (sample_lightmap)
    format_88/.../core/text_background.{vsh,fsh}                          26.2            (IS_SEE_THROUGH)
    format_97/.../core/text.{vsh,fsh}                                     26.3            (shared with all text)

Walls patch the files above (vertex + fragment). HUD pinning patches the GUI text vertex shader:

    assets/minecraft/shaders/core/rendertype_text.vsh                     1.21.8 - 1.21.11 (GUI = orthographic ProjMat)
    format_84/.../core/rendertype_text.vsh                                26.1 - 26.1.2   (GUI = orthographic ProjMat)
    format_88/.../core/text.vsh                                           26.2            (#ifdef IS_GUI)
    format_97/.../core/text.vsh                                           26.3            (#ifdef IS_GUI; the file above)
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
// edge (contract: SovereignTinsel/docs/HUD_PIN.md); all other text renders exactly like vanilla.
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

@HUD_VS@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
    vec4 hudColor = Color;
    if (abs(ProjMat[2][3]) < 1e-5) {
        gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, hudColor);
    }

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = hudColor * @LIGHT@;
    texCoord0 = UV0;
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
@HUD_VS@
#endif

void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#elif defined(IS_GUI)
    gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, vertexColor);
#else
    vertexColor = Color;
#endif
    texCoord0 = UV0;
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
# the 26.2 order, hence corner = (index + 1) % 4.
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

#ifdef VULKAN
#define WALL_VERTEX_ID gl_VertexIndex
#else
#define WALL_VERTEX_ID gl_VertexID
#endif

@WALL_VS@
#endif

#ifdef IS_GUI
@HUD_VS@
#endif

void main() {
#ifdef BOUNDARY_WALL
    vec3 wallPos;
    wallVertex(Color, Position, (WALL_VERTEX_ID + 1) % 4, GameTime, wallPos, wallLocal, wallParams, wallCode);
    gl_Position = ProjMat * ModelViewMat * vec4(wallPos, 1.0);
#else
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);
#endif

#if !defined(IS_GUI) && !defined(IS_SEE_THROUGH)
    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    vertexColor = Color * sample_lightmap(Sampler2, UV2);
#elif defined(IS_GUI)
    gl_Position = hudPin(gl_Position, Color, ScreenSize, ProjMat, vertexColor);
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

void main() {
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
                          vsh=lambda h: fill(V263_VSH, HEADER=h, WALL_VS=WALL_VS, HUD_VS=HUD_VS),
                          fsh=lambda h: fill(V263_FSH, HEADER=h, WALL_FS=WALL_FS))
    # pinned HUD text: GUI text vertex shaders (no fragment change; 26.3 is the file above)
    def hud_classic(version: str, light_inc: str, light: str):
        return lambda h: fill(HUD_CLASSIC_VSH, VERSION=version, HEADER=h, LIGHT_INC=light_inc, LIGHT=light, HUD_VS=HUD_VS)

    for key, d, ver, vsh in (
        ("hud_base", ".", "1.21.8 - 1.21.11", hud_classic("150", "", LIGHT_150)),
        ("hud_format_84", "format_84", "26.1 - 26.1.2",
         hud_classic("330", "#moj_import <minecraft:sample_lightmap.glsl>\n", LIGHT_261)),
    ):
        t[key] = dict(dir=d, name="rendertype_text", title=ver, vanilla="rendertype_text", vsh=vsh, fsh=None,
                      header=HUD_HEADER)
    t["hud_format_88"] = dict(dir="format_88", name="text", title="26.2", vanilla="text", fsh=None, header=HUD_HEADER,
                              vsh=lambda h: fill(HUD_V262_VSH, HEADER=h, HUD_VS=HUD_VS))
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
    "hud_format_88": [[], ["IS_SEE_THROUGH"], ["IS_GUI"], ["IS_GUI", "IS_GRAYSCALE"]],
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
