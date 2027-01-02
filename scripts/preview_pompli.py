#!/usr/bin/env python3
"""Offline image of the engine's Pompli: the vertex code is the Metal code of
Scene.metal turned into GLSL by text rules (so it is also type-checked), fed
with the cooked asset and the poses of `core/examples/pompli_poses.rs`.
The scene light and the tone curve are approximations: not an iPhone capture.

  xvfb-run -a python scripts/preview_pompli.py poses.bin outdir [shot,...] [--dist=2.2] [--az=20]
  ... --water=FILE  `core/examples/pompli_water.rs`: one picture per water state
"""
import math
import re
import struct
import sys
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MSL = (ROOT / "engine/Shaders/Scene.metal").read_text().split("// ---------------------------------------------------------------- Pompli\n")[1]


def block(start):
    """The function starting at `start`, braces matched."""
    i = MSL.index(start)
    j = MSL.index("{", i)
    depth = 0
    for k in range(j, len(MSL)):
        depth += {"{": 1, "}": -1}.get(MSL[k], 0)
        if depth == 0:
            return MSL[i:k + 1]


def glsl(s):
    s = re.sub(r"//.*", "", s)
    s = re.sub(r"constant (\w+) &(\w+) = ", r"\1 \2 = ", s)
    s = re.sub(r"constant (\w+) [&*]", r"\1 ", s)
    s = s.replace("static ", "")
    for a, b in (("float3x3", "mat3"), ("float2", "vec2"), ("float3", "vec3"), ("float4", "vec4"),
                 ("half3", "vec3"), ("half", "float"), ("uint", "int"), ("M_PI_F", "PI"), ("atan2", "atan"), ("fract", "fract")):
        s = re.sub(rf"\b{a}\b", b, s)
    s = re.sub(r"\bsaturate\(", "sat(", s)
    s = re.sub(r"(\d)\.?h\b", r"\1.0", s)
    s = s.replace("half_", "halved")
    s = re.sub(r"const float (\w+)\[3\] = \{([^}]*)\}((?:, \w+\[3\] = \{[^}]*\})*);",
               lambda m: "".join(f"const float {n}[3] = float[3]({v});" for n, v in
                                 [(m[1], m[2])] + re.findall(r"(\w+)\[3\] = \{([^}]*)\}", m[3])), s)
    s = re.sub(r"const vec3 (\w+)\[(\d)\] = \{(.*?)\};", r"const vec3 \1[\2] = vec3[\2](\3);", s, flags=re.S)
    return s


HEAD = """#version 330
#define PI 3.14159265358979
float sat(float x) { return clamp(x, 0.0, 1.0); }
struct PompliPose { vec4 root, turn, shape, body, feet[2], arms[6], face, look, props, mouth, light, halo, extra, lod, coat; };
struct PompliRig { vec4 eyes[8], mouth, drop, bulge, arms[8]; };
struct Uniforms { mat4 viewProjection; vec4 eye, sun; };
struct WaterFx { vec4 body, state, wet[4], film[4], ripples[16], lamps[6], flow, spots[8]; };
uniform WaterFx fx;
uniform PompliPose p[1];
uniform PompliRig g;
uniform Uniforms u;
out vec3 v_world, v_normal, v_albedo, v_glow;
out float v_gloss, v_wet, v_glint;
out vec3 v_spark;
"""
COMMON = "\n".join(glsl(block(s)) for s in ("static float pompli_push", "static float pompli_front", "static float pompli_bend", "static float2 pompli_slope", "static float3 pompli_deform", "static float3 pompli_turn", "static float3 pompli_world",
                                               "static float3x3 pompli_arm", "static float3 pompli_glow",
                                               "static float pompli_noise", "static float2 pompli_water"))
COMMON += "\n" + glsl(block("struct PompliSheen")) + ";\n" + glsl(block("static PompliSheen pompli_sheen"))
COMMON += "\n" + glsl(block("struct PompliCurve")) + ";\n" + glsl(block("static PompliCurve pompli_curve"))


