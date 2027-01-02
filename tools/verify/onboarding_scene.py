#!/usr/bin/env python3
"""Run the onboarding scene shader offscreen (EGL surfaceless, OpenGL 3.3) and test its contract.

    python3 -I tools/verify/onboarding_scene.py [--preview DIR] [--client-jar JAR]

It compiles the committed 1.21.11 text shader (assets/minecraft/shaders/core/rendertype_text.{vsh,fsh}) against
the client's own includes, feeds it glyph quads with the vertex data the client would send, and checks:

* the tagged glyph covers the whole screen (right third only, translucent, as a tooltip);
* its shadow quad draws nothing;
* a tag colour without the exact UVs, or on another atlas page, renders as ordinary text;
* the dialog column keeps at least 7:1 contrast against white text in every scene;
* the picture at the end of the GameTime day equals the one at its start;
* the scenes move, and no pixel area flashes faster than the contract allows;
* the Signal screens (scenes 7 and 8) cover the screen, their hover versions leave the vanilla buttons visible
  and the hovered poster stays under the cursor.

--preview DIR also writes PNGs of every scene at 854x480 and 1920x1080 with a mock 320 px dialog on top.
Needs numpy, Pillow, libEGL, libGL and a 1.21.11 client jar (default ~/.minecraft/versions).
"""
from __future__ import annotations

import argparse
import ctypes as C
import ctypes.util
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(str(ROOT / "tools/generate/boundaries"))
import boundary_shaders  # noqa: E402

PAGE = ROOT / "assets/sovereignmc/textures/font/onboarding/scene.png"
SIGNAL = ["title", "craftbuilder", "fisherman", "gunslinger", "engineer"]
SHADER = ROOT / "assets/minecraft/shaders/core/rendertype_text"
SCENES = ["space", "space_low", "sea", "dusk", "range", "factory", "landing"]

GL_FRAGMENT_SHADER, GL_VERTEX_SHADER = 0x8B30, 0x8B31


class GL:
    """Just enough of OpenGL through ctypes."""

    def __init__(self):
        os.environ.setdefault("EGL_PLATFORM", "surfaceless")
        egl = C.CDLL(ctypes.util.find_library("EGL") or "libEGL.so.1")
        egl.eglGetProcAddress.restype = C.c_void_p
        egl.eglGetProcAddress.argtypes = [C.c_char_p]
        get_display = C.CFUNCTYPE(C.c_void_p, C.c_uint, C.c_void_p, C.c_void_p)(
            egl.eglGetProcAddress(b"eglGetPlatformDisplayEXT"))
        dpy = C.c_void_p(get_display(0x31DD, None, None))  # EGL_PLATFORM_SURFACELESS_MESA
        egl.eglInitialize.argtypes = [C.c_void_p, C.c_void_p, C.c_void_p]
        if not egl.eglInitialize(dpy, None, None):
            raise SystemExit("eglInitialize failed")
        egl.eglBindAPI(0x30A2)  # EGL_OPENGL_API
        egl.eglCreateContext.restype = C.c_void_p
        egl.eglCreateContext.argtypes = [C.c_void_p] * 4
        attrs = (C.c_int * 7)(0x3098, 3, 0x30FB, 3, 0x30FD, 1, 0x3038)  # 3.3 core
        ctx = egl.eglCreateContext(dpy, None, None, attrs)
        egl.eglMakeCurrent.argtypes = [C.c_void_p] * 4
        if not ctx or not egl.eglMakeCurrent(dpy, None, None, ctx):
            raise SystemExit("no surfaceless OpenGL 3.3 context")
        self.egl = egl
        self.cache: dict[str, object] = {}

    def f(self, name, res, *args):
        if name not in self.cache:
            addr = self.egl.eglGetProcAddress(name.encode())
            self.cache[name] = C.CFUNCTYPE(res, *args)(addr)
        return self.cache[name]


U, I, F, P, S = C.c_uint, C.c_int, C.c_float, C.c_void_p, C.c_ssize_t


