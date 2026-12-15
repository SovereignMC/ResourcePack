#!/usr/bin/env python3
"""Write the core/entity "sniper impostor" skin shader for every supported client.

SovereignGuns shows a sniper far-away enemies as a packet-only humanoid of item displays, each
holding a ``minecraft:player_head`` (item model ``sovereignguns:impostor/<part>``) of the target's
profile. A player head draws with the core/entity pipeline, texture = the skin (64x64), cube
= the 8x8x8 head box (head net u 0..32 + hat net u 32..64). This shader recognises such a
head and replaces the head/hat UVs with the UVs of the matching body part of the skin, slot for
slot, so a head cube textured as torso / arm / leg shows the real skin.

Marker (vertex shader), all must hold:
    textureSize(Sampler0, 0) == 64x64
    UV2.x / 16 (block light, 0..15) in 1..7        -> part code (0 = plain head = not marked)
    20 <= length(Position) <= 140                   (Position is camera-relative in core/entity)
Marked vertices sample the lightmap with block light 0 (sky only) and pass the code (flat int,
-1 otherwise) to the fragment shader, which remaps ``texCoord0``. Contract:
``SovereignGuns`` IMPOSTOR_CONTRACT ("Shader marker"); docs: AGENTS.md "Sniper impostor skin
shader (core/entity)". Every other draw is exactly vanilla.

Targets (the vanilla file of each version plus the marker/remap):

    assets/minecraft/shaders/core/entity.{vsh,fsh}              1.21.8 - 1.21.11 (1.21.11 body, superset of 1.21.8)
    format_84/assets/minecraft/shaders/core/entity.{vsh,fsh}    26.1 - 26.1.2   (sample_lightmap)
    format_88/assets/minecraft/shaders/core/entity.{vsh,fsh}    26.2
    format_97/assets/minecraft/shaders/core/entity.{vsh,fsh}    26.3            (Vulkan, layout locations, OIT, GLINT)

    python3 -I tools/generate/guns/impostor_shaders.py            # write
    python3 -I tools/generate/guns/impostor_shaders.py --check    # write nothing: self test + compile

--check first runs the Python mirror of the fragment remap (``selftest``), then compiles every define
variant against each client's own include files (glslangValidator 1.21 - 26.2, glslc 26.3).
"""
from __future__ import annotations

import argparse
import importlib.util
import random
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

# Reuse the boundary generator's include expansion and compile helpers.
_spec = importlib.util.spec_from_file_location(
    "boundary_shaders", ROOT / "tools/generate/boundaries/boundary_shaders.py")
_bs = importlib.util.module_from_spec(_spec)
sys.modules["boundary_shaders"] = _bs
_spec.loader.exec_module(_bs)

# --------------------------------------------------------------------------------------------
# Part table (contract "Part skin boxes"): code -> (base texOffs, second-layer texOffs, w, h, d)
# --------------------------------------------------------------------------------------------

BOXES = {
    1: ((16, 16), (16, 32), 8, 12, 4),   # torso
    2: ((40, 16), (40, 32), 4, 12, 4),   # right arm
    3: ((32, 48), (48, 48), 4, 12, 4),   # left arm
    4: ((40, 16), (40, 32), 3, 12, 4),   # right arm slim
    5: ((32, 48), (48, 48), 3, 12, 4),   # left arm slim
    6: ((0, 16), (0, 32), 4, 12, 4),     # right leg
    7: ((16, 48), (0, 48), 4, 12, 4),    # left leg
}

# Head net slots (u, v) of the 8x8x8 head cube at texOffs (0, 0): T1, T2, S0..S3
HEAD_SLOTS = [(8, 0), (16, 0), (0, 8), (8, 8), (16, 8), (24, 8)]


def slot_rect(slot: int, ou: int, ov: int, w: int, h: int, d: int) -> tuple[int, int, int, int]:
    """(x, y, width, height) of cube slot `slot` for a cube with texOffs (ou, ov), size (w, h, d)
    (net.minecraft.client.model.geom.ModelPart$Cube: DOWN, UP, WEST, NORTH, EAST, SOUTH)."""
    return [
        (ou + d, ov, w, d),
        (ou + d + w, ov, w, d),
        (ou, ov + d, d, h),
        (ou + d, ov + d, w, h),
        (ou + d + w, ov + d, d, h),
        (ou + 2 * d + w, ov + d, w, h),
    ][slot]


