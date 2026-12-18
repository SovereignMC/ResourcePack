#version 150

// Vanilla rendertype_item_entity_translucent_cull (1.21.8 - 1.21.11) + the SovereignMC gun
// viewmodel decoder ("sgvm"). Derived from objmc by Godlander (MIT, see LICENSE-OBJMC):
// the face-header / topleft-marker trick, first-person hand detection and the camera-space
// offset are objmc's. The data layout is our own skeletal variant: static per-vertex rest
// positions + one 3x4 matrix per bone per tick, written by tools/generate/guns/viewmodel_bake.py.
//
// Only item models whose texture carries the sgvm marker are affected, and only in the
// first-person hand. Everything else renders exactly like vanilla.
//
// Tint contract (custom_model_data colors[k], V = 0xRRGGBB, shared with SovereignGuns):
//   C = V >> 13: animation = C / 160, start game tick = C % 160 (160 divides 24000).
//   P = V & 0x1FFF: colour R4 = P >> 9, G5 = (P >> 4) & 31, B4 = P & 15; P == 0x0010 = transparent.
// Gun quads (tintindex 0) use C only. Arm quads (vertex flag 1, one per skin texel, tintindex = slot)
// use C for the same playback and P as a flat colour: the arms animate with the gun, per frame.

#moj_import <minecraft:light.glsl>
#moj_import <minecraft:fog.glsl>
#moj_import <minecraft:dynamictransforms.glsl>
#moj_import <minecraft:projection.glsl>
#moj_import <minecraft:globals.glsl>

in vec3 Position;
in vec4 Color;
in vec2 UV0;
in vec2 UV1;
in ivec2 UV2;
in vec3 Normal;

uniform sampler2D Sampler0;
uniform sampler2D Sampler2;

out float sphericalVertexDistance;
out float cylindricalVertexDistance;
out vec4 vertexColor;
out vec2 texCoord0;
out vec2 texCoord1;
out vec2 texCoord2;
out vec4 sgvmLight;
out vec3 sgvmPos;
flat out int sgvmGun;
flat out vec4 sgvmColor;

ivec4 sgvmTexel(ivec2 p) {
    return ivec4(texelFetch(Sampler0, p, 0) * 255.0 + 0.5);
}

// pixel at linear index i of a block of rows starting at `row`, `w` pixels wide
ivec4 sgvmAt(ivec2 tl, int w, int row, int i) {
    return sgvmTexel(tl + ivec2(i % w, row + i / w));
}

float sgvmFixed(ivec4 c) {
    return float(c.r * 65536 + c.g * 256 + c.b - 8388608) / 65536.0;
}

// first person hand item projection (objmc, "Balint nonsense": near plane 0.05)
bool sgvmIsHand(mat4 proj) {
    return abs(proj[3][2] + 0.10005) < 0.00001;
}

vec3 sgvmBone(ivec2 tl, int w, int row, int frame, int nbones, int bone, vec3 p) {
    int base = (frame * nbones + bone) * 12;
    float m[12];
    for (int j = 0; j < 12; j++) {
        m[j] = sgvmFixed(sgvmAt(tl, w, row, base + j));
    }
    return vec3(
        m[0] * p.x + m[1] * p.y + m[2] * p.z + m[9],
        m[3] * p.x + m[4] * p.y + m[5] * p.z + m[10],
        m[6] * p.x + m[7] * p.y + m[8] * p.z + m[11]
    );
}

// ---- vanilla hand swing compensation ---------------------------------------------------------
// The display translation cancels the hand origin (viewmodel_bake.ARM_ORIGIN), so the anchor
// sits at the eye and the offsets are camera space. ItemInHandRenderer.swingArm (left click, and
// every use that swings: fishing rod cast and reel) translates the hand and rotates it about the
// hand origin by up to 80 degrees; that swings the anchor on a ~1 block lever and the whole
// viewmodel flew up to 1.1 blocks away and back. The swing is a one-parameter pose (progress s),
// so recover s from the anchor (x and z only: y also carries the equip dip) and the dummy faces'
// normal (the north face, -Z at rest), then subtract the anchor shift of that s. Hand-space
// rotations that are not the swing (view bob, hand lag, hurt shake) move neither the anchor at
// rest nor the fit past the dead zone, so they keep their old (anchor-only) effect.
const vec3 SGVM_ARM_ORIGIN = vec3(0.56, -0.52, -0.72);
const float SGVM_PI = 3.14159265;

mat3 sgvmRotX(float deg) {
    float a = radians(deg);
    return mat3(1.0, 0.0, 0.0, 0.0, cos(a), sin(a), 0.0, -sin(a), cos(a));
}

mat3 sgvmRotY(float deg) {
    float a = radians(deg);
    return mat3(cos(a), 0.0, -sin(a), 0.0, 1.0, 0.0, sin(a), 0.0, cos(a));
}