class Renderer:
    def __init__(self, vsh: str, fsh: str):
        gl = self.gl = GL()
        program = gl.f("glCreateProgram", U)()
        for kind, src in ((GL_VERTEX_SHADER, vsh), (GL_FRAGMENT_SHADER, fsh)):
            sh = gl.f("glCreateShader", U, U)(kind)
            text = C.c_char_p(src.encode())
            gl.f("glShaderSource", None, U, I, C.POINTER(C.c_char_p), P)(sh, 1, C.byref(text), None)
            gl.f("glCompileShader", None, U)(sh)
            ok = I()
            gl.f("glGetShaderiv", None, U, U, C.POINTER(I))(sh, 0x8B81, C.byref(ok))
            if not ok.value:
                log = C.create_string_buffer(8000)
                gl.f("glGetShaderInfoLog", None, U, I, P, P)(sh, 8000, None, log)
                raise SystemExit(log.value.decode())
            gl.f("glAttachShader", None, U, U)(program, sh)
        for loc, name in enumerate((b"Position", b"Color", b"UV0", b"UV2")):
            gl.f("glBindAttribLocation", None, U, U, C.c_char_p)(program, loc, name)
        gl.f("glLinkProgram", None, U)(program)
        ok = I()
        gl.f("glGetProgramiv", None, U, U, C.POINTER(I))(program, 0x8B82, C.byref(ok))
        if not ok.value:
            log = C.create_string_buffer(8000)
            gl.f("glGetProgramInfoLog", None, U, I, P, P)(program, 8000, None, log)
            raise SystemExit(log.value.decode())
        gl.f("glUseProgram", None, U)(program)
        self.program = program
        for unit, name in ((0, b"Sampler0"), (2, b"Sampler2")):
            loc = gl.f("glGetUniformLocation", I, U, C.c_char_p)(program, name)
            if loc >= 0:
                gl.f("glUniform1i", None, I, I)(loc, unit)
        vao = U()
        gl.f("glGenVertexArrays", None, I, C.POINTER(U))(1, C.byref(vao))
        gl.f("glBindVertexArray", None, U)(vao)
        # a white lightmap on unit 2 for the vanilla text path
        self.textures: dict[str, int] = {}
        self.texture("lightmap", np.full((16, 16, 4), 255, dtype=np.uint8), unit=2)
        self.vbo = U()
        gl.f("glGenBuffers", None, I, C.POINTER(U))(1, C.byref(self.vbo))
        self.ubos: dict[str, int] = {}
        self.fbo = None

    def block(self, name: str, members: dict[str, np.ndarray], binding: int):
        """Fill a std140 block by member offsets taken from the linked program."""
        gl, prog = self.gl, self.program
        index = gl.f("glGetUniformBlockIndex", U, U, C.c_char_p)(prog, name.encode())
        if index == 0xFFFFFFFF:
            return
        size = I()
        gl.f("glGetActiveUniformBlockiv", None, U, U, U, C.POINTER(I))(prog, index, 0x8A40, C.byref(size))
        data = bytearray(size.value)
        for member, value in members.items():
            cname = (C.c_char_p * 1)(member.encode())
            idx = U()
            gl.f("glGetUniformIndices", None, U, I, C.POINTER(C.c_char_p), C.POINTER(U))(prog, 1, cname, C.byref(idx))
            if idx.value == 0xFFFFFFFF:
                continue
            off = I()
            gl.f("glGetActiveUniformsiv", None, U, I, C.POINTER(U), U, C.POINTER(I))(
                prog, 1, C.byref(idx), 0x8A3B, C.byref(off))
            raw = value.tobytes()
            data[off.value:off.value + len(raw)] = raw
        if name not in self.ubos:
            buf = U()
            gl.f("glGenBuffers", None, I, C.POINTER(U))(1, C.byref(buf))
            self.ubos[name] = buf.value
        gl.f("glBindBuffer", None, U, U)(0x8A11, self.ubos[name])
        gl.f("glBufferData", None, U, S, P, U)(0x8A11, len(data), bytes(data), 0x88E8)
        gl.f("glBindBufferBase", None, U, U, U)(0x8A11, binding, self.ubos[name])
        gl.f("glUniformBlockBinding", None, U, U, U)(prog, index, binding)

    def texture(self, key: str, rgba: np.ndarray, unit: int = 0):
        gl = self.gl
        gl.f("glActiveTexture", None, U)(0x84C0 + unit)
        if key not in self.textures:
            tex = U()
            gl.f("glGenTextures", None, I, C.POINTER(U))(1, C.byref(tex))
            self.textures[key] = tex.value
            gl.f("glBindTexture", None, U, U)(0x0DE1, tex)
            gl.f("glTexImage2D", None, U, I, I, I, I, I, U, U, P)(
                0x0DE1, 0, 0x8058, rgba.shape[1], rgba.shape[0], 0, 0x1908, 0x1401, rgba.tobytes())
            for param in (0x2801, 0x2800):
                gl.f("glTexParameteri", None, U, U, I)(0x0DE1, param, 0x2600)
        gl.f("glBindTexture", None, U, U)(0x0DE1, self.textures[key])

    def target(self, w: int, h: int):
        gl = self.gl
        if self.fbo is None:
            self.fbo, self.rb = U(), U()
            gl.f("glGenFramebuffers", None, I, C.POINTER(U))(1, C.byref(self.fbo))
            gl.f("glGenRenderbuffers", None, I, C.POINTER(U))(1, C.byref(self.rb))
        gl.f("glBindRenderbuffer", None, U, U)(0x8D41, self.rb)
        gl.f("glRenderbufferStorage", None, U, U, I, I)(0x8D41, 0x8058, w, h)
        gl.f("glBindFramebuffer", None, U, U)(0x8D40, self.fbo)
        gl.f("glFramebufferRenderbuffer", None, U, U, U, U)(0x8D40, 0x8CE0, 0x8D41, self.rb)
        gl.f("glViewport", None, I, I, I, I)(0, 0, w, h)

    def draw(self, size, gui: int, quads, ticks: float, background=(0.0, 0.0, 0.0, 0.0)) -> np.ndarray:
        """quads: (page key, page rgba, x, y, w, h, (u0, v0, u1, v1), (r, g, b, a)) in GUI px. Returns RGBA rows."""
        gl = self.gl
        w, h = size
        gw, gh = w / gui, h / gui
        self.target(w, h)
        gl.f("glClearColor", None, F, F, F, F)(*background)
        gl.f("glClear", None, U)(0x4000)
        gl.f("glEnable", None, U)(0x0BE2)
        gl.f("glBlendFuncSeparate", None, U, U, U, U)(0x0302, 0x0303, 1, 0x0303)
        f32 = lambda *v: np.array(v, dtype=np.float32)
        proj = np.array([[2 / gw, 0, 0, 0], [0, -2 / gh, 0, 0], [0, 0, -1, 0], [-1, 1, 0, 1]], dtype=np.float32)
        identity = np.eye(4, dtype=np.float32)
        self.block("Projection", {"ProjMat": proj}, 0)
        self.block("DynamicTransforms", {"ModelViewMat": identity, "ColorModulator": f32(1, 1, 1, 1),
                                         "ModelOffset": f32(0, 0, 0), "TextureMat": identity}, 1)
        self.block("Globals", {"ScreenSize": f32(w, h), "GameTime": f32(ticks / 24000.0)}, 2)
        self.block("Fog", {"FogColor": f32(0, 0, 0, 0), "FogEnvironmentalStart": f32(1e6),
                           "FogEnvironmentalEnd": f32(2e6), "FogRenderDistanceStart": f32(1e6),
                           "FogRenderDistanceEnd": f32(2e6)}, 3)
        vertex = np.dtype([("pos", "f4", 3), ("color", "u1", 4), ("uv", "f4", 2), ("light", "i2", 2)])
        for key, rgba, x, y, qw, qh, (u0, v0, u1, v1), color in quads:
            self.texture(key, rgba)
            corners = [(x, y, u0, v0), (x, y + qh, u0, v1), (x + qw, y + qh, u1, v1), (x + qw, y, u1, v0)]
            data = np.array([((cx, cy, 0.0), color, (cu, cv), (240, 240))
                             for cx, cy, cu, cv in (corners[i] for i in (0, 1, 2, 0, 2, 3))], dtype=vertex)
            gl.f("glBindBuffer", None, U, U)(0x8892, self.vbo)
            gl.f("glBufferData", None, U, S, P, U)(0x8892, data.nbytes, data.tobytes(), 0x88E8)
            ptr = gl.f("glVertexAttribPointer", None, U, I, U, C.c_ubyte, I, P)
            ptr(0, 3, 0x1406, 0, vertex.itemsize, P(0))
            ptr(1, 4, 0x1401, 1, vertex.itemsize, P(12))
            ptr(2, 2, 0x1406, 0, vertex.itemsize, P(16))
            gl.f("glVertexAttribIPointer", None, U, I, U, I, P)(3, 2, 0x1402, vertex.itemsize, P(24))
            for loc in range(4):
                gl.f("glEnableVertexAttribArray", None, U)(loc)
            gl.f("glDrawArrays", None, U, I, I)(0x0004, 0, 6)
        out = np.zeros((h, w, 4), dtype=np.uint8)
        gl.f("glReadPixels", None, I, I, I, I, U, U, P)(0, 0, w, h, 0x1908, 0x1401, out.ctypes.data_as(P))
        return out[::-1].copy()