def remap_px(part: int, px: tuple[float, float]) -> tuple[float, float] | None:
    """Python mirror of the GLSL sgimpRemap (pixel space). None = fall back to the original UV."""
    hat = px[0] >= 32.0
    p = (px[0] - (32.0 if hat else 0.0), px[1])
    slot = -1
    if 0.0 <= p[1] < 8.0:
        if 8.0 <= p[0] < 16.0:
            slot = 0
        elif 16.0 <= p[0] < 24.0:
            slot = 1
    elif 8.0 <= p[1] < 16.0 and 0.0 <= p[0] < 32.0:
        slot = 2 + int(p[0] / 8.0)
    if slot < 0:
        return None
    base, second, w, h, d = BOXES[part]
    ou, ov = second if hat else base
    ox, oy = HEAD_SLOTS[slot]
    st = (min(max((p[0] - ox) / 8.0, 0.0), 1.0), min(max((p[1] - oy) / 8.0, 0.0), 1.0))
    x, y, rw, rh = slot_rect(slot, ou, ov, w, h, d)
    dx = min(max(x + st[0] * rw, x + 0.5), x + rw - 0.5)
    dy = min(max(y + st[1] * rh, y + 0.5), y + rh - 0.5)
    return dx, dy


def selftest() -> None:
    # head S1 centre -> torso S1 centre; hat S1 centre -> jacket S1 centre (contract examples)
    assert remap_px(1, (12.0, 12.0)) == (24.0, 26.0), remap_px(1, (12.0, 12.0))
    assert remap_px(1, (44.0, 12.0)) == (24.0, 42.0), remap_px(1, (44.0, 12.0))
    for part, (base, second, w, h, d) in BOXES.items():
        for layer, (ou, ov) in enumerate((base, second)):
            for slot, (hx, hy) in enumerate(HEAD_SLOTS):
                x, y, rw, rh = slot_rect(slot, ou, ov, w, h, d)
                got = remap_px(part, (hx + 4.0 + 32.0 * layer, hy + 4.0))
                want = (x + rw / 2.0, y + rh / 2.0)
                assert got == want, (part, layer, slot, got, want)
                assert 0 <= x and x + rw <= 64 and 0 <= y and y + rh <= 64, (part, layer, slot)
                # dense sweep over the whole head slot (and a hair beyond): never leaves the rect
                for i in range(-2, 83):
                    for j in range(-2, 83):
                        q = (hx + i / 10.0 + 32.0 * layer, hy + j / 10.0)
                        r = remap_px(part, q)
                        if r is None:
                            continue
                        # lands inside one of the 6 slots of the box layer q belongs to
                        lou, lov = second if q[0] >= 32.0 else base
                        inside = any(
                            sx + 0.5 <= r[0] <= sx + sw - 0.5 and sy + 0.5 <= r[1] <= sy + sh - 0.5
                            for sx, sy, sw, sh in (slot_rect(s, lou, lov, w, h, d) for s in range(6)))
                        assert inside, (part, layer, slot, q, r)
    # points outside every slot fall back to the original UV; head-net interior only
    assert remap_px(1, (2.0, 2.0)) is None and remap_px(1, (30.0, 4.0)) is None
    assert remap_px(2, (63.0, 63.0)) is None
    rng = random.Random(7)
    for _ in range(2000):
        part = rng.choice(list(BOXES))
        r = remap_px(part, (rng.uniform(0, 64), rng.uniform(0, 64)))
        if r is not None:
            assert 0.5 <= r[0] <= 63.5 and 0.5 <= r[1] <= 63.5
    print("ok   impostor remap self test")


# --------------------------------------------------------------------------------------------
# Shared GLSL
# --------------------------------------------------------------------------------------------

HEADER = """\
// SovereignMC sniper impostor skin shader. Vanilla core/entity of {version} plus:
//  - vertex: marker (64x64 texture, block light code 1..7, 20..140 blocks from the camera) ->
//    flat part code `sgimpPart` (-1 otherwise); marked vertices read the lightmap with block light 0.
//  - fragment: marked fragments remap the head/hat UV net onto the part's skin box, slot for slot.
// Every other draw is vanilla. Generated by tools/generate/guns/impostor_shaders.py; see
// AGENTS.md "Sniper impostor skin shader (core/entity)". Do not edit by hand.

"""

