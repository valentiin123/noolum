#!/usr/bin/env python3
"""Board of the moments of the day: preview_daytime.py OUT.png

An approximation in numpy, NOT the Metal render: it reads the table of
core/src/daytime.rs and ports the air, the dusk bands, the direct and ambient
light and the neutral tone curve. Flat clouds, toy houses, no lamps."""
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SRC = (Path(__file__).resolve().parent.parent / "core/src/daytime.rs").read_text()
A = np.array


def table():
    # eval on purpose: the only input is this repository's own daytime.rs.
    env = {"ONE": [1, 1, 1]}
    for name in ("DUSK_HOUR", "DUSK_SUN", "DUSK_SKY", "DUSK_DISC", "MOON_DISC", "NIGHT_SKY", "BLUE_SKY"):
        env[name] = eval(re.search(rf"const {name}: [^=]+= (.*?);\n", SRC, re.S)[1], env)

    def Moment(hour, name, direct, ambient, disc, exposure, air, sky):
        return dict(hour=hour, name=name, direct=A(direct), ambient=A(ambient), disc=A(disc), exposure=exposure, air=air, sky=A(sky))

    defs = {}
    for fn in ("night", "swap"):
        body = re.search(rf"const fn {fn}\(.*?Moment \{{ hour, name, (.*?) \}}\n", SRC, re.S)[1]
        defs[fn] = eval(f"lambda hour, name: Moment(hour, name, {body.replace(': ', '=')})", env | {"Moment": Moment})
    text = SRC[SRC.index("pub const MOMENTS"):]
    text = text[text.index("= [") + 2:text.index("\n];") + 2]
    text = re.sub(r"Moment \{(.*?)\}", lambda m: "Moment(" + re.sub(r"(\w+): ", r"\1=", m[1]) + ")", text, flags=re.S)
    return env, eval(text, env | defs | {"Moment": Moment})


ENV, MOMENTS = table()
DUSK = ENV["DUSK_HOUR"]


