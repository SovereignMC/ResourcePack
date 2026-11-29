#version 150

// Vanilla core/entity (1.21.8 - 1.21.11) + the PlaneChase head canvas decoder (palette format 4,
// planechase:pcanvas.glsl). core/entity is shared by every entity pipeline through defines
// (ALPHA_CUTOUT, NO_CARDINAL_LIGHTING, EMISSIVE, NO_OVERLAY, APPLY_TEXTURE_MATRIX, and from 1.21.11
// PER_FACE_LIGHTING); every one of them behaves like vanilla for a non-canvas vertex. One file serves
// both versions: it declares #version 150 (1.21.8 runs an OpenGL 3.2 context that rejects 330) and
// keeps the 1.21.11-only light functions under PER_FACE_LIGHTING.
//
// The canvas path is the one of item_translucent_cull.vsh: a white vertex skips it with no texture read,
// hidden cells and occluded faces move outside the clip volume, a full-cube face gets its real texture
// corner, tint and face lighting here, any other shape reads its bounding box and passes the camera
// for the fragment ray cast. The lightmap multiplies in the fragment shader as in vanilla; canvas
// vertices never take the overlay (the fragment shader skips it).
// PlaneChase spawns opaque canvas tiles as a minecraft:stone item stack (cutout block layer, drawn by
// this program, unsorted) and translucent ones on paper (item_entity_translucent_cull).

#moj_import <minecraft:light.glsl>
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <planechase:pcanvas.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in ivec2 UV1;
in ivec2 UV2;
in vec3 Normal;

uniform sampler2D Sampler0;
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
flat out int pcShape;
flat out int pcMode;
flat out int pcFace;
flat out int pcFast;
flat out int pcTranslucent;
flat out ivec2 pcOrigin;
flat out ivec2 pcTile;
flat out ivec4 pcInfo;
flat out vec4 pcUvBounds;
flat out vec2 pcUvStart;
flat out vec4 pcUvAxes;
flat out vec3 pcBoxLo;
flat out vec3 pcBoxHi;
flat out vec3 pcCamera;
flat out vec3 pcTint;
out vec2 pcFaceParam;
out vec3 pcLocal;
out vec3 pcView;

void main() {
    gl_Position = ProjMat * ModelViewMat * vec4(Position, 1.0);

    sphericalVertexDistance = fog_spherical_distance(Position);
    cylindricalVertexDistance = fog_cylindrical_distance(Position);

    pcFast = 0;
    pcTranslucent = 0;
    pcTile = ivec2(0);
    pcInfo = ivec4(0);
    pcUvBounds = vec4(0.0);
    pcBoxLo = vec3(0.0);
    pcBoxHi = vec3(0.0);
    pcCamera = vec3(0.0);
    pcTint = vec3(1.0);
    pcFaceParam = vec2(0.0);
    pcUvStart = vec2(0.0);
    pcUvAxes = vec4(0.0);
    pcView = Position;
    int pcVertex;
    int flags;
    int canvas = pcanvasVertexInfo(Sampler0, UV0, Color, pcShape, pcMode, pcFace, pcVertex, pcOrigin, pcLocal, pcInfo, flags);

    vec4 baseColor = Color;
    if (canvas != PCANVAS_NONE) {
        if (canvas == PCANVAS_HIDDEN) {
            pcShape = -1;
            gl_Position = PC_CULLED_VERTEX;
        } else {
            pcFast = (flags & PC_FLAG_FULL_CUBE) != 0 && pcMode == 0 ? 1 : 0;
            if (pcFast == 1) {
                pcanvasFaceTexture(Sampler0, UV0, pcOrigin, pcInfo, pcFace, pcVertex, pcTile, pcFaceParam, pcUvStart, pcUvAxes, pcUvBounds, pcTint, pcTranslucent);
            } else {
                pcanvasShapeBox(Sampler0, pcOrigin, pcShape, pcBoxLo, pcBoxHi);
                pcCamera = -(transpose(mat3(ModelViewMat)) * ModelViewMat[3].xyz);
            }
            baseColor = vec4(pcTint, 1.0);
        }
#ifdef PER_FACE_LIGHTING
        vec4 canvasLit = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, baseColor);
        vertexPerFaceColorBack = canvasLit;
        vertexPerFaceColorFront = canvasLit;
#else
        vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, baseColor);
#endif
    } else {
#ifdef PER_FACE_LIGHTING
        vec2 light = minecraft_compute_light(Light0_Direction, Light1_Direction, Normal);
        vertexPerFaceColorBack = minecraft_mix_light_separate(-light, Color);
        vertexPerFaceColorFront = minecraft_mix_light_separate(light, Color);
#elif defined(NO_CARDINAL_LIGHTING)
        vertexColor = Color;
#else
        vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color);
#endif
    }
#ifndef EMISSIVE
    lightMapColor = texelFetch(Sampler2, UV2 / 16, 0);
#endif
    overlayColor = texelFetch(Sampler1, UV1, 0);

    texCoord0 = UV0;
#ifdef APPLY_TEXTURE_MATRIX
    texCoord0 = (TextureMat * vec4(UV0, 0.0, 1.0)).xy;
#endif
}