# `Sampler0` and `sgimpPart` are declared by the per-version shell (location syntax differs).
VS_FUNC = """\
// Part code 1..7 for an impostor vertex, else -1. `light` is the integer lightmap coordinate
// (block * 16, sky * 16).
int sgimpPartCode(vec3 position, ivec2 light) {
    int code = light.x / 16;
    float dist = length(position);
    if (code >= 1 && code <= 7 && dist >= 20.0 && dist <= 140.0
        && textureSize(Sampler0, 0) == ivec2(64, 64)) {
        return code;
    }
    return -1;
}

// Lightmap coordinate to sample: marked vertices use block light 0 (sky light only).
ivec2 sgimpLightUV(int part, ivec2 light) {
    return part > 0 ? ivec2(0, light.y) : light;
}
"""


def _box_glsl() -> str:
    lines = []
    for i, (code, (base, second, w, h, d)) in enumerate(BOXES.items()):
        kw = "if" if i == 0 else "} else if"
        lines.append(f"    {kw} (part == {code}) {{")
        lines.append(f"        org = hat ? vec2({second[0]}.0, {second[1]}.0) : vec2({base[0]}.0, {base[1]}.0);")
        lines.append(f"        whd = vec3({w}.0, {h}.0, {d}.0);")
    lines.append("    } else {")
    lines.append("        return false;")
    lines.append("    }")
    lines.append("    return true;")
    return "\n".join(lines)


FS_FUNC = """\
// Part skin box: texOffs of the layer (org) and cube size (whd = w, h, d), pixels. The same
// table as BOXES in impostor_shaders.py (generated from it).
bool sgimpBox(int part, bool hat, out vec2 org, out vec3 whd) {
    org = vec2(0.0);
    whd = vec3(0.0);
@BOX@
}

// Head/hat UV (0..1) of a head cube -> the same slot of the part's skin box. Head net slots (8x8 px)
// T1, T2 (v 0..8, u 8..24), S0..S3 (v 8..16, u 0..32); u >= 32 is the hat layer. A point outside
// every slot keeps its UV. Mirrored in Python (remap_px) for the --check self test.
vec2 sgimpRemap(int part, vec2 uv) {
    vec2 px = uv * 64.0;
    bool hat = px.x >= 32.0;
    vec2 p = vec2(hat ? px.x - 32.0 : px.x, px.y);
    int slot = -1;
    if (p.y >= 0.0 && p.y < 8.0) {
        if (p.x >= 8.0 && p.x < 16.0) {
            slot = 0;
        } else if (p.x >= 16.0 && p.x < 24.0) {
            slot = 1;
        }
    } else if (p.y >= 8.0 && p.y < 16.0 && p.x >= 0.0 && p.x < 32.0) {
        slot = 2 + int(p.x / 8.0);
    }
    vec2 org;
    vec3 whd;
    if (slot < 0 || !sgimpBox(part, hat, org, whd)) {
        return uv;
    }
    vec2 o = slot < 2 ? vec2(8.0 + 8.0 * float(slot), 0.0) : vec2(8.0 * float(slot - 2), 8.0);
    vec2 st = clamp((p - o) / 8.0, 0.0, 1.0);
    float w = whd.x;
    float h = whd.y;
    float d = whd.z;
    vec4 r;   // x, y, width, height of the destination slot
    if (slot == 0) {
        r = vec4(org.x + d, org.y, w, d);
    } else if (slot == 1) {
        r = vec4(org.x + d + w, org.y, w, d);
    } else if (slot == 2) {
        r = vec4(org.x, org.y + d, d, h);
    } else if (slot == 3) {
        r = vec4(org.x + d, org.y + d, w, h);
    } else if (slot == 4) {
        r = vec4(org.x + d + w, org.y + d, d, h);
    } else {
        r = vec4(org.x + 2.0 * d + w, org.y + d, w, h);
    }
    vec2 dest = clamp(r.xy + st * r.zw, r.xy + 0.5, r.xy + r.zw - 0.5);
    return dest / 64.0;
}
"""

