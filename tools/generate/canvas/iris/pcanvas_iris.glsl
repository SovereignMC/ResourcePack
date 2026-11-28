// PlaneChase head canvas, Iris / OptiFine adapter over the shared decoder (palette format 4,
// lib/pcanvas_core.glsl, written next to this file by canvas_gen.py --iris). With a shader pack
// active Iris replaces every vanilla core shader, so the resource pack's
// rendertype_item_entity_translucent_cull never runs and a canvas draws as header tiles. A shader
// pack renders canvases only when its entity programs include this file (gbuffers_entities, plus
// gbuffers_entities_translucent where the host has one: the canvas carrier uses the translucent item
// sheet). Without a shader pack (Iris installed, shaders off) the resource pack's core shaders run
// as in vanilla and nothing here is needed.
//
// Vertex stage: define PCANVAS_VERTEX, include, then after the host computes gl_Position:
//     int canvas = pcanvasVertex(gtexture, position, color, uv0, modelView);
//     if (canvas == PCANVAS_HIDDEN) gl_Position = PC_CULLED_VERTEX;
//     else if (canvas == PCANVAS_VISIBLE) hostColor = vec4(pcanvasTint(), 1.0);
// (compatibility hosts pass gl_Vertex.xyz, gl_Color, gl_MultiTexCoord0.xy, gl_ModelViewMatrix;
// core hosts vaPosition + chunkOffset, vaColor, vaUV0, modelViewMatrix). A white vertex leaves
// before any texture read, so other entities pay one compare.
// Fragment stage: put "#extension GL_ARB_derivative_control : enable" and
// "#extension GL_ARB_conservative_depth : enable" right after #version, define PCANVAS_FRAGMENT,
// include, then at the top of main():
//     PCanvasHit hit;
//     bool isCanvas = pcanvasFragment(gtexture, gbufferProjection, hit);
//     gl_FragDepth = isCanvas ? hit.depth : gl_FragCoord.z;
//     if (isCanvas) { albedo = hit.albedo; viewPos = hit.viewPos; normal = hit.viewNormal; }
// A full-cube fragment is one texel fetch at its own depth; any other shape ray casts its cell.
// Proxies face outward, so the depth write is declared depth_greater. The canvas has no tangent,
// normal or specular map; debug views set hit.debug (write hit.albedo unlit). For correct shadows
// add the same two calls to shadow.vsh / shadow.fsh with the shadow projection.

#ifndef PCANVAS_IRIS_GLSL
#define PCANVAS_IRIS_GLSL

#include "/lib/pcanvas_core.glsl"

#if defined GL_ARB_derivative_control
#define PC_DFDX dFdxFine
#define PC_DFDY dFdyFine
#else
#define PC_DFDX dFdx
#define PC_DFDY dFdy
#endif

#ifdef PCANVAS_VERTEX

flat out int pcShape;
flat out int pcMode;
flat out int pcFace;
flat out int pcFast;
flat out int pcTranslucent;
flat out ivec2 pcOrigin;
flat out ivec2 pcTile;
flat out vec4 pcUvBounds;
flat out vec2 pcUvStart;
flat out vec4 pcUvAxes;
flat out vec3 pcCamera;
flat out mat4 pcModelView;
flat out ivec4 pcInfo;
flat out vec3 pcBoxLo;
flat out vec3 pcBoxHi;
out vec2 pcFaceParam;
out vec3 pcLocal;
out vec3 pcView;

vec3 pcTintOut;

vec3 pcanvasTint() {
    return pcTintOut;
}

