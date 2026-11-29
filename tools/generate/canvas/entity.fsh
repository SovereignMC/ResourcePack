#version 150
#extension GL_ARB_derivative_control : enable
#extension GL_ARB_conservative_depth : enable

precision highp float;
precision highp int;
#ifdef GL_ARB_derivative_control
#define PC_DFDX dFdxFine
#define PC_DFDY dFdyFine
#else
#define PC_DFDX dFdx
#define PC_DFDY dFdy
#endif

// Vanilla core/entity (1.21.8 - 1.21.11) + the PlaneChase head canvas decoder (palette format 4,
// planechase:pcanvas.glsl), the counterpart of entity.vsh (see its header) and of
// item_translucent_cull.fsh: a full-cube proxy fragment is one nearest texel of its face, any other
// proxy fragment ray casts its cell's shape. Canvas fragments take the alpha cutout (0.1 when the
// pipeline has ALPHA_CUTOUT, as vanilla) and the lightmap, never the overlay. PC_EXACT_DEPTH is
// handled as in the item shader: gl_FragDepth is written on every path when it is enabled, which is
// every entity drawn with this program.

#moj_import <minecraft:light.glsl>
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <planechase:pcanvas.glsl>

#if PC_EXACT_DEPTH
#ifdef GL_ARB_conservative_depth
layout(depth_greater) out float gl_FragDepth;
#endif
#define PC_WRITE_DEPTH(value) gl_FragDepth = (value)
#else
#define PC_WRITE_DEPTH(value)
#endif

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
flat in int pcShape;
flat in int pcMode;
flat in int pcFace;
flat in int pcFast;
flat in int pcTranslucent;
flat in ivec2 pcOrigin;
flat in ivec2 pcTile;
flat in ivec4 pcInfo;
flat in vec4 pcUvBounds;
flat in vec2 pcUvStart;
flat in vec4 pcUvAxes;
flat in vec3 pcBoxLo;
flat in vec3 pcBoxHi;
flat in vec3 pcCamera;
flat in vec3 pcTint;
in vec2 pcFaceParam;
in vec3 pcLocal;
in vec3 pcView;

out vec4 fragColor;

// The pipeline's alpha cutout threshold, 0 (keep everything) without ALPHA_CUTOUT.
#ifdef ALPHA_CUTOUT
#define PC_CUTOUT (ALPHA_CUTOUT)
#else
#define PC_CUTOUT 0.0
#endif

vec4 pcLightmap() {
#ifdef EMISSIVE
    return vec4(1.0);
#else
    return lightMapColor;
#endif
}

void main() {
    if (pcShape != 0) {
        if (pcShape < 0) {
            discard;
        }
        if (pcFast == 1) {
            vec4 texel = pcanvasFaceTexel(Sampler0, pcTile, pcFaceParam, pcUvStart, pcUvAxes, pcUvBounds, pcTranslucent);
            if (texel.a < max(PC_CUTOUT, 0.1)) {
                discard;
            }
            PC_WRITE_DEPTH(gl_FragCoord.z);
#ifdef PER_FACE_LIGHTING
            vec4 lit = gl_FrontFacing ? vertexPerFaceColorFront : vertexPerFaceColorBack;
#else
            vec4 lit = vertexColor;
#endif
            fragColor = apply_fog(texel * lit * ColorModulator * pcLightmap(), sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
            return;
        }
        mat3 basis;
        mat3 toLocal;
        if (!pcanvasBasis(pcFace, PC_DFDX(pcView), PC_DFDY(pcView), PC_DFDX(pcLocal), PC_DFDY(pcLocal), basis, toLocal)) {
            discard;
        }
        if (pcMode == 1) {
            PC_WRITE_DEPTH(gl_FragCoord.z);
            fragColor = vec4(pcLocal, 1.0);
            return;
        }
        vec4 albedo;
        vec3 hit;
        vec3 normal;
        if (!pcanvasTrace(Sampler0, pcOrigin, pcInfo, pcBoxLo, pcBoxHi, pcLocal, pcView, pcCamera, basis, toLocal, albedo, hit, normal)) {
            discard;
        }
        vec4 shaded = albedo * minecraft_mix_light(Light0_Direction, Light1_Direction, normal, vec4(1.0)) * ColorModulator * pcLightmap();
#if PC_EXACT_DEPTH
        vec4 clip = ProjMat * ModelViewMat * vec4(hit, 1.0);
        PC_WRITE_DEPTH(max(gl_FragCoord.z, clip.z / clip.w * 0.5 + 0.5));
#endif
        fragColor = apply_fog(shaded, fog_spherical_distance(hit), fog_cylindrical_distance(hit), FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
        return;
    }
    PC_WRITE_DEPTH(gl_FragCoord.z);
    vec4 color = texture(Sampler0, texCoord0);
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