BASE_VSH = '''\
#version 330

#moj_import <minecraft:light.glsl>
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV1;
in ivec2 UV2;
in vec3 Normal;

uniform sampler2D Sampler1;
uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
out vec4 vertexPerFaceColorBack;
out vec4 vertexPerFaceColorFront;
#else
out vec4 vertexColor;
#endif
out vec4 lightMapColor;
out vec4 overlayColor;
out vec2 texCoord0;

@VS_DECL@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    sgimpPart = sgimpPartCode(Position, UV2);

#ifdef PER_FACE_LIGHTING
    vec2 light = minecraft_compute_light(Light0_Direction, Light1_Direction, Normal);
    vertexPerFaceColorBack = minecraft_mix_light_separate(-light, Color);
    vertexPerFaceColorFront = minecraft_mix_light_separate(light, Color);
#elif defined(NO_CARDINAL_LIGHTING)
    vertexColor = Color;
#else
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
#endif
#ifndef EMISSIVE
    lightMapColor = texelFetch(Sampler2, sgimpLightUV(sgimpPart, UV2) / 16, 0);
#endif
    overlayColor = texelFetch(Sampler1, UV1, 0);

    texCoord0 = UV0;
#ifdef APPLY_TEXTURE_MATRIX
    texCoord0 = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif
}
'''

BASE_FSH = '''\
#version 330

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
in vec4 vertexPerFaceColorBack;
in vec4 vertexPerFaceColorFront;
#else
in vec4 vertexColor;
#endif
in vec4 lightMapColor;
in vec4 overlayColor;
in vec2 texCoord0;

out vec4 fragColor;

@FS_DECL@
void main() {
    vec4 color = texture(Sampler0, sgimpPart > 0 ? sgimpRemap(sgimpPart, texCoord0) : texCoord0);
#ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) {
        discard;
    }
#endif
#ifdef PER_FACE_LIGHTING
    color *= (gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack) * ColorModulator;
#else
    color *= vertexColor * ColorModulator;
#endif
#ifndef NO_OVERLAY
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
#endif
#ifndef EMISSIVE
    color *= lightMapColor;
#endif
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
'''

F84_VSH = '''\
#version 330

#moj_import <minecraft:light.glsl>
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <minecraft:sample_lightmap.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV1;
in ivec2 UV2;
in vec3 Normal;

#ifndef NO_OVERLAY
uniform sampler2D Sampler1;
#endif

#ifndef EMISSIVE
uniform sampler2D Sampler2;
#endif

out float sphericalVertexDistance;
out float cylindricalVertexDistance;

#ifdef PER_FACE_LIGHTING
out vec4 vertexPerFaceColorBack;
out vec4 vertexPerFaceColorFront;
#else
out vec4 vertexColor;
#endif

#ifndef EMISSIVE
out vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
out vec4 overlayColor;
#endif

out vec2 texCoord0;

@VS_DECL@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    sgimpPart = sgimpPartCode(Position, UV2);

#ifdef PER_FACE_LIGHTING
    vec2 light = minecraft_compute_light(Light0_Direction, Light1_Direction, Normal);
    vertexPerFaceColorBack = minecraft_mix_light_separate(-light, Color);
    vertexPerFaceColorFront = minecraft_mix_light_separate(light, Color);
#elif defined(NO_CARDINAL_LIGHTING)
    vertexColor = Color;
#else
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
#endif

#ifndef EMISSIVE
    lightMapColor = sample_lightmap(Sampler2, sgimpLightUV(sgimpPart, UV2));
#endif

#ifndef NO_OVERLAY
    overlayColor = texelFetch(Sampler1, UV1, 0);
#endif

    texCoord0 = UV0;

#ifdef APPLY_TEXTURE_MATRIX
    texCoord0 = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif
}
'''