int pcanvasVertex(sampler2D atlas, vec3 position, vec4 color, vec2 uv0, mat4 modelView) {
    pcView = position;
    pcModelView = modelView;
    pcCamera = vec3(0.0);
    pcInfo = ivec4(0);
    pcBoxLo = vec3(0.0);
    pcBoxHi = vec3(0.0);
    pcFast = 0;
    pcTranslucent = 0;
    pcTile = ivec2(0);
    pcUvBounds = vec4(0.0);
    pcFaceParam = vec2(0.0);
    pcUvStart = vec2(0.0);
    pcUvAxes = vec4(0.0);
    pcTintOut = vec3(1.0);
    int vertex;
    int flags;
    int canvas = pcanvasVertexInfo(atlas, uv0, color, pcShape, pcMode, pcFace, vertex, pcOrigin, pcLocal, pcInfo, flags);
    if (canvas == PCANVAS_HIDDEN) {
        pcShape = -1;
    } else if (canvas == PCANVAS_VISIBLE) {
        pcFast = (flags & PC_FLAG_FULL_CUBE) != 0 && pcMode == 0 ? 1 : 0;
        if (pcFast == 1) {
            pcanvasFaceTexture(atlas, uv0, pcOrigin, pcInfo, pcFace, vertex, pcTile, pcFaceParam, pcUvStart, pcUvAxes, pcUvBounds, pcTintOut, pcTranslucent);
        } else {
            pcanvasShapeBox(atlas, pcOrigin, pcShape, pcBoxLo, pcBoxHi);
            pcCamera = -(transpose(mat3(modelView)) * modelView[3].xyz);
        }
    }
    return canvas;
}

#endif

#ifdef PCANVAS_FRAGMENT

#ifdef GL_ARB_conservative_depth
layout(depth_greater) out float gl_FragDepth;
#endif

flat in int pcShape;
flat in int pcMode;
flat in int pcFace;
flat in int pcFast;
flat in int pcTranslucent;
flat in ivec2 pcOrigin;
flat in ivec2 pcTile;
flat in vec4 pcUvBounds;
flat in vec2 pcUvStart;
flat in vec4 pcUvAxes;
flat in vec3 pcCamera;
flat in mat4 pcModelView;
flat in ivec4 pcInfo;
flat in vec3 pcBoxLo;
flat in vec3 pcBoxHi;
in vec2 pcFaceParam;
in vec3 pcLocal;
in vec3 pcView;

struct PCanvasHit {
    vec4 albedo;
    vec3 modelPos;
    vec3 modelNormal;
    vec3 viewPos;
    vec3 viewNormal;
    float depth;
    bool debug;
};

bool pcanvasFragment(sampler2D atlas, mat4 projection, out PCanvasHit hit) {
    hit.albedo = vec4(0.0);
    hit.modelPos = pcView;
    hit.modelNormal = PC_DIRECTIONS[pcFace];
    hit.viewPos = (pcModelView * vec4(pcView, 1.0)).xyz;
    hit.viewNormal = vec3(0.0, 0.0, 1.0);
    hit.depth = gl_FragCoord.z;
    hit.debug = false;
    if (pcShape == 0) {
        return false;
    }
    if (pcShape < 0) {
        discard;
    }
    if (pcFast == 1) {
        vec4 texel = pcanvasFaceTexel(atlas, pcTile, pcFaceParam, pcUvStart, pcUvAxes, pcUvBounds, pcTranslucent);
        if (texel.a < 0.1) {
            discard;
        }
        vec3 n = normalize(cross(PC_DFDX(pcView), PC_DFDY(pcView)));
        vec3 viewNormal = normalize(mat3(pcModelView) * n);
        if (dot(viewNormal, hit.viewPos) > 0.0) {
            n = -n;
            viewNormal = -viewNormal;
        }
        hit.albedo = texel;
        hit.modelNormal = n;
        hit.viewNormal = viewNormal;
        return true;
    }
    mat3 basis;
    mat3 toLocal;
    if (!pcanvasBasis(pcFace, PC_DFDX(pcView), PC_DFDY(pcView), PC_DFDX(pcLocal), PC_DFDY(pcLocal), basis, toLocal)) {
        discard;
    }
    if (pcMode != 0) {
        hit.debug = true;
        hit.albedo = vec4(pcLocal, 1.0);
        return true;
    }
    vec4 albedo;
    vec3 position;
    vec3 normal;
    if (!pcanvasTrace(atlas, pcOrigin, pcInfo, pcBoxLo, pcBoxHi, pcLocal, pcView, pcCamera, basis, toLocal, albedo, position, normal)) {
        discard;
    }
    hit.albedo = albedo;
    hit.modelPos = position;
    hit.modelNormal = normal;
    hit.viewPos = (pcModelView * vec4(position, 1.0)).xyz;
    hit.viewNormal = normalize(mat3(pcModelView) * normal);
    vec4 clip = projection * vec4(hit.viewPos, 1.0);
    hit.depth = max(gl_FragCoord.z, clip.z / clip.w * 0.5 + 0.5);
    return true;
}

#endif

#endif