def body(name, marker_from, marker_to):
    s = block(name)
    s = s[s.index(marker_from):s.index(marker_to)]
    return glsl(s).replace("p[1]", "p[0]")


def emit(world):
    return f"v_world = {world}; gl_Position = u.viewProjection * vec4(v_world, 1.0);"


SKIN = HEAD + """in vec3 a_position, a_normal, a_to, a_to_normal; in vec4 a_color, a_info, a_to_color, a_to_info;
""" + COMMON + """
void main() {
    vec3 x = mix(a_position, a_to, p[0].lod.x), n = mix(a_normal, a_to_normal, p[0].lod.x);
    ivec4 info = ivec4(a_info);
    vec4 c = mix(a_color, a_to_color, p[0].lod.x) / 255.0;
    float shadow = mix(a_info.y, a_to_info.y, p[0].lod.x) / 255.0;
""" + body("vertex PompliOut pompli_skin_vertex", "vec3 at, before" if False else "float3 at, before", "float3 world =") + """
""" + emit("pompli_world(at, p[0])") + """
""" + body("vertex PompliOut pompli_skin_vertex", "float3 albedo =", "o.normal =") + """
    v_normal = pompli_turn(turned, p[0]); v_albedo = albedo; v_gloss = 0.0;
    v_glow = albedo * pompli_glow(at, turned, v_world, p[0], g, u) * gain;
    v_wet = 0.0; v_glint = 0.0; v_spark = vec3(0.0);
    if (fx.flow.y > 0.0) v_wet = pompli_water(info.x == 0 ? x : g.arms[4 * (info.x - 1)].xyz + x, fx).x * fx.flow.z;
}"""

ACCESSORY = HEAD + """in vec3 a_position; in vec3 a_normal; in vec4 a_color;
""" + COMMON + """
void main() {
    PompliPose q = p[0];
    vec3 world = pompli_world(pompli_deform(a_position, q, g), q);
    v_albedo = (a_color.rgb / 255.0) * (a_color.rgb / 255.0); v_glow = v_albedo * (a_color.a / 255.0); v_gloss = 0.0;
    v_normal = pompli_turn(a_normal, q);
""" + emit("world") + " v_wet = 0.0; v_glint = 0.0; v_spark = vec3(0.0); }"

strand = block("vertex PompliOut pompli_strand_vertex")
STRAND = HEAD + """in vec3 a_root, a_mid, a_tip; in vec2 a_normal; in vec4 a_bytes, a_color, a_info;   // bytes: part, phase, radius
""" + COMMON + """
void main() {
    int id = gl_VertexID, iid = gl_InstanceID;
    vec3 root = a_root * (0.6 / 32767.0), mid = a_mid * (0.15 / 32767.0), tip = a_tip * (0.15 / 32767.0);
    vec2 oct = a_normal / 127.0;
    vec3 n = vec3(oct, 1.0 - abs(oct.x) - abs(oct.y));
    if (n.z < 0.0) { n.xy = (1.0 - abs(n.yx)) * (step(0.0, n.xy) * 2.0 - 1.0); }
    n = normalize(n);
""" + glsl(strand[strand.index("float thin ="):strand.index("PompliCurve curve")]) + """
    vec3 base, before;
    PompliCurve curve = pompli_curve(root, mid, tip, n, int(a_bytes.x), a_bytes.y, p[0], p[0], g);
    base = curve.base; before = curve.before; n = curve.n; mid = curve.mid; tip = curve.tip;
    vec3 off = curve.off;
""" + glsl(strand[strand.index("// Curve through root"):strand.index("before = pompli_world(before + along")]) + """
""" + glsl(strand[strand.index("float count ="):strand.index("before += offset;")]).replace("float(in.radius)", "a_bytes.z").replace(
    "float(iid)", "float(iid)").replace("corner & 1", "(corner & 1) != 0") + """
""" + emit("world") + """
    if (kept <= 0.0) gl_Position = vec4(0, 0, -2, 1);
    vec4 c = a_color / 255.0;
    ivec4 info = ivec4(a_info);
""" + glsl(strand[strand.index("float dark ="):strand.index("o.normal =")]).replace("float(info.y)", "float(info.y)") + """
    v_normal = normalize(normal + side * lean); v_albedo = albedo; v_gloss = 0.0;
    float gain = 2.0 * c.a * (0.80 + 0.55 * at_u) / 1.075;
    v_glow = albedo * pompli_glow(base + along, n, v_world, p[0], g, u) * gain;
    v_wet = 0.0; v_glint = 0.0; v_spark = vec3(0.0);
    if (fx.flow.y > 0.0) {
        vec3 rest = int(a_bytes.x) == 0 ? root : g.arms[4 * (int(a_bytes.x) - 1)].xyz + root;
        vec2 water = pompli_water(rest, fx);
        if (water.x + water.y > 0.0) {
            PompliSheen sheen = pompli_sheen(rest, v_world, normalize(normal), at_u, water, u.eye.xyz, u.sun.xyz, fx);
            v_wet = water.x * fx.flow.z; v_glint = sheen.glint; v_spark = sheen.spark;
            float hollow = sat(fx.flow.z * water.x) * (1.0 - 0.2 * smoothstep(0.0, 0.85, at_u));
            v_glow *= 1.0 - vec3(0.36, 0.28, 0.16) * hollow;
        }
    }
}"""