F84_FSH = '''\
#version 330

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

#ifdef DISSOLVE
uniform sampler2D DissolveMaskSampler;
#endif

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
in vec4 vertexPerFaceColorBack;
in vec4 vertexPerFaceColorFront;
#else
in vec4 vertexColor;
#endif

#ifndef EMISSIVE
in vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
in vec4 overlayColor;
#endif

in vec2 texCoord0;

out vec4 fragColor;

@FS_DECL@
void main() {
    vec4 color = texture(Sampler0, sgimpPart > 0 ? sgimpRemap(sgimpPart, texCoord0) : texCoord0);
#ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) {
        discard;
    }
#endif

#ifdef PER_FACE_LIGHTING
    vec4 faceVertexColor = gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack;
#else
    vec4 faceVertexColor = vertexColor;
#endif

#ifdef DISSOLVE
    if (faceVertexColor.a < texture(DissolveMaskSampler, texCoord0).a) {
        discard;
    }
    // The dissolve effect entirely replaces translucency
    faceVertexColor.a = 1.0;
#endif

    color *= faceVertexColor * ColorModulator;
#ifndef NO_OVERLAY
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
#endif
#ifndef EMISSIVE
    color *= lightMapColor;
#endif

    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
'''

F88_VSH = '''\
#version 330

#if defined(PER_FACE_LIGHTING) || !defined(NO_CARDINAL_LIGHTING)
#moj_import <minecraft:light.glsl>
#endif
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <minecraft:sample_lightmap.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV1;
in ivec2 UV2;
in vec3 Normal;

#ifndef NO_OVERLAY
uniform sampler2D Sampler1;
#endif

#ifndef EMISSIVE
uniform sampler2D Sampler2;
#endif

out float sphericalVertexDistance;
out float cylindricalVertexDistance;

#ifdef PER_FACE_LIGHTING
out vec4 vertexPerFaceColorBack;
out vec4 vertexPerFaceColorFront;
#else
out vec4 vertexColor;
#endif

#ifndef EMISSIVE
out vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
out vec4 overlayColor;
#endif

out vec2 texCoord0;

@VS_DECL@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    sgimpPart = sgimpPartCode(Position, UV2);

#ifdef PER_FACE_LIGHTING
    vec2 light = minecraft_compute_light(Light0_Direction, Light1_Direction, Normal);
    vertexPerFaceColorBack = minecraft_mix_light_separate(-light, Color);
    vertexPerFaceColorFront = minecraft_mix_light_separate(light, Color);
#elif defined(NO_CARDINAL_LIGHTING)
    vertexColor = Color;
#else
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
#endif

#ifndef EMISSIVE
    lightMapColor = sample_lightmap(Sampler2, sgimpLightUV(sgimpPart, UV2));
#endif

#ifndef NO_OVERLAY
    overlayColor = texelFetch(Sampler1, UV1, 0);
#endif

    texCoord0 = UV0;

#ifdef APPLY_TEXTURE_MATRIX
    texCoord0 = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif
}
'''

F88_FSH = '''\
#version 330

#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>

uniform sampler2D Sampler0;

#ifdef DISSOLVE
uniform sampler2D DissolveMaskSampler;
#endif

in float sphericalVertexDistance;
in float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
in vec4 vertexPerFaceColorBack;
in vec4 vertexPerFaceColorFront;
#else
in vec4 vertexColor;
#endif

#ifndef EMISSIVE
in vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
in vec4 overlayColor;
#endif

in vec2 texCoord0;

out vec4 fragColor;

@FS_DECL@
void main() {
    vec4 color = texture(Sampler0, sgimpPart > 0 ? sgimpRemap(sgimpPart, texCoord0) : texCoord0);
#ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) {
        discard;
    }
#endif

#ifdef PER_FACE_LIGHTING
    vec4 faceVertexColor = gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack;
#else
    vec4 faceVertexColor = vertexColor;
#endif

#ifdef DISSOLVE
    if (faceVertexColor.a < texture(DissolveMaskSampler, texCoord0).a) {
        discard;
    }
    // The dissolve effect entirely replaces translucency
    faceVertexColor.a = 1.0;
#endif

    color *= faceVertexColor * ColorModulator;
#ifndef NO_OVERLAY
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
#endif
#ifndef EMISSIVE
    color *= lightMapColor;
#endif

    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
'''