mat3 sgvmRotZ(float deg) {
    float a = radians(deg);
    return mat3(cos(a), sin(a), 0.0, -sin(a), cos(a), 0.0, 0.0, 0.0, 1.0);
}

// r = sqrt(swing progress); applyItemArmAttackTransform, right hand
mat3 sgvmSwingRot(float r) {
    float s = r * r;
    float yRot = sin(s * s * SGVM_PI);
    float xzRot = sin(r * SGVM_PI);
    return sgvmRotY(45.0 - 20.0 * yRot) * sgvmRotZ(-20.0 * xzRot) * sgvmRotX(-80.0 * xzRot) * sgvmRotY(-45.0);
}

// anchor shift of swing progress r * r: swingArm translation + the rotated eye offset
vec3 sgvmSwingShift(float r, mat3 rot) {
    vec3 t = vec3(-0.4 * sin(r * SGVM_PI), 0.2 * sin(r * 2.0 * SGVM_PI), -0.2 * sin(r * r * SGVM_PI));
    return t + SGVM_ARM_ORIGIN - rot * SGVM_ARM_ORIGIN;
}

float sgvmSwingCost(float r, vec3 anchor, vec3 normal) {
    mat3 rot = sgvmSwingRot(r);
    vec3 d = anchor - sgvmSwingShift(r, rot);
    vec3 dn = normal - rot * vec3(0.0, 0.0, -1.0);
    return d.x * d.x + d.z * d.z + 0.1 * dot(dn, dn);
}

// ternary search of the cost minimum within one grid step of r0
float sgvmSwingRefine(float r0, vec3 anchor, vec3 normal) {
    float lo = max(r0 - 1.0 / 24.0, 0.0);
    float hi = min(r0 + 1.0 / 24.0, 1.0);
    for (int i = 0; i < 10; i++) {
        float a = lo + (hi - lo) / 3.0;
        float b = hi - (hi - lo) / 3.0;
        if (sgvmSwingCost(a, anchor, normal) < sgvmSwingCost(b, anchor, normal)) {
            hi = b;
        } else {
            lo = a;
        }
    }
    return 0.5 * (lo + hi);
}

// Hand-space anchor shift caused by the vanilla swing (zero at rest), or the whole anchor when a
// mod moved the item somewhere no swing reaches. anchor / normal: hand space.
vec3 sgvmUnswing(vec3 anchor, vec3 normal) {
    normal = normalize(normal);
    float c0 = sgvmSwingCost(0.0, anchor, normal);
    if (c0 < 0.004) {
        return vec3(0.0);
    }
    // the anchor path is a thin loop through 0 (s = 0 and s = 1), so keep the best start and
    // end half candidates apart and refine both
    float lowR = 0.0;
    float lowC = 1e9;
    float highR = 1.0;
    float highC = 1e9;
    for (int i = 1; i <= 24; i++) {
        float r = float(i) / 24.0;
        float c = sgvmSwingCost(r, anchor, normal);
        if (r <= 0.5 && c < lowC) {
            lowC = c;
            lowR = r;
        } else if (r > 0.5 && c < highC) {
            highC = c;
            highR = r;
        }
    }
    lowR = sgvmSwingRefine(lowR, anchor, normal);
    highR = sgvmSwingRefine(highR, anchor, normal);
    lowC = sgvmSwingCost(lowR, anchor, normal);
    highC = sgvmSwingCost(highR, anchor, normal);
    float r = lowC < highC ? lowR : highR;
    float best = min(lowC, highC);
    vec3 shift = best < c0 ? smoothstep(0.004, 0.012, c0) * sgvmSwingShift(r, sgvmSwingRot(r)) : vec3(0.0);
    // A pose no vanilla swing explains comes from a client mod that changes the first-person item
    // transform (OverflowAnimations' 1.7 fishing rod turns the item 180 degrees about Y, its legacy
    // item positions rotate and scale it): the anchor then sits up to ~1.5 blocks away and the fit
    // above adds a bogus shift. Cancel the anchor instead, so the viewmodel keeps its baked
    // camera-space rest pose. Vanilla residuals stay below ~0.3 (swing plus 30 degrees of hand lag);
    // the 1.7 rod gives ~3.
    return mix(shift, anchor, smoothstep(0.5, 1.0, min(best, c0)));
}