face = block("vertex PompliOut pompli_face_vertex")
FACE = HEAD + """in vec3 a_position, a_normal, a_to, a_to_normal, a_shape_a, a_shape_b; in vec4 a_info;
""" + COMMON + """
void main() {
    vec3 x = mix(a_position, a_to, p[0].lod.x), n = mix(a_normal, a_to_normal, p[0].lod.x);
    int kind = int(a_info.x), index = int(a_info.y);
    vec3 at[2], normal = n;
    bool shown = true;
""" + glsl(face[face.index("for (int f = 0"):face.index("float3 world =")]).replace("p[f]", "p[0]").replace(
    "int a = int(q.mouth.x) * shape_size + in.morph, b = int(q.mouth.y) * shape_size + in.morph;", "").replace(
    "mix(float3(shapes[a]), float3(shapes[b]), q.mouth.z)".replace("float3", "vec3"), "mix(a_shape_a, a_shape_b, q.mouth.z)") + """
""" + emit("pompli_world(at[0], p[0])") + """
    if (!shown) gl_Position = vec4(0, 0, -2, 1);
""" + glsl(face[face.index("const float3 albedos"):face.index("o.albedo =")]) + """
    v_albedo = albedos[kind]; v_glow = emits[kind]; v_normal = pompli_turn(normal, p[0]);
    v_gloss = (kind == 0 || kind == 4 || kind == 5) ? 1.0 : 0.0;
    v_wet = 0.0; v_glint = 0.0; v_spark = vec3(0.0);
}"""

# Approximation of the engine's dusk light and neutral tone curve.
PIXEL = """#version 330
in vec3 v_world, v_normal, v_albedo, v_glow;
in float v_gloss, v_wet, v_glint;
in vec3 v_spark;
struct Uniforms { mat4 viewProjection; vec4 eye, sun; };
uniform Uniforms u;
out vec4 color;
void main() {
    vec3 n = normalize(v_normal), sun = normalize(vec3(-0.5, 0.45, 0.75)), half_ = v_albedo * 0.5;
    float wrap = clamp((dot(n, sun) + 0.12) / 1.12, 0.0, 1.0);
    vec3 c = half_ * (vec3(2.90, 1.80, 1.08) * wrap * 0.35 + vec3(0.11, 0.105, 0.13) * (0.8 + 0.2 * n.y) * 2.0) + v_glow;
    if (v_gloss > 0.0) {
        vec3 view = normalize(u.eye.xyz - v_world);
        c += vec3(0.25, 0.22, 0.35) * (0.03 + 0.8 * pow(1.0 - clamp(dot(n, view), 0.0, 1.0), 5.0));
    }
    if (v_wet > 0.0 || any(greaterThan(v_spark, vec3(0.0)))) {
        vec3 view = normalize(u.eye.xyz - v_world);
        float mirror = 0.02 + 0.30 * pow(1.0 - clamp(dot(n, view), 0.0, 1.0), 4.0);
        c += v_spark + vec3(0.30, 0.34, 0.55) * mirror * v_wet + vec3(2.20, 2.30, 2.50) * v_glint;
    }
    color = vec4(c, 1.0);
}"""