F97_VSH = '''\
#version 330
#extension GL_ARB_separate_shader_objects : require

#if defined(PER_FACE_LIGHTING) || !defined(NO_CARDINAL_LIGHTING)
#include <minecraft:light.glsl>
#endif
#include <minecraft:fog.glsl>
#include <minecraft:dynamictransforms.glsl>
#include <minecraft:projection.glsl>
#include <minecraft:sample_lightmap.glsl>

layout(location = 0) in vec3 Position;
layout(location = 1) in vec4 Color;
layout(location = 2) in vec2 UV0;
layout(location = 3) in ivec2 UV1;
layout(location = 4) in ivec2 UV2;
layout(location = 5) in vec3 Normal;

#if !defined(NO_OVERLAY) && !defined(OIT_ALPHA_ONLY)
uniform sampler2D Sampler1;
#endif

#if !defined(EMISSIVE) && !defined(OIT_ALPHA_ONLY)
uniform sampler2D Sampler2;
#endif

layout(location = 0) out float sphericalVertexDistance;
layout(location = 1) out float cylindricalVertexDistance;

#ifdef PER_FACE_LIGHTING
layout(location = 2) out vec4 vertexPerFaceColorBack;
layout(location = 3) out vec4 vertexPerFaceColorFront;
#else
layout(location = 2) out vec4 vertexColor;
#endif

#ifndef EMISSIVE
layout(location = 4) out vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
layout(location = 5) out vec4 overlayColor;
#endif

layout(location = 6) out vec2 texCoord0;
#ifdef GLINT
layout(location = 7) out vec2 texCoordGlint;
#endif

@VS_DECL@
void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);
    sgimpPart = sgimpPartCode(Position, UV2);

#ifdef PER_FACE_LIGHTING
    vec2 light = minecraft_compute_light(Light0_Direction, Light1_Direction, Normal);
    vertexPerFaceColorBack = minecraft_mix_light_separate(-light, Color);
    vertexPerFaceColorFront = minecraft_mix_light_separate(light, Color);
#elif defined(NO_CARDINAL_LIGHTING)
    vertexColor = Color;
#else
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
#endif

#if !defined(EMISSIVE) && !defined(OIT_ALPHA_ONLY)
    lightMapColor = sample_lightmap(Sampler2, sgimpLightUV(sgimpPart, UV2));
#endif

#if !defined(NO_OVERLAY) && !defined(OIT_ALPHA_ONLY)
    overlayColor = texelFetch(Sampler1, UV1, 0);
#endif

    texCoord0 = UV0;

#ifdef APPLY_TEXTURE_MATRIX
    texCoord0 = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif

#ifdef GLINT
    texCoordGlint = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif
}
'''

F97_FSH = '''\
#version 330
#extension GL_ARB_separate_shader_objects : require

#ifdef GLINT
#include <minecraft:globals.glsl>
#endif
#include <minecraft:fog.glsl>
#include <minecraft:dynamictransforms.glsl>
#include <minecraft:oit.glsl>

uniform sampler2D Sampler0;

#ifdef DISSOLVE
uniform sampler2D DissolveMaskSampler;
#endif

#ifdef GLINT
uniform sampler2D GlintSampler;
#endif

layout(location = 0) in float sphericalVertexDistance;
layout(location = 1) in float cylindricalVertexDistance;
#ifdef PER_FACE_LIGHTING
layout(location = 2) in vec4 vertexPerFaceColorBack;
layout(location = 3) in vec4 vertexPerFaceColorFront;
#else
layout(location = 2) in vec4 vertexColor;
#endif

#ifndef EMISSIVE
layout(location = 4) in vec4 lightMapColor;
#endif

#ifndef NO_OVERLAY
layout(location = 5) in vec4 overlayColor;
#endif

layout(location = 6) in vec2 texCoord0;
#ifdef GLINT
layout(location = 7) in vec2 texCoordGlint;
#endif

#ifndef OIT_ALPHA_ONLY
layout(location = 0) out vec4 fragColor;
#endif

vec4 calculateFinalColor(vec4 color) {
    #ifndef NO_OVERLAY
    color.rgb = mix(overlayColor.rgb, color.rgb, overlayColor.a);
    #endif

    #ifndef EMISSIVE
    color *= lightMapColor;
    #endif

    #ifdef GLINT
    vec4 glintColor = GlintAlpha * texture(GlintSampler, texCoordGlint);
    // Matches BlendFuntion.GLINT
    color.rgb += glintColor.rgb * glintColor.rgb;
    #endif

    #ifdef OIT_ACCUMULATE
    color = sampleColorForAccumulation(color);
    vec4 fogColor = vec4(FogColor.rgb * color.a, FogColor.a);
    #else
    vec4 fogColor = FogColor;
    #endif

    return apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, fogColor);
}

@FS_DECL@
void main() {
    vec4 color = texture(Sampler0, sgimpPart > 0 ? sgimpRemap(sgimpPart, texCoord0) : texCoord0);

    #ifdef OIT_ADDITIVE
    color.a = min(0.99, color.a);
    #endif

    #ifdef ALPHA_CUTOUT
    if (color.a < ALPHA_CUTOUT) {
        discard;
    }
    #endif

    #ifdef PER_FACE_LIGHTING
    vec4 faceVertexColor = gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack;
    #else
    vec4 faceVertexColor = vertexColor;
    #endif

    #ifdef DISSOLVE
    if (faceVertexColor.a < texture(DissolveMaskSampler, texCoord0).a) {
        discard;
    }
    // The dissolve effect entirely replaces translucency
    faceVertexColor.a = 1.0;
    #endif

    color *= faceVertexColor * ColorModulator;

    #ifdef GLINT
    color.a = max(color.a, GlintAlpha);
    #endif

    #ifdef OIT_ALPHA_ONLY
    executeAlphaOnlyPhase(gl_FragCoord.z, color.a);
    #else
    fragColor = calculateFinalColor(color);
    #endif
}
'''