INSET = (0.01 / 256, 0.01 / 256, 255.99 / 256, 255.99 / 256)


def colour(scene: int, param: int = 0, alpha: int = 255) -> tuple[int, int, int, int]:
    return 0x5A, scene << 4 | 0x9, param, alpha


def shadow_of(c):
    return c[0] // 4, c[1] // 4, c[2] // 4, c[3]


class Scene:
    def __init__(self, renderer: Renderer):
        self.r = renderer
        self.page = np.asarray(Image.open(PAGE).convert("RGBA")).copy()

    def quad(self, c, x, y, uv=INSET, page="scene"):
        rgba = self.page
        if page == "other":
            rgba = self.page.copy()
            rgba[255, 255] = (0, 0, 0, 255)
        return page, rgba, x, y, 256, 256, uv, c

    def title(self, size, gui, scene, param, ticks):
        x = size[0] / gui // 2 - 30
        return self.r.draw(size, gui, [self.quad(colour(scene, param), x, 0)], ticks)


def luminance(rgb: np.ndarray) -> np.ndarray:
    v = rgb / 255.0
    lin = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return lin @ np.array([0.2126, 0.7152, 0.0722])


def tests(sc: Scene) -> int:
    failures = 0

    def check(ok: bool, what: str):
        nonlocal failures
        print(("ok   " if ok else "FAIL ") + what)
        failures += 0 if ok else 1

    size, gui = (854, 480), 2
    gw, gh = 427, 240
    full = sc.title(size, gui, 0, 0, 100)
    check(bool((full[..., 3] == 255).all()), "tagged glyph is opaque over the whole screen")

    sh = sc.r.draw(size, gui, [sc.quad(shadow_of(colour(2)), 100, 0)], 100)
    check(not sh.any(), "shadow quad of the tag colour draws nothing")

    tip = sc.r.draw(size, gui, [sc.quad(colour(2), 150, 60)], 100)
    cover = tip[..., 3] > 0
    check(not cover[:, : size[0] * 2 // 3 - 1].any() and cover[:, -100:].all(), "tooltip version covers only the right third")
    check(int(tip[..., 3].max()) <= 116, "tooltip version is at most 45 % opaque")

    for label, c, uv, page in (
            ("tag colour with inner UVs", colour(0), (8 / 256, 8 / 256, 16 / 256, 16 / 256), "scene"),
            ("tag colour on another atlas page", colour(0), INSET, "other"),
            ("untagged colour on the scene page", (255, 255, 255, 255), INSET, "scene"),
            ("scene number 7", colour(7), INSET, "scene")):
        img = sc.r.draw(size, gui, [sc.quad(c, 20, 10, uv, page)], 100)
        inside = img[10 * gui:(10 + 200) * gui, 20 * gui:(20 + 200) * gui, 3]
        outside = img[:, (20 + 256) * gui + 1:, 3]
        check(bool(inside.max() > 0) and not outside.any(), f"{label} renders as ordinary text")

    half = 155
    x0, x1 = int((gw / 2 - half) * gui), int((gw / 2 + half) * gui)
    worst = {}
    for res, scale in (((854, 480), 2), ((1920, 1080), 4)):
        for n, name in enumerate(SCENES):
            for param in range(8 if n == 6 else 1):
                for ticks in (0, 2400, 7013, 15111):
                    img = sc.title(res, scale, n, param, ticks)
                    cx = res[0] // 2
                    column = img[:, cx - half * scale:cx + half * scale, :3]
                    ratio = 1.05 / (float(luminance(column).max()) + 0.05)
                    worst[name] = min(worst.get(name, 99.0), ratio)
    for name, ratio in worst.items():
        check(ratio >= 7.0, f"{name}: white text contrast in the dialog column >= 7:1 (worst {ratio:.1f}:1)")

    for n, name in enumerate(SCENES):
        a = sc.title(size, gui, n, 2, 0).astype(int)
        b = sc.title(size, gui, n, 2, 24000).astype(int)
        check(int(np.abs(a - b).max()) <= 3, f"{name}: seamless over the GameTime day wrap")
        later = sc.title(size, gui, n, 2, 90).astype(int)
        check(int((np.abs(a - later).max(axis=-1) > 8).sum()) > 150, f"{name}: animates")
        # frame to frame at 60 fps: the mean brightness must not jump (no strobing)
        means = [float(sc.title(size, gui, n, 2, 1000 + i / 3.0)[..., :3].mean()) for i in range(90)]
        jumps = int((np.abs(np.diff(means)) > 1.5).sum())
        check(jumps <= 3 and max(means) - min(means) < 8.0,
              f"{name}: no flashing (mean range {max(means) - min(means):.2f}/255)")
    return failures


def signal_quads(screen: str, hot: int, y: int = 0, states=(0, 0, 0, 0)):
    """The glyph quads of a Signal screen; hot is 0 or the hovered poster + 1 (the title: 1)."""
    out = []
    for i, name in enumerate(SIGNAL[:1] if screen == "title" else SIGNAL[1:]):
        rgba = np.asarray(Image.open(PAGE.with_name(f"signal_{name}.png")).convert("RGBA")).copy()
        c = colour(7, hot) if screen == "title" else colour(8, i | hot << 2 | states[i] << 5)
        out.append((f"signal_{name}", rgba, 60, y, 256, 256, INSET, c))
    return out


def signal_tests(sc: Scene) -> int:
    failures = 0

    def check(ok: bool, what: str):
        nonlocal failures
        print(("ok   " if ok else "FAIL ") + what)
        failures += 0 if ok else 1

    sizes = (((854, 480), 2), ((1280, 720), 3), ((960, 540), 2), ((1920, 1080), 3))
    grounds = [(43, 43, 255), (0, 196, 167), (255, 59, 31), (217, 242, 28)]
    for size, gui in sizes:
        gw, gh = size[0] / gui, size[1] / gui
        top = min(max(gh - 203, 33), 63) + 4
        label = f"{size[0]}x{size[1]} at {gui}"
        for screen, hovers in (("title", 1), ("trades", 4)):
            rest = sc.r.draw(size, gui, signal_quads(screen, 0), 100)
            check(bool((rest[..., 3] == 255).all()), f"signal {screen} covers {label}")
            for hot in range(1, hovers + 1):
                tip = sc.r.draw(size, gui, signal_quads(screen, hot, 90), 100)
                bar = tip[int(np.ceil(gh - 33)) * gui:, :, 3]
                warning = tip[6 * gui:26 * gui, int((gw / 2 - 5) * gui) + 1:int((gw / 2 + 15) * gui), 3]
                check(not bar.any() and not warning.any(), f"signal {screen} hover {hot} leaves the buttons, {label}")
                both = sc.r.draw(size, gui, signal_quads(screen, 0) + signal_quads(screen, hot, 90), 100)
                check(bool((both[..., 3] == 255).all()), f"signal {screen} hover {hot} has no holes, {label}")
                if screen == "title":
                    continue
                # wherever the plugin's region of a poster is, the hovered version shows that same poster
                good = True
                for line in range(0, 18, 3):
                    y = top + line * 9 + 13.5
                    shift = (line * 9 + 13.5 - 81) * 0.14
                    for edge in ((hot - 1) * 100 + 2, hot * 100 - 2):
                        x = gw / 2 - 200 + edge - shift
                        alone = sc.r.draw(size, gui, [signal_quads(screen, hot, 90)[hot - 1]], 100)
                        good &= alone[int(y * gui), int(x * gui), 3] == 255
                check(good, f"signal poster {hot} stays under the cursor, {label}")
    size, gui = (854, 480), 2
    for i, name in enumerate(SIGNAL[1:]):
        flat = sc.r.draw(size, gui, [signal_quads("trades", 0)[i]], 100)[120:400].reshape(-1, 4)
        check(bool((np.abs(flat[:, :3].astype(int) - grounds[i]).max(axis=1) < 3).any()), f"signal {name} has its colour")
        sh = [(k, p, x, y, w, h, uv, shadow_of(c)) for k, p, x, y, w, h, uv, c in signal_quads("trades", 0)[i:i + 1]]
        check(not sc.r.draw(size, gui, sh, 100).any(), f"signal {name} shadow draws nothing")
    wrong = [("scene", sc.page, 20, 10, 256, 256, INSET, colour(8))]
    check(not sc.r.draw(size, gui, wrong, 100)[:, (20 + 256) * gui + 1:, 3].any(), "scene 8 on the scene page is ordinary text")
    for screen in ("title", "trades"):
        a, b, later = (sc.r.draw(size, gui, signal_quads(screen, 0), t).astype(int) for t in (0, 24000, 90))
        check(float((np.abs(a - b).max(axis=-1) > 8).mean()) < 0.0005, f"signal {screen}: seamless over the day wrap")
        check(int((np.abs(a - later).max(axis=-1) > 8).sum()) > 150, f"signal {screen}: animates")
        means = [float(sc.r.draw(size, gui, signal_quads(screen, 0), 1000 + i / 3.0)[..., :3].mean()) for i in range(90)]
        check(float(np.abs(np.diff(means)).max()) < 1.0 and max(means) - min(means) < 8.0, f"signal {screen}: no flashing")
    return failures


def signal_previews(sc: Scene, out: Path):
    for size, gui in (((1280, 720), 3), ((1920, 1080), 3)):
        for name, quads in {
            "title": signal_quads("title", 0),
            "title_hover": signal_quads("title", 0) + signal_quads("title", 1, 90),
            "trades": signal_quads("trades", 0),
            "trades_states": signal_quads("trades", 0, 0, (1, 0, 2, 0)),
            **{f"trades_hover{h}": signal_quads("trades", 0) + signal_quads("trades", h, 90) for h in range(1, 5)},
        }.items():
            Image.fromarray(sc.r.draw(size, gui, quads, 100), "RGBA").convert("RGB").save(
                out / f"signal_{name}_{size[0]}.png")


def mock_dialog(img: np.ndarray, gui: int, scene: int) -> Image.Image:
    """A 320 px dialog over the scene: title, body text, cards and a footer button."""
    h, w = img.shape[:2]
    gw, gh = round(w / gui), round(h / gui)
    ui = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    d = ImageDraw.Draw(ui)
    font = ImageFont.load_default(size=9)
    cx = gw // 2

    def text(y, s, fill=(255, 255, 255, 255)):
        x = cx - int(d.textlength(s, font=font)) // 2
        d.text((x + 1, y + 1), s, font=font, fill=tuple(v // 4 for v in fill[:3]) + (255,))
        d.text((x, y), s, font=font, fill=fill)

    def button(x, y, bw, label):
        d.rectangle([x, y, x + bw - 1, y + 19], fill=(70, 70, 70, 210), outline=(160, 160, 160, 255))
        tx = x + bw // 2 - int(d.textlength(label, font=font)) // 2
        d.text((tx, y + 5), label, font=font, fill=(255, 255, 255, 255))

    heading = ["SovereignMC", "Welcome, sailor", "Craftbuilder", "Fisherman", "Gunslinger", "Engineer",
               "Where do you land?"][scene]
    text(11, heading)
    text(48, "One world, the whole Earth. Build towns, sail warships,")
    text(59, "fish the oceans and run factories with other players.")
    text(76, "Pick a trade to start with. You can learn the rest later.", (170, 170, 170, 255))
    for i, label in enumerate(["Craftbuilder", "Fisherman", "Gunslinger", "Engineer"]):
        button(cx - 154 + (i % 2) * 156, 96 + (i // 2) * 24, 152, label)
    button(cx - 75, gh - 27, 150, "Back")
    big = ui.resize((gw * gui, gh * gui), Image.NEAREST).crop((0, 0, w, h))
    base = Image.fromarray(img, "RGBA")
    base.alpha_composite(big)
    return base.convert("RGB")


def previews(sc: Scene, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for res, gui in (((854, 480), 2), ((1920, 1080), 4)):
        for n, name in enumerate(SCENES):
            for i, ticks in enumerate((0, 1210, 2425)):
                if res[0] == 1920 and i == 2:
                    continue
                img = sc.title(res, gui, n, 2 if n == 6 else 0, ticks)
                mock_dialog(img, gui, n).save(out / f"{name}_{res[0]}_t{i}.png")
                if i == 0:
                    Image.fromarray(img, "RGBA").convert("RGB").save(out / f"{name}_{res[0]}_bare.png")
        # hover: the craftbuilder tooltip over the first scene
        x = res[0] / gui // 2 - 30
        img = sc.r.draw(res, gui, [sc.quad(colour(0), x, 0), sc.quad(colour(2), 120, 80)], 300)
        mock_dialog(img, gui, 1).save(out / f"hover_{res[0]}.png")
    print(f"previews in {out}")


def load_shaders(jar: Path, work: Path) -> tuple[str, str]:
    with zipfile.ZipFile(jar) as z:
        for n in z.namelist():
            if n.startswith("assets/minecraft/shaders/include/") and not n.endswith("/"):
                z.extract(n, work)
    inc = work / "assets/minecraft/shaders/include"
    out = []
    for ext in ("vsh", "fsh"):
        src = boundary_shaders.expand(Path(f"{SHADER}.{ext}").read_text(), inc)
        # the committed file says 150 (1.21.8); the includes of 1.21.11 are 330
        out.append(src.replace("#version 150", "#version 330", 1))
    return out[0], out[1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--preview", type=Path, help="write preview PNGs here")
    ap.add_argument("--client-jar", type=Path, default=Path.home() / ".minecraft/versions/1.21.11/1.21.11.jar")
    ap.add_argument("--only", choices=("scenes", "signal"), help="run one half (the halves can run side by side)")
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as td:
        vsh, fsh = load_shaders(args.client_jar, Path(td))
    sc = Scene(Renderer(vsh, fsh))
    if args.preview:
        previews(sc, args.preview)
        signal_previews(sc, args.preview)
    failures = 0
    if args.only != "signal":
        failures += tests(sc)
    if args.only != "scenes":
        failures += signal_tests(sc)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