# The water drops: the engine's bead code.
bead = block("vertex PompliBead pompli_bead_vertex")
BEAD = HEAD.replace("out float v_gloss, v_wet, v_glint;\nout vec3 v_spark;", "out vec2 at_quad;") + """
in vec3 a_root, a_mid, a_tip; in vec2 a_normal; in vec4 a_bytes;
""" + COMMON + glsl(block("static float2 pompli_girth")).replace(
    "const vec2 girth[8] = {", "const vec2 girth[8] = vec2[8](").replace("};", ");", 1) + """
void main() {
    int id = gl_VertexID, iid = gl_InstanceID, strand = iid * 24;
    vec3 root = a_root * (0.6 / 32767.0);
    vec3 rest = int(a_bytes.x) == 0 ? root : g.arms[4 * (int(a_bytes.x) - 1)].xyz + root;
""" + glsl(bead[bead.index("float2 water ="):bead.index("PompliBead o;")]) + """
    at_quad = vec2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    if (kept <= 0.0) { gl_Position = vec4(0, 0, -2, 1); return; }
""" + glsl(bead[bead.index("float3 mid ="):bead.index("o.position = kept")].replace("float2(char2(in.normal))", "a_normal").replace(
    "float3(short3(in.mid))", "a_mid").replace("float3(short3(in.tip))", "a_tip").replace("int(in.part)", "int(a_bytes.x)").replace(
    "float(in.phase)", "a_bytes.y").replace("p[1]", "p[0]").replace("o.at", "at_quad")) + """
    gl_Position = kept > 0.0 ? u.viewProjection * vec4(world, 1.0) : vec4(0, 0, -2, 1);
}"""
BEAD_PIXEL = "#version 330\nin vec2 at_quad; out vec4 color;\n" + glsl(
    block("static float4 pompli_bead_color")) + "\nvoid main() { color = pompli_bead_color(at_quad); }"

# A flat translucent sheet where the water stands (not the engine's water).
SHEET = """#version 330
uniform mat4 vp; uniform float level; out vec2 q;
void main() { q = vec2(gl_VertexID & 1, gl_VertexID >> 1) * 2.0 - 1.0;
    gl_Position = vp * vec4(q.x * 0.75, level, q.y * 0.6, 1.0); }"""
SHEET_PIXEL = """#version 330
in vec2 q; out vec4 color;
void main() { float a = 0.6 * (1.0 - smoothstep(0.6, 1.0, length(q)));
    float ring = pow(0.5 + 0.5 * sin(length(q * vec2(0.75, 0.6)) * 90.0), 8.0);
    color = vec4(vec3(0.03, 0.09, 0.14) + ring * 0.05, a); }"""


# `flow.y` in the floats of `WaterFx`.
WET_FLAG = 4 * (2 + 4 + 4 + 16 + 6) + 1


def water_states(path):
    """name (16 bytes) + `WaterFx` (164 floats), repeated."""
    data = Path(path).read_bytes()
    return [(data[i:i + 16].rstrip(b"\0").decode(), np.frombuffer(data, "<f4", 164, i + 16)) for i in range(0, len(data), 672)]


def set_water(prog, w):
    at = 0
    for name, n in (("body", 1), ("state", 1), ("wet", 4), ("film", 4), ("ripples", 16), ("lamps", 6), ("flow", 1), ("spots", 8)):
        if n == 1:
            put(prog, f"fx.{name}", w[at:at + 4])
        else:
            put(prog, f"fx.{name}", w[at:at + 4 * n])
        at += 4 * n
    put(prog, "u.sun", np.r_[np.array((-0.5, 0.45, 0.75)) / np.linalg.norm((-0.5, 0.45, 0.75)), 1.0])