# --------------------------------------------------------------------------------------------
# Targets
# --------------------------------------------------------------------------------------------

DECL_CLASSIC = {
    "vs": "uniform sampler2D Sampler0;\nflat out int sgimpPart;   // -1 = vanilla vertex, else part code 1..7\n\n",
    "fs": "flat in int sgimpPart;\n\n",
}
DECL_VULKAN = {
    "vs": "uniform sampler2D Sampler0;\nlayout(location = 8) flat out int sgimpPart;   // -1 = vanilla vertex, else part code 1..7\n\n",
    "fs": "layout(location = 8) flat in int sgimpPart;\n\n",
}

TARGETS = {
    # key: (dir, title, vsh template, fsh template, declarations)
    "base": (".", "1.21.8 - 1.21.11", BASE_VSH, BASE_FSH, DECL_CLASSIC),
    "format_84": ("format_84", "26.1 - 26.1.2", F84_VSH, F84_FSH, DECL_CLASSIC),
    "format_88": ("format_88", "26.2", F88_VSH, F88_FSH, DECL_CLASSIC),
    "format_97": ("format_97", "26.3", F97_VSH, F97_FSH, DECL_VULKAN),
}
TARGET_CLIENTS = {
    "base": ["1.21.8", "1.21.11"],
    "format_84": ["26.1.2"],
    "format_88": ["26.2"],
    "format_97": ["26.3"],
}

_FIRST_DIRECTIVE = re.compile(r"^(#moj_import|#include|#if)", re.M)


def render(key: str) -> tuple[str, str]:
    _, title, vsh, fsh, decl = TARGETS[key]
    head = HEADER.format(version=title)
    out = []
    for text, kind, func in ((vsh, "vs", VS_FUNC), (fsh, "fs", FS_FUNC.replace("@BOX@", _box_glsl()))):
        text = text.replace(f"@{kind.upper()}_DECL@\n", decl[kind] + func + "\n")
        m = _FIRST_DIRECTIVE.search(text)
        text = text[:m.start()] + head + text[m.start():]
        out.append(text)
    return out[0], out[1]


def out_dir(root: Path, key: str) -> Path:
    d = TARGETS[key][0]
    return (root if d == "." else root / d) / "assets/minecraft/shaders/core"


# --------------------------------------------------------------------------------------------
# --check
# --------------------------------------------------------------------------------------------