void main() {
    vec3 pos = Position;
    texCoord0 = UV0;
    texCoord1 = UV1;
    texCoord2 = UV2;
    sgvmGun = 0;
    sgvmColor = vec4(0.0);
    sgvmLight = texelFetch(Sampler2, UV2 / 16, 0);
    vertexColor = minecraft_mix_light(Light0_Direction, Light1_Direction, Normal, Color) * sgvmLight;

    if (sgvmIsHand(ProjMat)) {
        ivec2 atlas = textureSize(Sampler0, 0);
        ivec2 uv = ivec2(UV0 * vec2(atlas));
        ivec4 h = sgvmTexel(uv);
        ivec2 tl = uv - ivec2(h.r * 256 + h.g, h.b * 256 + h.a);
        if (tl.x >= 0 && tl.y >= 0 && tl.x < atlas.x && tl.y < atlas.y
                && sgvmTexel(tl) == ivec4(83, 71, 86, 77)) {
            // header: 1 = (width, texture height), 2 = (vertex count, bone count),
            //         3 = (texture row, vertex row), 4 = (frame row, animation count)
            ivec4 m1 = sgvmTexel(tl + ivec2(1, 0));
            ivec4 m2 = sgvmTexel(tl + ivec2(2, 0));
            ivec4 m3 = sgvmTexel(tl + ivec2(3, 0));
            ivec4 m4 = sgvmTexel(tl + ivec2(4, 0));
            int w = m1.r * 256 + m1.g;
            int texH = m1.b * 256 + m1.a;
            int nbones = m2.a;
            int rowTex = m3.r * 256 + m3.g;
            int rowVert = m3.b * 256 + m3.a;
            int rowFrame = m4.r * 256 + m4.g;
            int nanims = m4.b;

            // tint: C = V >> 13 -> animation / start tick, P = V & 0x1FFF -> arm colour
            ivec3 tint = ivec3(Color.rgb * 255.0 + 0.5);
            int tv = tint.r * 65536 + tint.g * 256 + tint.b;
            int ctrl = tv >> 13;
            int anim = ctrl / 160;
            int startTick = ctrl % 160;
            int pay = tv & 0x1FFF;
            if (anim >= nanims) anim = 0;
            ivec4 entry = sgvmTexel(tl + ivec2(8 + anim, 0));
            if (entry.b == 0) entry = sgvmTexel(tl + ivec2(8 + 2, 0)); // missing -> standing
            int start = entry.r * 256 + entry.g;
            int frames = max(entry.b, 1);
            bool loop = (entry.a & 1) == 1;

            float dt = mod(GameTime * 24000.0 - float(startTick), 160.0);
            if (dt >= 150.0) dt = 0.0; // client clock a little behind the start tick
            float t = loop ? mod(dt, float(frames)) : min(dt, float(frames - 1));
            int f0 = int(floor(t));
            float fr = t - float(f0);
            int f1 = f0 + 1;
            if (loop) {
                f0 = f0 % frames;
                f1 = f1 % frames;
            } else {
                f0 = min(f0, frames - 1);
                f1 = min(f1, frames - 1);
            }

            // static vertex: 5 pixels (x, y, z, bone|u, v)
            int vid = (((uv.y - tl.y - 1) * w) + (uv.x - tl.x)) * 4 + gl_VertexID % 4;
            int vbase = vid * 5;
            vec3 rest = vec3(
                sgvmFixed(sgvmAt(tl, w, rowVert, vbase)),
                sgvmFixed(sgvmAt(tl, w, rowVert, vbase + 1)),
                sgvmFixed(sgvmAt(tl, w, rowVert, vbase + 2))
            );
            ivec4 pu = sgvmAt(tl, w, rowVert, vbase + 3);
            ivec4 pv = sgvmAt(tl, w, rowVert, vbase + 4);
            int bone = pu.r;
            bool isArm = pv.r == 1;
            vec2 tuv = vec2(float(pu.g * 256 + pu.b), float(pv.g * 256 + pv.b)) / 65535.0;

            vec3 a = sgvmBone(tl, w, rowFrame, start + f0, nbones, bone, rest);
            vec3 b = sgvmBone(tl, w, rowFrame, start + f1, nbones, bone, rest);
            vec3 offset = mix(a, b, fr);

            // camera-space offset from the anchor (objmc): undo the model-view rotation so the
            // gun stays locked to the camera and only the anchor follows hand bob. Position and
            // Normal are hand space times the inverse model-view, so the vanilla swing is fitted in
            // hand space and its anchor shift removed with the offset (sgvmUnswing).
            vec3 swing = sgvmUnswing((ModelViewMat * vec4(Position, 1.0)).xyz, mat3(ModelViewMat) * Normal);
            pos = Position + (vec4(offset - swing, 0.0) * ModelViewMat).xyz;
            texCoord0 = (vec2(tl) + vec2(0.0, float(rowTex)) + tuv * vec2(float(w), float(texH))) / vec2(atlas);
            sgvmGun = 1;
            if (isArm) {
                sgvmGun = 2;
                sgvmColor = pay == 0x0010
                    ? vec4(0.0)
                    : vec4(float(pay >> 9) / 15.0, float((pay >> 4) & 31) / 31.0, float(pay & 15) / 15.0, 1.0);
            }
        }
    }

    sgvmPos = pos;
    gl_Position = ProjMat * ModelViewMat * vec4(pos, 1.0);
    sphericalVertexDistance = fog_spherical_distance(pos);
    cylindricalVertexDistance = fog_cylindrical_distance(pos);
}