def neutral(c):
    """Khronos PBR neutral, then sRGB."""
    x = c.min(-1, keepdims=True)
    c = c - np.where(x < 0.08, x - 6.25 * x * x, 0.04)
    peak = c.max(-1, keepdims=True)
    d = 0.24
    new = 1 - d * d / (peak + d - 0.76)
    mixed = c * new / np.maximum(peak, 1e-6)
    g = 1 - 1 / (0.15 * (peak - new) + 1)
    c = np.where(peak < 0.76, c, mixed * (1 - g) + new * g)
    c = np.clip(c, 0, 1)
    return np.where(c < 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def load():
    data = (ROOT / "game/assets/hero/pompli.npom").read_bytes()
    words = struct.unpack_from("<4s17I", data)
    _, version, skin, skin_i, strands, face_n, face_i, shape, meta, skin_far, dome_far = words[:11]
    assert version == 2
    end = 72 + 4 * meta
    rig = np.frombuffer(data, "<f4", meta, 72)

    def part(dtype, count):
        nonlocal end
        start = (end + 15) // 16 * 16
        end = start + np.dtype(dtype).itemsize * count
        return np.frombuffer(data, dtype, count, start)

    skin_t = [("position", "<f4", 3), ("normal", "i1", 4), ("color", "u1", 4), ("info", "u1", 4)]
    strand_t = [("root", "<i2", 3), ("part", "<u2"), ("mid", "<i2", 3), ("tip", "<i2", 3), ("normal", "i1", 2),
                ("phase", "u1"), ("radius", "u1"), ("color", "u1", 4), ("info", "u1", 4)]
    face_t = [("position", "<f4", 3), ("normal", "i1", 4), ("info", "u1", 4), ("morph", "<u4")]
    out = (rig, part(skin_t, skin), part("<u2", skin_i), part(strand_t, strands), part(face_t, face_n),
           part("<u2", face_i), part("<f4", 13 * shape * 3).reshape(13, shape, 3))
    return out + (part("<u2", skin_far), part("<u2", dome_far), words[11:])


def targets(v):
    """Attributes of the vertex each one folds onto."""
    t = v["info"][:, 2].astype(int) | v["info"][:, 3].astype(int) << 8
    return {"a_to": v["position"][t], "a_to_normal": v["normal"][t, :3] / 127.0}, t


def skin_vao(ctx, prog, skin, index):
    to, t = targets(skin)
    return vao(ctx, prog, {"a_position": skin["position"], "a_normal": skin["normal"][:, :3] / 127.0,
                           "a_color": skin["color"], "a_info": skin["info"], "a_to_color": skin["color"][t],
                           "a_to_info": skin["info"][t], **to}, index)


def face_index(face_i, dome_far, counts, mask, far):
    """What the engine sends of the face (Pompli.swift)."""
    out, first = [face_i[:0]], 0
    for group, length in enumerate(counts):
        if mask >> group & 1:
            out.append(dome_far if group == 1 and far else face_i[first:first + length])
        first += length
    return np.concatenate(out)


def vao(ctx, prog, arrays, index=None, instanced=False):
    content = []
    for name, a in arrays.items():
        a = np.ascontiguousarray(a, "f4")
        a = a.reshape(len(a), -1)
        if name in prog:
            content.append((ctx.buffer(a.tobytes()), f"{a.shape[1]}f" + ("/i" if instanced else ""), name))
    ib = None if index is None else ctx.buffer(index.astype("u4").tobytes())
    return ctx.vertex_array(prog, content, index_buffer=ib, index_element_size=4)


def put(prog, name, value):
    if name in prog:
        prog[name].write(np.ascontiguousarray(value, "f4").tobytes())


def set_pose(prog, q, rig, vp, eye):
    names = ["root", "turn", "shape", "body", "feet", "arms", "face", "look", "props", "mouth", "light", "halo", "extra", "lod", "coat"]
    sizes = [1, 1, 1, 1, 2, 6, 1, 1, 1, 1, 1, 1, 1, 1, 1]
    at = 0
    for n, s in zip(names, sizes):
        put(prog, f"p[0].{n}", q[at:at + s])
        at += s
    at = 0
    for n, s in zip(["eyes", "mouth", "drop", "bulge", "arms"], [8, 1, 1, 1, 8]):
        put(prog, f"g.{n}", rig.reshape(-1, 4)[at:at + s])
        at += s
    put(prog, "u.viewProjection", vp.T)
    put(prog, "u.eye", np.r_[eye, 0])


def camera(dist, az, el, height=0.36, fov=None):
    target = np.array((0.0, height, 0.0))
    a, e = math.radians(az), math.radians(el)
    eye = target + dist * np.array((math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)))
    f = (target - eye) / np.linalg.norm(target - eye)
    r = np.cross(f, (0, 1, 0)); r /= np.linalg.norm(r)
    up = np.cross(r, f)
    view = np.eye(4); view[:3, :3] = np.stack((r, up, -f)); view[:3, 3] = -view[:3, :3] @ eye
    t = math.tan((fov or math.radians(2 * math.degrees(math.atan(0.55 / dist)))) / 2)
    proj = np.array(((1 / t, 0, 0, 0), (0, 1 / t, 0, 0), (0, 0, -1.002, -0.1), (0, 0, -1, 0)))
    return proj @ view, eye


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--"))
    size, dist, az = int(opt.get("size", 700)), float(opt.get("dist", 2.6)), float(opt.get("az", 18))
    poses = Path(args[0]).read_bytes()
    shots = {poses[i:i + 16].rstrip(b"\0").decode(): np.frombuffer(poses, "<f4", 84, i + 16).copy()
             for i in range(0, len(poses), 352)}
    out = Path(args[1]); out.mkdir(parents=True, exist_ok=True)
    rig, skin, skin_i, strands, face, face_i, shapes, skin_far, dome_far, counts = load()
    ctx = moderngl.create_standalone_context(require=330)
    progs = [ctx.program(vertex_shader=s, fragment_shader=PIXEL) for s in (SKIN, STRAND, FACE)]
    target = ctx.texture((size, size), 4, dtype="f4")
    msaa = ctx.framebuffer([ctx.renderbuffer((size, size), 4, samples=4, dtype="f4")], ctx.depth_renderbuffer((size, size), samples=4))
    fbo = ctx.framebuffer([target])
    bead_prog = ctx.program(vertex_shader=BEAD, fragment_shader=BEAD_PIXEL)
    sheet = ctx.program(vertex_shader=SHEET, fragment_shader=SHEET_PIXEL)
    frames = water_states(opt["water"]) if "water" in opt else [("", np.zeros(164, "f4"))]
    names = args[2].split(",") if len(args) > 2 else list(shots)
    for name, state, w in [(n, s, w) for n in names for s, w in frames]:
        q = shots[name].copy().reshape(21, 4)
        vp, eye = camera(dist, az, 8)
        count = int(opt.get("strands", len(strands)))
        q[1, 3] = count
        q[17, 3] = 1.0
        q[18] = (1.0, 0.0, q[18, 2], len(strands))
        if count < len(strands):
            q[17, 3] = math.sqrt(len(strands) / count)
        msaa.use()
        ctx.enable(moderngl.DEPTH_TEST)
        msaa.clear(0.035, 0.04, 0.075, 1.0)
        for prog in progs:
            set_pose(prog, q, rig, vp, eye)
        for prog in progs + [bead_prog]:
            set_water(prog, w)
        # The pose was taken at the camera of the example: level of this camera, as core `fold`.
        far = min(max((float(np.linalg.norm(eye)) - 2.9) / 1.5, 0.0), 1.0)
        q[19] = (far * far * (3 - 2 * far), 127, 0, q[19, 3])
        for prog in progs:
            set_pose(prog, q, rig, vp, eye)
        skin_vao(ctx, progs[0], skin, skin_far if q[19, 0] >= 1 else skin_i).render()
        a, b = int(q[15, 0]), int(q[15, 1])
        kind = face["info"][:, 0]
        mouth = (kind == 2) | (kind == 3)
        sa, sb = np.zeros((len(face), 3)), np.zeros((len(face), 3))
        sa[mouth], sb[mouth] = shapes[a][face["morph"][mouth]], shapes[b][face["morph"][mouth]]
        f = vao(ctx, progs[2], {"a_position": face["position"], "a_normal": face["normal"][:, :3] / 127.0,
                                  "a_shape_a": sa, "a_shape_b": sb, "a_info": face["info"], **targets(face)[0]}, face_i)
        f.render()
        h = vao(ctx, progs[1], {"a_root": strands["root"], "a_mid": strands["mid"], "a_tip": strands["tip"],
                                  "a_normal": strands["normal"], "a_color": strands["color"], "a_info": strands["info"],
                                  "a_bytes": np.stack((strands["part"], strands["phase"], strands["radius"]), 1)},
                instanced=True)
        h.render(moderngl.TRIANGLE_STRIP, vertices=5, instances=count)
        acc = Path(args[0] + ".acc")
        if q[19, 3] > 0 and acc.exists():   # a villager: what he wears
            raw = acc.read_bytes()
            first, n = np.frombuffer(raw, "<u4", 18).reshape(9, 2)[int(q[19, 3]) - 1]
            worn = np.frombuffer(raw, [("p", "<f4", 3), ("n", "i1", 4), ("c", "u1", 4)], offset=72)[first:first + n]
            prog = ctx.program(vertex_shader=ACCESSORY, fragment_shader=PIXEL)
            set_pose(prog, q, rig, vp, eye)
            set_water(prog, w)
            vao(ctx, prog, {"a_position": worn["p"], "a_normal": worn["n"][:, :3] / 127.0, "a_color": worn["c"].astype("f4")}).render()
        if w[WET_FLAG] > 0:
            set_pose(bead_prog, q, rig, vp, eye)
            picked = strands[: count // 24 * 24 : 24]
            beads = vao(ctx, bead_prog, {"a_root": picked["root"], "a_mid": picked["mid"], "a_tip": picked["tip"],
                        "a_normal": picked["normal"], "a_bytes": np.stack((picked["part"], picked["phase"], picked["radius"]), 1)},
                        instanced=True)
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
            msaa.depth_mask = False
            beads.render(moderngl.TRIANGLE_STRIP, vertices=4, instances=len(picked))
            msaa.depth_mask = True
            ctx.disable(moderngl.BLEND)
        # Feet at 0: the water stands `state.x` metres up.
        if w[4] > 0:
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            put(sheet, "vp", vp.T)
            sheet["level"].value = float(w[4])
            ctx.vertex_array(sheet, []).render(moderngl.TRIANGLE_STRIP, vertices=4)
            ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(fbo, msaa)
        img = np.frombuffer(target.read(), "f4").reshape(size, size, 4)[::-1, :, :3]
        # Halo, as `pompli_quad_vertex`: a soft warm disc behind him, only where he is not.
        yy, xx = np.mgrid[0:size, 0:size]
        t = 0.55 / dist
        mid = vp @ np.array((0, 0.375, 0, 1))
        cx, cy = (mid[0] / mid[3] + 1) / 2 * size, (1 - mid[1] / mid[3]) / 2 * size
        rad = np.hypot(xx - cx, yy - cy) / (0.825 / dist / t * size / 2)
        sky = np.all(np.abs(img - (0.035, 0.04, 0.075)) < 0.002, -1)[..., None]
        halo = np.exp(-(rad * 0.55 / 0.245) ** 2) * np.clip(4 * (1 - rad), 0, 1)
        img = img + sky * halo[..., None] * np.array((1.0, 0.62, 0.32)) * q[20, :3] * 0.22 * q[16, 3]
        Image.fromarray((neutral(img) * 255).astype(np.uint8)).save(out / f"{state or name}.png")
    print(len(names) * len(frames), "pictures")


if __name__ == "__main__":
    main()