_COMMON = [
    [], ["ALPHA_CUTOUT=0.1"], ["ALPHA_CUTOUT=0.1", "NO_OVERLAY"], ["NO_OVERLAY"], ["EMISSIVE"],
    ["APPLY_TEXTURE_MATRIX"], ["NO_CARDINAL_LIGHTING"], ["PER_FACE_LIGHTING"],
    ["ALPHA_CUTOUT=0.1", "PER_FACE_LIGHTING", "NO_OVERLAY", "EMISSIVE", "APPLY_TEXTURE_MATRIX"],
    ["NO_CARDINAL_LIGHTING", "NO_OVERLAY", "EMISSIVE"],
]
_OIT = ["OIT", "OIT_COEFF_COUNT=8", "OIT_WAVELET_RANK=2", "OIT_COEFF_ATTACHMENT_COUNT=2"]
VARIANTS = {
    "base": _COMMON,
    "format_84": _COMMON + [["DISSOLVE"], ["DISSOLVE", "PER_FACE_LIGHTING"]],
    "format_88": _COMMON + [["DISSOLVE"], ["DISSOLVE", "PER_FACE_LIGHTING"]],
    "format_97": _COMMON + [
        ["DISSOLVE"], ["DISSOLVE", "PER_FACE_LIGHTING"], ["GLINT"], ["GLINT", "PER_FACE_LIGHTING", "ALPHA_CUTOUT=0.1"],
        ["OIT_ADDITIVE"],
        _OIT + ["OIT_ALPHA_ONLY", "OIT_DEPTH_BOUNDS"],
        _OIT + ["OIT_ALPHA_ONLY", "OIT_TRANSMITTANCE"],
        _OIT + ["OIT_ACCUMULATE"],
        _OIT + ["OIT_ACCUMULATE", "GLINT", "PER_FACE_LIGHTING"],
    ],
}
# 1.21.8's light.glsl predates PER_FACE_LIGHTING
UNSUPPORTED = {"1.21.8": {"PER_FACE_LIGHTING"}}


def check(root: Path, overrides: dict[str, str], strict: bool, keep: Path | None) -> int:
    selftest()
    failures = 0
    skipped = 0
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        for key in TARGETS:
            vsh, fsh = render(key)
            for client in TARGET_CLIENTS[key]:
                inc = _bs.find_includes(client, work, overrides)
                if inc is None or not inc.is_dir():
                    print(f"SKIP {key} against {client}: no client jar / include dir (use --includes {client}=PATH)")
                    skipped += 1
                    continue
                for di, defs in enumerate(VARIANTS[key]):
                    if UNSUPPORTED.get(client, set()) & {d.split("=")[0] for d in defs}:
                        continue
                    for stage, text, ext in (("vert", vsh, "vsh"), ("frag", fsh, "fsh")):
                        src = _bs.expand(text, inc)
                        tag = f"{key}-{client}-v{di}.{ext}"
                        label = f"{key}/{client}/{ext} [{' '.join(defs) or 'no defines'}]"
                        if key == "format_97":
                            tool = ["glslc", f"-fshader-stage={stage}", "--target-env=vulkan1.2",
                                    "-fauto-bind-uniforms", "-DRENDERPEARL_DEPTH_IS_ZERO_TO_ONE=1",
                                    "-o", "/dev/null"] + [f"-D{d}" for d in defs]
                        else:
                            pre = "".join(f"#define {d.replace('=', ' ')}\n" for d in defs)
                            src = re.sub(r"^(#version[^\n]*\n)", lambda m: m.group(1) + pre, src, count=1, flags=re.M)
                            tool = ["glslangValidator", "-S", stage]
                        ok, out = _bs.run_one(tool, src, work, tag)
                        if keep is not None:
                            keep.mkdir(parents=True, exist_ok=True)
                            (keep / tag).write_text((work / tag).read_text())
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
                    help="write nothing; run the remap self test and compile every variant against each client's includes")
    ap.add_argument("--includes", action="append", default=[], metavar="VERSION=PATH",
                    help="client jar or shaders/include dir for a version (1.21.8, 1.21.11, 26.1.2, 26.2, 26.3); "
                         "default ~/.minecraft/versions/<v>/<v>.jar")
    ap.add_argument("--strict", action="store_true", help="--check fails when a client's includes are missing")
    ap.add_argument("--keep", type=Path, help="--check: copy the expanded sources here")
    args = ap.parse_args()

    if args.check:
        ov = dict(s.split("=", 1) for s in args.includes)
        sys.exit(1 if check(args.root, ov, args.strict, args.keep) else 0)

    selftest()
    for key in TARGETS:
        out = out_dir(args.root, key)
        out.mkdir(parents=True, exist_ok=True)
        vsh, fsh = render(key)
        (out / "entity.vsh").write_text(vsh)
        (out / "entity.fsh").write_text(fsh)
        print(f"wrote {out.relative_to(args.root)}/entity.{{vsh,fsh}}")


if __name__ == "__main__":
    main()
