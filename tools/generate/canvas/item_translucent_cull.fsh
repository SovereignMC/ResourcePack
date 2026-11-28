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

// PlaneChase head canvas (palette format 4, planechase:pcanvas.glsl): a full-cube proxy fragment is
// one nearest texel of its face, lit per vertex like vanilla and at its own depth; any other proxy
// fragment ray casts its cell's shape and shades the hit like a block display. With PC_EXACT_DEPTH 1
// (pcanvas.glsl, the default) a ray-cast hit writes its own depth; outward proxies keep the hit behind
// the face, so the write is declared depth_greater and early depth rejection stays on where the
// driver has GL_ARB_conservative_depth. A shader that writes gl_FragDepth must write it on every
// path, which costs every item drawn with this program; PC_EXACT_DEPTH 0 drops the write entirely
// (hits keep the proxy face's depth: entities inside a non-cube cell, such as a player standing on
// a slab, then draw behind its proxy face).

// Vanilla rendertype_item_entity_translucent_cull + SovereignMC gun viewmodel lighting.
// Arm texels (sgvmGun == 2) take their colour from the tint and are shaded like the gun.
// See the .vsh for credits (objmc by Godlander, MIT).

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
in vec4 vertexColor;
in vec2 texCoord0;
in vec2 texCoord1;
in vec4 sgvmLight;
in vec3 sgvmPos;
flat in int sgvmGun;
flat in vec4 sgvmColor;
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

void main() {
    if (pcShape != 0) {
        if (pcShape < 0) {
            discard;
        }
        if (pcFast == 1) {
            vec4 texel = pcanvasFaceTexel(Sampler0, pcTile, pcFaceParam, pcUvStart, pcUvAxes, pcUvBounds, pcTranslucent);
            if (texel.a < 0.1) {
                discard;
            }
            PC_WRITE_DEPTH(gl_FragCoord.z);
            fragColor = apply_fog(texel * vertexColor * ColorModulator, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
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
        vec4 shaded = albedo * minecraft_mix_light(Light0_Direction, Light1_Direction, normal, vec4(1.0)) * sgvmLight * ColorModulator;
#if PC_EXACT_DEPTH
        vec4 clip = ProjMat * ModelViewMat * vec4(hit, 1.0);
        PC_WRITE_DEPTH(max(gl_FragCoord.z, clip.z / clip.w * 0.5 + 0.5));
#endif
        fragColor = apply_fog(shaded, fog_spherical_distance(hit), fog_cylindrical_distance(hit), FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
        return;
    }
    PC_WRITE_DEPTH(gl_FragCoord.z);
    vec4 color = texture(Sampler0, texCoord0);
    if (sgvmGun == 2) {
        // skinned arm texel: flat colour from the tint (alpha 0 = transparent sleeve texel)
        if (sgvmColor.a < 0.5) {
            discard;
        }
        color = sgvmColor;
    }
    if (sgvmGun >= 1) {
        // flat face normal from the position derivatives (objmc)
        vec3 normal = normalize(cross(dFdx(sgvmPos), dFdy(sgvmPos)));
        color *= minecraft_mix_light(Light0_Direction, Light1_Direction, normal, vec4(1.0)) * sgvmLight;
    } else {
        color *= vertexColor;
    }
    color *= ColorModulator;
    if (color.a < 0.1) {
        discard;
    }
    fragColor = apply_fog(color, sphericalVertexDistance, cylindricalVertexDistance, FogEnvironmentalStart, FogEnvironmentalEnd, FogRenderDistanceStart, FogRenderDistanceEnd, FogColor);
}