def norm(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def arc(hour):
    def at(h):
        lat, dec = np.radians(45), np.radians(15)
        a = np.radians((h - 12) * 15)
        up = np.sin(lat) * np.sin(dec) + np.cos(lat) * np.cos(dec) * np.cos(a)
        east = -np.cos(dec) * np.sin(a)
        north = np.cos(lat) * np.sin(dec) - np.sin(lat) * np.cos(dec) * np.cos(a)
        return up, np.arctan2(-north, east), np.hypot(east, north)
    up, heading, flat = at(hour)
    d = ENV["DUSK_SUN"]
    heading += np.arctan2(d[2], d[0]) - at(DUSK)[1]
    return norm(A([flat * np.cos(heading), up, flat * np.sin(heading)]))


def lights(hour):
    sun = norm(A(ENV["DUSK_SUN"])) if hour == DUSK else arc(hour)
    v = sun if 4.7 <= hour < 19.3 else arc((hour + 12) % 24)
    return sun, norm(A([v[0], max(v[1], 0.035), v[2]]))


def air(d, sun):
    planet, top, hr, hm = 6371e3, 6471e3, 8000.0, 1200.0
    ray, mie, g = A([5.5e-6, 13e-6, 22.4e-6]), 14e-6, 0.76
    start = A([0, planet + 200, 0])

    def exit_(p, v, radius):
        b = (p * v).sum(-1)
        return -b + np.sqrt(np.maximum(b * b - (p * p).sum(-1) + radius * radius, 0))

    step = exit_(start, d, top) / 24
    depth = np.zeros(d.shape[:-1] + (2,))
    r = np.zeros(d.shape)
    m = np.zeros(d.shape)
    for i in range(24):
        at = start + d * (step * (i + 0.5))[..., None]
        h = np.linalg.norm(at, axis=-1) - planet
        here = np.stack([np.exp(-h / hr), np.exp(-h / hm)], -1) * step[..., None]
        depth += here
        to = exit_(at, sun, top) / 8
        light = np.zeros_like(depth)
        for j in range(8):
            hh = np.maximum(np.linalg.norm(at + sun * (to * (j + 0.5))[..., None], axis=-1) - planet, 0)
            light += np.stack([np.exp(-hh / hr), np.exp(-hh / hm)], -1) * to[..., None]
        t = depth + light
        through = np.exp(-(ray * t[..., :1] + mie * 1.1 * t[..., 1:]))
        r += here[..., :1] * through
        m += here[..., 1:] * through
    mu = (d * sun).sum(-1)[..., None]
    pr = 3 / (16 * np.pi) * (1 + mu * mu)
    pm = 3 / (8 * np.pi) * ((1 - g * g) * (1 + mu * mu)) / ((1 + g * g - 2 * mu * g) ** 1.5 * (2 + g * g))
    return 19 * (pr * ray * r + pm * mie * m) + ray * r * 0.55


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def sky(d, m, sun, key):
    band_sun, band_away, zenith, _, _, cloud_lit, cloud_shade, floor = m["sky"]
    y = np.maximum(d[..., 1], 0.0004)
    color = air(norm(np.stack([d[..., 0], y, d[..., 2]], -1)), sun) * m["air"] if m["air"] > 0 else np.zeros(d.shape)
    color = color * A([0.74, 0.93, 1.22])
    flat = norm(d[..., [0, 2]])
    facing = np.clip((flat * norm(sun[[0, 2]])).sum(-1) * 0.5 + 0.5, 0, 1)
    low = (1 - y) ** 6
    color *= (1 - 0.38 * smooth(0, 0.7, y))[..., None]
    color += band_sun * (low * facing ** 4)[..., None] + band_away * (low * (1 - facing))[..., None]
    color += zenith * smooth(0.1, 0.8, y)[..., None] + floor * (1 - 0.35 * y)[..., None]
    # Flat stand-in for the cumulus.
    rng = np.random.default_rng(7).random((64, 64))
    q = d[..., [0, 2]] / (y + 0.12)[..., None] * 2.2

    def noise(p):
        i = np.floor(p).astype(int)
        f = p - i
        f = f * f * (3 - 2 * f)
        v = lambda a, b: rng[(i[..., 0] + a) % 64, (i[..., 1] + b) % 64]
        return (v(0, 0) * (1 - f[..., 0]) + v(1, 0) * f[..., 0]) * (1 - f[..., 1]) + (v(0, 1) * (1 - f[..., 0]) + v(1, 1) * f[..., 0]) * f[..., 1]

    n = noise(q) * 0.65 + noise(q * 3.1) * 0.35
    cover = (smooth(0.55, 0.75, n) * smooth(0.02, 0.18, y))[..., None]
    toward = np.clip((d * key).sum(-1), 0, 1)[..., None]
    cloud = cloud_lit * (0.75 + 0.9 * toward ** 6) * 0.45 + cloud_shade
    return color * (1 - cover * 0.85) + cloud * cover * 0.85


def neutral(x):
    low = x.min(-1, keepdims=True)
    c = (x - 0.6 * np.where(low < 0.08, low - 6.25 * low * low, 0.04)) * 1.05
    peak = c.max(-1, keepdims=True)
    new = 1 - 0.24 ** 2 / (np.maximum(peak, 0.76) + 0.24 - 0.76)
    k = c * new / np.maximum(peak, 1e-6)
    g = 1 - 1 / (0.15 * (peak - new) + 1)
    return np.clip(np.where(peak < 0.76, c, k * (1 - g) + new * g), 0, 1)


W, H = 400, 225
BOXES = [((-9, 0, 16), (-4, 4, 20), (0.62, 0.45, 0.30)), ((3, 0, 20), (8, 5, 25), (0.55, 0.20, 0.14)),
         ((-1, 0, 11), (0, 2.5, 12), (0.10, 0.22, 0.07))]


def hit(o, d, lo, hi):
    inv = 1 / np.where(np.abs(d) < 1e-6, 1e-6, d)
    a, b = (A(lo) - o) * inv, (A(hi) - o) * inv
    near, far = np.minimum(a, b).max(-1), np.maximum(a, b).min(-1)
    return np.where((far > near) & (near > 1e-3), near, np.inf), np.minimum(a, b)


def panel(m):
    sun, key = lights(m["hour"])
    # Camera turned towards the dusk sun, a little to the side.
    d0 = ENV["DUSK_SUN"]
    yaw = np.arctan2(d0[2], d0[0]) + 0.35
    forward = A([np.cos(yaw), 0, np.sin(yaw)])
    right = A([-forward[2], 0, forward[0]])
    x = (np.arange(W) + 0.5 - W / 2) / (W / 2) * 0.85
    y = (H * 0.64 - np.arange(H) - 0.5) / (W / 2) * 0.85
    d = norm(forward + right * x[None, :, None] + A([0, 1, 0]) * y[:, None, None])
    eye = A([0, 3.0, 0])
    # The boxes are placed along the view.
    basis = np.stack([right, A([0, 1, 0]), forward])
    ld, le, lk = d @ basis.T, basis @ eye, basis @ key
    t = np.where(ld[..., 1] < 0, -le[1] / np.minimum(ld[..., 1], -1e-6), np.inf)
    normal = np.tile(A([0.0, 1, 0]), (H, W, 1))
    albedo = np.tile(A([0.16, 0.24, 0.07]), (H, W, 1))
    for lo, hi, colour in BOXES:
        th, entry = hit(le, ld, lo, hi)
        closer = th < t
        axis = np.eye(3)[entry.argmax(-1)]
        n = -axis * np.sign(ld)
        t = np.where(closer, th, t)
        normal[closer] = n[closer]
        albedo[closer] = colour
    solid = np.isfinite(t)
    col = sky(d, m, sun, key)
    toward = np.clip((d * key).sum(-1), 0, 1)
    col += m["disc"] * smooth(0.99955, 0.9998, toward)[..., None]
    p = le + ld * np.where(solid, t, 0)[..., None]
    lit = np.ones((H, W))
    for lo, hi, _ in BOXES:
        lit[np.isfinite(hit(p + normal * 0.01, np.broadcast_to(lk, p.shape), lo, hi)[0])] = 0
    n = normal @ basis  # back to world
    wrap = np.clip(((n * key).sum(-1) + 0.12) / 1.12, 0, 1) * lit
    gi = A([0.11, 0.105, 0.05])
    ground = (gi @ A([0.2126, 0.7152, 0.0722])) * 0.4 + gi * 0.6
    up = n[..., 1:2]
    ambient = (A([0.23, 0.32, 0.66]) * (0.62 + 0.55 * up) * m["ambient"] * 0.8
               + ground * (1 - 0.35 * up) * (m["direct"] + m["ambient"]) * 0.5 * 1.15 + A([0.028, 0.028, 0.04]))
    surface = albedo * (A([2.9, 1.8, 1.08]) * m["direct"] * wrap[..., None] + ambient)
    haze = sky(norm(d * A([1, 0, 1]) + A([0, 0.03, 0])), m, sun, key)
    through = np.exp(-np.maximum(np.where(solid, t, 0) - 25, 0)[..., None] * 0.0007 * A([0.72, 0.98, 1.38]))
    col[solid] = (surface * through + haze * (1 - through))[solid]
    linear = neutral(col * 1.15 * m["exposure"])
    return Image.fromarray((np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8))


def main(out):
    shown = [m for m in MOMENTS if m["name"] not in ("fin de nuit", "après le couchant", "soir")]
    cols, label = 3, 22
    rows = (len(shown) + cols - 1) // cols
    board = Image.new("RGB", (cols * W, rows * (H + label) + label), (16, 16, 20))
    draw = ImageDraw.Draw(board)
    draw.text((6, 5), "noolum - moments de la journee - APERCU numpy (pas le rendu Metal : nuages simplifies, sans lampes)", fill="white")
    for i, m in enumerate(shown):
        x, y = i % cols * W, label + i // cols * (H + label)
        h = m["hour"]
        draw.text((x + 6, y + 5), f"{int(h):02d}:{int(h % 1 * 60):02d}  {m['name']}".replace("é", "e").replace("è", "e"), fill="white")
        board.paste(panel(m), (x, y + label))
    board.save(out)


if __name__ == "__main__":
    main(sys.argv[1])
