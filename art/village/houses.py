"""Houses of the village: one spec per building, so no two are alike. A building
is a few volumes (ridge along their local Z) that may cross to make L plans.
Windows are real openings with a small lit room behind them."""

import collections
import contextlib
import math
import random

import numpy as np

import flora
import kit
from kit import Piece
from mesh import (BRICK, FLAT, GLOW, INTERIOR, LINEN, PLANK, PLASTER, RUBBLE, THATCH, Mesh, linear, rot_x, rot_y,
                  rot_z)

GROUND, UPPER = 1.55, 1.32


def wall(m, x0, x1, y0, y1, holes, layer, colour, lod=0, damp=True):
    """Wall on z = 0 facing +Z, pierced by `holes` = (cx, y, w, h)."""
    xs, ys = {x0, x1}, {y0, y1}
    seg = 0.45 if lod == 0 else 1.6
    for i in range(1, int((x1 - x0) / seg) + 1):
        xs.add(x0 + i * (x1 - x0) / (int((x1 - x0) / seg) + 1))
    for i in range(1, int((y1 - y0) / seg) + 1):
        ys.add(y0 + i * (y1 - y0) / (int((y1 - y0) / seg) + 1))
    for cx, y, w, h in holes:
        xs.update((cx - w / 2, cx + w / 2))
        ys.update((y, y + h))
    xs = sorted(v for v in xs if x0 - 1e-6 <= v <= x1 + 1e-6)
    ys = sorted(v for v in ys if y0 - 1e-6 <= v <= y1 + 1e-6)
    for ya, yb in zip(ys, ys[1:]):
        for xa, xb in zip(xs, xs[1:]):
            mx, my = (xa + xb) / 2, (ya + yb) / 2
            if xb - xa < 1e-4 or yb - ya < 1e-4 or any(
                    abs(mx - cx) < w / 2 and y < my < y + h for cx, y, w, h in holes):
                continue
            # per corner, so that no cell of the grid reads as a rectangle
            tones = []
            for px, py in ((xa, ya), (xb, ya), (xa, yb), (xb, yb)):
                # rising damp and a little patchiness in the lime wash
                k = 0.96 + 0.05 * math.sin(px * 2.9 + py * 1.3) * math.sin(py * 3.7 - px)
                if damp:
                    k *= min(1.0, 0.84 + 0.23 * max(py, 0.0))
                tone = colour * k
                if layer == BRICK:
                    q = math.sin(px * 7.3 + py * 3.1) * math.sin(py * 8.9 - px * 2.2)
                    tone = tone * (1.0 + 0.22 * q) * np.array([1.0, 1.0 - 0.06 * q, 1.0 - 0.1 * q])
                tones.append(tone)
            m.quad((xa, ya, 0), (xb, ya, 0), (xb, yb, 0), (xa, yb, 0), layer, np.array(tones), uv_off=(xa / 1.6, -ya / 1.6))


def opening(p, rng, cx, y, w, h, colour, shutters=None, box=False, lit=None, arch=False, lod=0, deep=0.24):
    """Frame, reveals and the room behind a window pierced at (cx, y)."""
    if lit is None:
        lit = rng.random() < 0.6
    frame = kit.tint(kit.TRIM, rng, 0.05)
    x0, x1, y1 = cx - w / 2, cx + w / 2, y + h
    if lod:
        p.o.quad((x0, y, 0.012), (x1, y, 0.012), (x1, y1, 0.012), (x0, y1, 0.012), INTERIOR,
                 linear("#ffc873" if lit else "#7f7482"))
        p.o.box((w + 0.12, 0.06, 0.08), (cx, y - 0.02, 0.04), PLANK, frame)
        for box_, at_ in (((w + 0.1, 0.05, 0.03), (cx, y1 + 0.02, 0.02)), ((0.05, h, 0.03), (x0, y + h / 2, 0.02)),
                          ((0.05, h, 0.03), (x1, y + h / 2, 0.02)), ((0.035, h, 0.02), (cx, y + h / 2, 0.02)),
                          ((w, 0.03, 0.02), (cx, y + h * 0.55, 0.02))):
            p.o.box(box_, at_, PLANK, frame, skip=("-z",))
        if shutters:
            for s in (-1, 1):
                p.o.box((w / 2, h, 0.04), (cx + s * (w * 0.75 + 0.07), y + h / 2, 0.03), PLANK, linear(shutters))
        return
    room = linear(rng.choice(["#ffc46e", "#ffb877", "#ffd292"]) if lit else rng.choice(["#9a7d88", "#848aa6", "#a48672"]))
    lx, ly = rng.uniform(0.3, 0.7), rng.uniform(0.35, 0.65)
    pts, cols = [], []
    for j in range(5):
        for i in range(5):
            pts.append((x0 + w * i / 4, y + h * j / 4, -deep))
            cols.append(room * max(0.55, 1.18 - math.hypot(i / 4 - lx, j / 4 - ly) * 0.95))
    idx = []
    for j in range(4):
        for i in range(4):
            a_ = j * 5 + i
            idx += [(a_, a_ + 1, a_ + 6), (a_, a_ + 6, a_ + 5)]
    p.o.add(pts, (0, 0, 1), (1, 0, 0), [(0, 0)] * 25, np.array(cols), INTERIOR, idx)
    if w > 0.8:  # shop: shelves of wares along the back wall, a hanging lamp
        for sy in (0.3, 0.64):
            p.o.box((w - 0.04, 0.022, 0.1), (cx, y + h * sy, -deep + 0.06), PLANK, linear("#a9744f"), 0.006)
            qx = x0 + 0.08
            while qx < x1 - 0.06:
                tall = rng.uniform(0.06, 0.12)
                col_ = linear(rng.choice(["#e8b06a", "#c8574a", "#8fc1c4", "#f1e2c0", "#9cbb5e", "#b9a2ec"]))
                p.o.lathe([(0.001, 0), (0.028, 0.004), (0.036, tall * 0.55), (0.018, tall * 0.85), (0.022, tall),
                           (0.001, tall)], (qx, y + h * sy + 0.011, -deep + 0.06), FLAT, col_, 8)
                qx += rng.uniform(0.085, 0.13)
        p.o.tube([(cx, y1, -0.12), (cx, y1 - 0.1, -0.12)], 0.004, FLAT, linear(kit.IRON), 3)
        p.o.lathe([(0.07, 0), (0.025, 0.055), (0.001, 0.062)], (cx, y1 - 0.155, -0.12), LINEN, linear("#e8a05a"), 12)
        p.o.ball((cx, y1 - 0.16, -0.12), 0.024, GLOW, linear("#ffe6a8"), 3, 7)
    # a picture, a chair back or a cupboard against the far wall
    fx = cx + rng.uniform(-w * 0.22, w * 0.22)
    if w <= 0.8:
        p.o.box((w * 0.2, h * 0.2, 0.012), (fx, y + h * 0.68, -deep + 0.012), PLANK, linear("#8d5f3c"))
        p.o.box((w * 0.14, h * 0.13, 0.008), (fx, y + h * 0.68, -deep + 0.022), FLAT,
            linear(rng.choice(["#9fc4a8", "#e8b88a", "#a8bcd8"])))
    if w <= 0.8 and rng.random() < 0.5:
        p.o.box((w * 0.36, h * 0.34, 0.05), (cx - w * 0.22, y + h * 0.17, -deep + 0.03), PLANK,
                linear("#7a513a"), 0.012)
    inner = colour * 0.72
    p.o.quad((x0, y, 0), (x0, y, -deep), (x0, y1, -deep), (x0, y1, 0), PLASTER, inner)
    p.o.quad((x1, y, -deep), (x1, y, 0), (x1, y1, 0), (x1, y1, -deep), PLASTER, inner)
    p.o.quad((x0, y1, 0), (x0, y1, -deep), (x1, y1, -deep), (x1, y1, 0), PLASTER, inner * 0.85)
    p.o.quad((x0, y, -deep), (x0, y, 0), (x1, y, 0), (x1, y, -deep), PLANK, linear(kit.WOOD))
    # Something in the room: every household differs.
    what = rng.choice(["plant", "lamp", "jars", "shelf", "cat", "none"]) if w <= 0.8 else rng.choice(["plant", "cat"])
    qx = cx + rng.uniform(-w * 0.2, w * 0.2)
    if what == "plant":
        p.o.lathe([(0.001, 0), (0.05, 0), (0.065, 0.1), (0.001, 0.1)], (qx, y, -0.13), kit.CLAY, linear("#c9704c"), 8)
        flora.blob(p.o, rng, (qx, y + 0.18, -0.13), (0.09, 0.09, 0.05), 16, 0.07)
    elif what == "lamp":
        p.o.tube([(qx, y + h, -0.15), (qx, y + h * 0.72, -0.15)], 0.004, FLAT, linear(kit.IRON), 3)
        p.o.lathe([(0.09, 0), (0.03, 0.08), (0.0, 0.09)], (qx, y + h * 0.65, -0.15), LINEN, linear("#e8705f"), 9)
        p.o.ball((qx, y + h * 0.64, -0.15), 0.028, GLOW, linear("#ffe6a8"), 3, 6)
    elif what == "jars":
        for k in range(3):
            p.o.lathe([(0.001, 0), (0.035, 0), (0.035, 0.09), (0.018, 0.12)], (cx + (k - 1) * w * 0.24, y, -0.15), FLAT,
                      linear(rng.choice(["#8fc1c4", "#e89a8a", "#f4d35e"])), 7)
    elif what == "shelf":
        p.o.box((w, 0.025, 0.09), (cx, y + h * 0.55, -0.19), PLANK, linear(kit.BEAM))
        for k in range(4):
            bh = rng.uniform(0.07, 0.13)
            p.o.box((0.045, bh, 0.05), (x0 + 0.06 + k * 0.055, y + h * 0.55 + bh / 2, -0.19), FLAT,
                    linear(rng.choice(["#c8574a", "#5d86a8", "#6f9a58", "#e0a043"])))
    elif what == "cat":
        fur = linear(rng.choice(["#8d8794", "#e89a52", "#4f4652"]))
        p.o.ball((qx, y + 0.06, -0.1), (0.09, 0.065, 0.06), FLAT, fur, 5, 9)
        p.o.ball((qx + 0.06, y + 0.13, -0.09), 0.05, FLAT, fur, 5, 8)
        for s in (-1, 1):
            p.o.lathe([(0.02, 0), (0.0, 0.035)], (qx + 0.06 + s * 0.03, y + 0.165, -0.09), FLAT, fur, 5)
    cloth = kit.tint(rng.choice(["#f4eee0", "#e9a79a", "#bcd8c4", "#f2d58a", "#c9b3e0"]), rng)
    style = rng.choice([0, 0, 1, 2])
    for s in (-1, 1):
        if style == 1 and s > 0:
            continue
        ex, z = cx + s * w / 2, -0.06
        if style == 2:  # short valance
            p.o.tri((ex, y1, z), (cx, y1, z), (ex, y1 - h * 0.25, z), LINEN, cloth)
            continue
        # narrower where one looks out from inside
        top, foot = (0.42, 0.16) if deep > 0.21 else (0.2, 0.09)
        a, b, c = (ex, y1, z), (ex - s * w * top, y1, z), (ex, y + h * 0.36, z)
        p.o.tri(a, b, c, LINEN, cloth)
        p.o.tri(c, (ex - s * w * foot, y, z), (ex, y, z), LINEN, cloth * 0.88)
    for s in (-1, 1):
        p.o.box((0.06, h + 0.1, 0.09), (cx + s * (w / 2 + 0.02), y + h / 2, 0.012), PLANK, frame, 0.012)
    p.o.box((w + 0.16, 0.065, 0.1), (cx, y1 + 0.03, 0.018), PLANK, frame, 0.012)
    for k in ((0,) if w < 0.7 else (-0.25, 0.25)):
        p.o.box((0.022, h, 0.028), (cx + k * w, y + h / 2, -0.015), PLANK, frame)
    for k in (0.36, 0.68):
        p.o.box((w, 0.018, 0.022), (cx, y + h * k, -0.018), PLANK, frame)
    # a short glint in one corner of the glass
    gxa = x0 + w * 0.1
    if w <= 0.8:
        p.o.quad((gxa, y + h * 0.74, -0.034), (gxa + 0.012, y + h * 0.74, -0.034), (gxa + 0.09, y + h * 0.93, -0.034),
             (gxa + 0.078, y + h * 0.93, -0.034), FLAT, linear("#cfe2ea"), normal=(0, 0, 1))
    p.o.box((w + 0.2, 0.065, 0.18), (cx, y - 0.035, 0.05), kit.STONE, linear("#e3d8c4"), 0.02)
    if arch:
        pts = [((i / 7 - 0.5) * (w + 0.14), y1 + 0.11 + 0.09 * math.sin(math.pi * i / 7)) for i in range(8)]
        for a, b in zip(pts, pts[1:]):
            p.o.box((math.dist(a, b) - 0.006, 0.11, 0.09), (cx + (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.02),
                    BRICK, kit.tint("#d99478", rng), 0.015, rot=rot_z(math.atan2(b[1] - a[1], b[0] - a[0])))
    if shutters:
        col = linear(shutters)
        sw = w / 2
        for s in (-1, 1):
            r = rot_y(-s * rng.uniform(0.05, 0.25))
            c = np.array([cx + s * (w / 2 + 0.07 + sw / 2), y + h / 2, 0.055])
            for k in range(3):
                p.o.box((sw / 3 - 0.008, h, 0.03), c + r @ [(k - 1) * sw / 3, 0, 0], PLANK, col * rng.uniform(0.9, 1.1),
                        0.008, rot=r)
            for dy in (-h * 0.3, h * 0.3):
                p.o.box((sw - 0.02, 0.05, 0.02), c + r @ [0, dy, 0.022], PLANK, col * 0.75, 0.006, rot=r)
                p.o.box((sw * 0.62, 0.018, 0.008), c + r @ [-s * sw * 0.2, dy, 0.036], kit.METAL, linear(kit.IRON), rot=r)
                for bx in (-0.36, -0.08):
                    p.o.ball(c + r @ [s * bx * sw, dy, 0.043], 0.008, kit.METAL, linear(kit.IRON), 2, 5)
            p.o.box((0.02, 0.07, 0.014), c + r @ [s * sw * 0.42, -h * 0.02, 0.026], kit.METAL, linear(kit.IRON), rot=r)
    if box:
        p.o.box((w + 0.1, 0.12, 0.15), (cx, y - 0.14, 0.12), PLANK, linear("#a8734f"), 0.015)
        colour_ = rng.choice(flora.PETALS)
        for i in range(4):
            fx = x0 + 0.06 + i * (w - 0.12) / 3
            flora.flower_patch(p.f, rng, (fx, y - 0.09, 0.14), 0.085, 4, 0.14, colour_)
            flora.broad_leaves(p.f, rng, (fx, y - 0.08, 0.14), 0.085, 4)
        flora.hanging(p.f, rng, (cx + rng.uniform(-w / 3, w / 3), y - 0.08, 0.21), rng.uniform(0.15, 0.4))
    if lit:
        p.lamps.append((np.array([cx, y + h / 2, 0.35]), 1.6, 0.4))


def moss_patch(p, surface, s, t, zz, rz, rt, rng):
    """A ragged cushion that follows the slope: every vertex is taken on the
    roof itself and its rim is buried in it."""
    seg = 11
    reach = [rng.uniform(0.6, 1.15) for _ in range(seg)]
    col = linear("#56632f") * rng.uniform(0.75, 1.15)

    def ring(f, lift):
        return [surface(s, t + math.sin(j * math.tau / seg) * rt * reach[j] * f,
                        zz + math.cos(j * math.tau / seg) * rz * reach[j] * f) + [0, lift + rng.uniform(-0.004, 0.004), 0]
                for j in range(seg)]

    rings = [ring(1.0, -0.008), ring(0.66, 0.018), ring(0.33, 0.028)]
    centre = surface(s, t, zz) + [0, 0.03, 0]
    for j in range(seg):
        k = (j + 1) % seg
        for outer, inner in zip(rings, rings[1:]):
            for tri in ((outer[j], outer[k], inner[k]), (outer[j], inner[k], inner[j])):
                a, b, c = tri if s < 0 else tri[::-1]
                p.o.tri(a, b, c, kit.MOSS, col * rng.uniform(0.85, 1.15))
        a, b, c = (rings[-1][j], rings[-1][k], centre) if s < 0 else (centre, rings[-1][k], rings[-1][j])
        p.o.tri(a, b, c, kit.MOSS, col)


def thatch_roof(p, rng, width, depth, eave, rise, lod=0, colour="#d9b877"):
    """Thick straw: overlapping ragged layers and a rounded, stitched ridge."""
    half, z = width / 2 + 0.34, depth / 2 + 0.3
    y0 = eave - 0.34 * rise / (width / 2)
    top = eave + rise + 0.1
    base = linear(colour)
    layers = 5 if lod == 0 else 1
    cols = max(4, int(2 * z / 0.2)) if lod == 0 else 1
    drops = {}
    for s in (-1, 1):
        for k in range(layers):
            t0, t1 = k / layers, min(1.0, (k + 1.35) / layers)
            lift = 0.1 - 0.012 * k
            for i in range(cols):
                za, zb = -z + i * 2 * z / cols, -z + (i + 1) * 2 * z / cols
                drop = rng.uniform(-0.05, 0.05) if lod == 0 else 0
                drops[s, k, i] = drop
                def at(t, zz, up):
                    return (s * half * (1 - t), y0 + (top - y0) * t + up, zz)
                a, b = at(t0, za, lift + 0.05 + drop), at(t0, zb, lift + 0.05 + drop)
                c, d = at(t1, zb, lift), at(t1, za, lift)
                col = base * rng.uniform(0.84, 1.1) * (0.86 + 0.14 * t1)
                if s > 0:
                    p.o.quad(a, b, c, d, THATCH, col)
                    p.o.quad((a[0], a[1] - 0.09, za), (b[0], b[1] - 0.09, zb), b, a, THATCH, col * 0.62)
                else:
                    p.o.quad(b, a, d, c, THATCH, col)
                    p.o.quad((b[0], b[1] - 0.09, zb), (a[0], a[1] - 0.09, za), a, b, THATCH, col * 0.62)
        p.o.quad(*([(s * half, y0 - 0.04, -s * z), (s * half, y0 - 0.04, s * z), (0, top - 0.05, s * z),
                    (0, top - 0.05, -s * z)][:: 1]), PLANK, linear("#8d6a4c"))
    p.o.tube([(0, top + 0.07, -z - 0.04), (0, top + 0.1, 0), (0, top + 0.07, z + 0.04)], 0.17, THATCH, base * 0.86,
             10 if lod == 0 else 4)
    if lod == 0:
        for i in range(int(2 * z / 0.3)):
            zz = -z + 0.2 + i * 0.3
            for s in (-1, 1):
                p.o.tube([(0, top + 0.27, zz), (s * 0.19, top + 0.11, zz + 0.15), (s * 0.3, top - 0.09, zz)], 0.01, PLANK,
                         linear(kit.BEAM), 3)
        def straw(s, t, zz):
            """A point lying on the top course of straw."""
            i = min(cols - 1, max(0, int((zz + z) / (2 * z) * cols)))
            up = 0.0
            for k in range(layers):
                t0, t1 = k / layers, min(1.0, (k + 1.35) / layers)
                if t0 <= t <= t1:
                    u, lift = (t - t0) / (t1 - t0), 0.1 - 0.012 * k
                    up = max(up, lift + (0.05 + drops[s, k, i]) * (1 - u))
            return np.array([s * half * (1 - t), y0 + (top - y0) * t + up, zz])

        for n in range(7):  # moss and a few flowers took root in the straw
            s, t, zz = rng.choice([-1, 1]), rng.uniform(0.08, 0.45), rng.uniform(-z * 0.8, z * 0.8)
            moss_patch(p, straw, s, t, zz, 0.19, 0.15 / math.hypot(half, top - y0), random.Random(n * 31 + int(width * 100)))
            q = straw(s, t, zz) + [0, 0.02, 0]
            if rng.random() < 0.6:
                flora.flower_patch(p.f, rng, q, 0.09, 3, 0.11)


def gutters(p, rng, width, depth, eave, rise, wall_half, jetty=0.0, floor=GROUND):
    half, over = width / 2 + 0.28, depth / 2 + 0.25
    y0 = eave - 0.28 * rise / (width / 2)
    copper, dark = linear("#7fa08f"), linear("#55705f")
    for s in (-1, 1):
        x = s * (half + 0.025)
        p.o.tube([(x, y0 - 0.015, -over), (x, y0 - 0.03, over)], 0.038, kit.METAL, copper, 7)
        for i in range(int(2 * over / 0.45) + 1):
            z = -over + 0.08 + i * 0.45
            if z < over:
                p.o.box((0.014, 0.07, 0.022), (x - s * 0.02, y0 - 0.025, z), kit.METAL, dark)  # under the tiles
    s = rng.choice([-1, 1])
    z = over - 0.34
    # a second storey without overhang still has its stone band to go round
    foot = s * (wall_half + (0.11 if not jetty and floor < y0 - 0.45 else 0.07))
    upper = s * (wall_half + jetty + 0.1)
    path = [(s * (half + 0.025), y0 - 0.03, z), (s * (half - 0.02), y0 - 0.15, z), (upper, y0 - 0.32, z)]
    if jetty and floor < y0 - 0.45:
        path += [(upper, floor - 0.14, z), (foot, floor - 0.42, z)]
    path += [(foot, 0.22, z), (foot + s * 0.12, 0.04, z)]
    p.o.tube(path, 0.028, kit.METAL, copper, 6)
    for y in (0.55, 1.2):
        if y < y0 - 0.45:
            p.o.lathe([(0.034, -0.018), (0.034, 0.018)], (foot, y, z), kit.METAL, dark, 8)


def quoins(p, rng, w, d, top):
    """Dressed corner stones, one by one, long and short."""
    for sx in (-1, 1):
        for sz in (-1, 1):
            y, k = 0.45, 0
            while y < top - 0.1:
                h = min(rng.uniform(0.13, 0.18), top - y)
                a, b = (0.27, 0.15) if k % 2 else (0.15, 0.27)
                p.o.box((a, h - 0.014, b), (sx * (w / 2 - a / 2 + 0.028), y + h / 2, sz * (d / 2 - b / 2 + 0.028)),
                        kit.STONE, kit.tint(rng.choice(kit.STONES), rng), 0.022)
                y += h
                k += 1


def on_face(holes, x, y, w, h):
    """True when a `w` x `h` relief centred on (x, y) clears every `holes` = (cx, y, w, h)."""
    return all(abs(x - cx) >= (hw + w) / 2 + 0.05 or y + h / 2 <= hy - 0.06 or y - h / 2 >= hy + hh + 0.08
               for cx, hy, hw, hh in holes)


def bare_bricks(p, rng, x, y, z, holes=()):
    """Where the render has fallen the bricks show, each in relief."""
    for row in range(5):
        n = [2, 3, 4, 3, 2][row] - rng.randrange(0, 2)
        for i in range(max(1, n)):
            at = (x + (i - (n - 1) / 2) * 0.135 + (row % 2) * 0.03, y + row * 0.062, z - 0.004)
            colour = kit.tint(rng.choice(["#d9886a", "#c9725a", "#e39a78"]), rng, 0.12)  # drawn even if not laid
            if on_face(holes, at[0], at[1], 0.125, 0.05):
                p.o.box((0.125, 0.05, 0.016), at, BRICK, colour, 0.01)


def brick_wall_life(q, rng, width, top, holes=()):
    """Breaks up a bare brick face: proud and burnt bricks, a niche shelf with
    pots, a hung wreath or tools, a climbing plant."""
    for _ in range(int(width * 22)):
        x, y = rng.uniform(-width / 2 + 0.1, width / 2 - 0.1), rng.uniform(0.5, top - 0.06)
        y = round(y / 0.0625) * 0.0625
        colour = kit.tint(rng.choice(["#cf8a72", "#dca088", "#bd8272", "#d29276", "#e0ae92"]), rng, 0.1)
        if on_face(holes, x, y, 0.12, 0.05):
            q.o.box((0.12, 0.05, 0.018), (x, y, 0.004), BRICK, colour, 0.008, skip=("-z",))
    y = 0.95 + rng.uniform(-0.05, 0.1)
    # what would cross a window or the door is drawn aside: the dice stay as they were
    to = q if on_face(holes, 0.0, y + 0.08, width * 0.55, 0.3) else Piece()
    to.o.box((width * 0.55, 0.045, 0.17), (0, y, 0.085), PLANK, linear(kit.WOOD), 0.012, skip=("-z",))
    for s in (-1, 1):
        to.o.box((0.035, 0.12, 0.12), (s * width * 0.2, y - 0.08, 0.06), PLANK, linear(kit.BEAM), 0.008)
    for k in range(3):
        kit.pot(to, rng, ((k - 1) * width * 0.17, y + 0.022, 0.09), 0.62, 0)
    to = q if on_face(holes, 0.0, top - 0.22, 0.42, 0.42) else Piece()
    ring = [(math.cos(a) * 0.15, top - 0.22 + math.sin(a) * 0.15, 0.035) for a in np.linspace(0, math.tau, 13)]
    to.o.tube(ring, 0.022, PLANK, linear("#8d6a4c"), 5)
    for k in range(10):
        a = k * math.tau / 10
        flora.blob(to.f, rng, (math.cos(a) * 0.15, top - 0.22 + math.sin(a) * 0.15, 0.05), (0.05, 0.05, 0.03), 9, 0.055)
    flora.ivy(q, rng, (rng.choice([-1, 1]) * (width / 2 - 0.2), 0.02, 0.0), 0.0, 0.55, top * 0.95, 0, "#ffd45e")


def buried(boxes, turn, at, yaw, cx, out, y, hw):
    """True when a window (half width `hw`, shutters counted) of a volume, on its
    face `yaw`, runs into one of the other `boxes` of the house."""
    for i in (-1.0, -0.5, 0.0, 0.5, 1.0):
        q = rot_y(turn) @ (rot_y(yaw) @ [cx + i * hw, 0, out + 0.05])
        if any(abs(q[0] + at[0] - x) < w / 2 and abs(q[2] + at[1] - z) < d / 2 and y < eave + 0.3
               for x, z, w, d, eave in boxes):
            return True
    return False


def volume(p, rng, spec, lod=0, inside=None, others=()):
    """One gabled body: walls with openings, timbering, roof. With `inside`
    (a dict), the door leaf goes apart and the ground floor openings are listed."""
    w, d, floors = spec["w"], spec["d"], spec.get("floors", 2)
    g = spec.get("ground", GROUND)
    eave = g + (spec.get("upper", UPPER) if floors > 1 else 0)
    jetty = spec.get("jetty", 0.14) if floors > 1 else 0
    wc = linear(spec["wall"])
    material = spec.get("material", PLASTER)
    front = spec.get("front", 0.0)          # yaw of the face that carries the door
    shutters = spec.get("shutters")
    timber = spec.get("timber", False)
    rise = spec.get("rise") or (w + 2 * jetty) * 0.56

    def size_of(yaw, grow):
        along = abs(math.cos(yaw)) > 0.5
        return (w + 2 * grow, d / 2 + grow) if along else (d + 2 * grow, w / 2 + grow)

    for yaw in (0.0, math.pi / 2, math.pi, -math.pi / 2):
        width, out = size_of(yaw, 0)
        is_front = abs(math.remainder(yaw - front, math.tau)) < 0.1
        q = Piece()
        holes, extra = [], []
        dx = None
        if is_front and spec.get("door", True):
            dw, dh = spec.get("door_size", (kit.DOOR_W, 1.18))
            dx = spec.get("door_x", rng.choice([-1, 1]) * max(0.0, width / 2 - 0.68))
            leaf = Piece() if inside is not None else None
            kit.door(q, rng, dx, 0.0, spec.get("doorc", "#8b5a43"), dw, dh, lod=lod, leaf=leaf)
            if inside is not None:
                inside["door"] = (dx, out, dw, dh, yaw, leaf)
        if is_front and dx is not None:
            free = [x for x in np.arange(-width / 2 + 0.5, width / 2 - 0.45, 0.05) if abs(x - dx) > 0.95]
            if spec.get("shop") and free:
                sw = min(1.1, width - 1.55)
                cx = -dx * 0.95 if abs(dx) > 0.3 else width / 2 - 0.55
                holes.append((cx, 0.62, sw, 0.66))
                extra.append(dict(lit=True))
            elif free:
                spans = [free[0], free[-1]] if free[-1] - free[0] > 1.3 else [free[len(free) // 2]]
                for cx in spans:
                    holes.append((float(cx), 0.66, 0.54, 0.62))
                    extra.append(dict(shutters=shutters, box=True))
        elif width > 1.7:
            n = 2 if width > 3.6 else 1
            for i in range(n):
                cx = (i - (n - 1) / 2) * width / 2 + rng.uniform(-0.2, 0.2)
                holes.append((cx, 0.68, 0.46, 0.56))
                extra.append(dict(shutters=shutters if rng.random() < 0.7 else None, box=rng.random() < 0.45,
                                  arch=rng.random() < 0.25))
        def on_stair(cx, hw):
            c = rot_y(spec.get("turn", 0.0)) @ (rot_y(yaw) @ [cx, 0, out - 0.2])
            return any(x0 - hw * abs(math.cos(yaw)) - 0.06 < c[0] < x1 + hw * abs(math.cos(yaw)) + 0.06 and
                       z0 - hw * abs(math.sin(yaw)) - 0.06 < c[2] < z1 + hw * abs(math.sin(yaw)) + 0.06
                       for x0, x1, z0, z1 in spec.get("stair", ()))
        keep = [i for i, h in enumerate(holes) if inside is None or not on_stair(h[0], h[2] / 2)]
        holes, extra = [holes[i] for i in keep], [extra[i] for i in keep]

        def hidden_by_wing(hole, kw, face):
            hw = hole[2] if kw.get("shutters") else hole[2] / 2
            return buried(others, spec.get("turn", 0.0), spec.get("at", (0, 0)), yaw, hole[0], face, hole[1], hw)

        # a window another volume runs through is drawn aside: the dice stay as they were
        lost = [hidden_by_wing(h, kw, out) for h, kw in zip(holes, extra)]
        drawn_at = list(zip(holes, extra, lost))  # in the old order: plants follow it
        holes = [h for h, gone in zip(holes, lost) if not gone]
        extra = [kw for kw, gone in zip(extra, lost) if not gone]
        cut = holes
        if inside is not None:
            inside["holes"] += [(cx, out, y, w, h, yaw) for cx, y, w, h in holes]
            if is_front and dx is not None:
                cut = holes + [(dx, 0.0, dw, dh)]
        wall(q.o, -width / 2, width / 2, 0, g, cut if lod == 0 else [], material, wc * 0.93, lod)
        for hole, kw, gone in drawn_at:
            opening(Piece() if gone else q, rng, *hole, wc * 0.93, lod=lod, deep=0.24 if inside is None else 0.205, **kw)
        # what the face has cut out of it, for the reliefs laid on it
        openings = [(cx, y, w + (w if kw.get("shutters") else 0.0), h) for (cx, y, w, h), kw in zip(holes, extra)]
        if dx is not None:
            openings.append((dx, 0.0, dw, dh))
        if material == BRICK and lod == 0:
            brick_wall_life(q, rng, width, g, openings)
        # stone plinth
        spans = [(-width / 2 - 0.05, width / 2 + 0.05)]
        if dx is not None:
            spans = [(spans[0][0], dx - 0.56), (dx + 0.56, spans[0][1])]
        for a, b in spans:
            if b - a > 0.1:
                kit.stone_course(q, rng, (a, 0, 0.02), (b, 0, 0.02), spec.get("plinth", 0.45), 3, 0.11, lod)
        if lod == 0 and material == PLASTER and width > 1.8:
            bx = rng.choice([-1, 1]) * (width / 2 - 0.3)
            if dx is None or abs(bx - dx) > 0.7:
                by = rng.uniform(0.52, 0.6)
                # a wing in the way would leave half a patch sticking out of its corner
                cut_off = buried(others, spec.get("turn", 0.0), spec.get("at", (0, 0)), yaw, bx, out, by, 0.3)
                bare_bricks(q, rng, bx, by, 0.006, [(bx, 0.0, 9.0, 9.0)] if cut_off else openings)
        if is_front and dx is not None and lod == 0:
            dw = spec.get("door_size", (kit.DOOR_W, 1.18))[0]
            for i in range(3):  # worn threshold: slabs dished where feet pass
                q.o.box(((dw + 0.5) / 3 - 0.012, 0.075 - 0.014 * (i == 1), 0.36),
                        (dx + (i - 1) * (dw + 0.5) / 3, 0.035 - 0.006 * (i == 1), 0.26), kit.STONE,
                        kit.tint("#cfc3ad", rng), 0.03)
            q.o.box((0.4, 0.014, 0.22), (dx, 0.083, 0.28), LINEN, linear("#b9854f"), 0.005)
        if is_front and dx is not None:
            if spec.get("shop"):
                sw = min(1.1, width - 1.55)
                cx = holes[0][0] if holes else 0
                q.o.box((sw + 0.26, 0.07, 0.34), (cx, 0.57, 0.18), PLANK, linear(kit.WOOD), 0.015)
                if lod == 0:
                    kit.goods(q, rng, spec["shop"], (cx, 0.605, 0.2), sw)
                kit.sign(q, rng, (dx + (0.62 if dx < 0 else -0.62), 1.78, 0), spec["shop"], lod)
                if spec.get("awn"):
                    kit.awning(q, rng, (cx, 1.52, 0.02), min(1.5, width - 1.3), 0.55, spec["awn"], lod)
            lx = dx + (-0.6 if dx < 0 else 0.6)
            if lod == 0:
                q.o.tube([(lx, 1.22, 0), (lx, 1.34, 0.14), (lx, 1.27, 0.21)], 0.012, kit.METAL, linear(kit.IRON), 4)
            kit.lantern(q, (lx, 1.28, 0.2), lod)
            for _ in range(rng.randrange(3, 6)):
                x = rng.choice([-1, 1]) * rng.uniform(width / 2 - 0.4, width / 2 + 0.05)
                if abs(x - dx) > 0.75:
                    kit.pot(q, rng, (x, 0, rng.uniform(0.22, 0.36)), rng.uniform(0.7, 1.25), lod)
        p.stamp(q, rot_y(yaw) @ [0, 0, out], yaw)

        if floors > 1:
            width, out = size_of(yaw, jetty)
            q = Piece()
            n = 2 if width > 2.7 else 1
            if width > 4.6:
                n = 3
            holes, extra = [], []
            for i in range(n):
                cx = (i - (n - 1) / 2) * (width / n) * 0.92
                big = is_front
                holes.append((cx, g + 0.42, 0.52 if big else 0.44, 0.62 if big else 0.54))
                extra.append(dict(shutters=None if (timber and width > 2.9) else shutters,
                                  box=big and rng.random() < 0.7, arch=rng.random() < 0.3))
            lost = [hidden_by_wing(h, kw, out) for h, kw in zip(holes, extra)]
            if inside is not None:
                inside["upper"] += [(cx, out, y, w, h, yaw) for (cx, y, w, h), gone in zip(holes, lost) if not gone]
            wall(q.o, -width / 2, width / 2, g, eave, [h for h, gone in zip(holes, lost) if not gone] if lod == 0 else [],
                 PLASTER, wc, lod, damp=False)
            for hole, kw, gone in zip(holes, extra, lost):
                opening(Piece() if gone else q, rng, *hole, wc, lod=lod, deep=0.24 if inside is None else 0.205, **kw)
            # a moulded stone string course where the upper storey starts
            q.o.box((width + 0.06, 0.09, 0.1), (0, g + 0.015, 0), kit.STONE, linear("#d6cab4"), 0.022 if lod == 0 else 0)
            if lod == 0:
                q.o.box((width + 0.1, 0.035, 0.135), (0, g + 0.07, 0), kit.STONE, linear("#e2d8c4"), 0.012)
                for x in (-width / 2 + 0.09, width / 2 - 0.09):  # consoles under the overhang
                    q.o.box((0.11, 0.12, jetty + 0.07), (x, g - 0.07, -jetty / 2), kit.STONE, linear("#cbbfa9"), 0.03)
            if timber:
                posts = [-width / 2 + 0.05, width / 2 - 0.05]
                posts += [(holes[i][0] + holes[i + 1][0]) / 2 for i in range(len(holes) - 1)]
                for x in posts:
                    q.o.box((0.1, eave - g, 0.055), (x, (g + eave) / 2, 0.012), PLANK, linear(kit.BEAM),
                            0.014 if lod == 0 else 0)
                if lod == 0:
                    a = math.atan2(eave - g - 0.25, 0.42)
                    for s in (-1, 1):
                        q.o.box((math.hypot(eave - g - 0.25, 0.42), 0.075, 0.04),
                                (s * (width / 2 - 0.27), (g + eave) / 2, 0.014), PLANK, linear(kit.BEAM), 0.01,
                                rot=rot_z(-s * a))
            p.stamp(q, rot_y(yaw) @ [0, 0, out], yaw)

    if spec.get("belfry"):
        return
    uw, ud = w + 2 * jetty, d + 2 * jetty
    for s in (1, -1):
        z = s * ud / 2
        p.o.tri((-s * uw / 2, eave, z), (s * uw / 2, eave, z), (0, eave + rise, z), spec.get("gable", material), wc,
                0.45 if lod == 0 else 1.6)
        if timber:
            p.o.box((uw, 0.1, 0.06), (0, eave, z), PLANK, linear(kit.BEAM), 0.014 if lod == 0 else 0)
            if lod == 0:
                p.o.box((0.09, rise * 0.34, 0.045), (0, eave + rise * 0.78, z + s * 0.01), PLANK, linear(kit.BEAM), 0.012)
                p.o.box((uw * 0.42, 0.08, 0.045), (0, eave + rise * 0.6, z + s * 0.01), PLANK, linear(kit.BEAM), 0.012)
    for yaw in spec.get("rounds", (0.0,)):
        q = Piece()
        kit.round_window(q, rng, (0, eave + rise * 0.34, 0), 0.21, lod)
        p.stamp(q, rot_y(yaw) @ [0, 0, ud / 2], yaw)
    if lod == 0:
        if material == PLASTER:
            quoins(p, rng, w, d, g - 0.12 if floors > 1 else eave - 0.1)
        if not spec.get("thatch"):
            gutters(p, rng, uw, ud, eave, rise, w / 2, jetty, g)
    if spec.get("thatch"):
        thatch_roof(p, rng, uw, ud, eave, rise, lod)
    else:
        kit.gable_roof(p, rng, uw, ud, eave, rise, spec["roof"], lod, moss=rng.uniform(0.05, 0.3))
    if spec.get("chimney", True):
        kit.chimney(p, rng, (rng.choice([-1, 1]) * uw * 0.27, eave + rise * 0.3, -ud * 0.22), rise * 0.75, lod)
    for side in spec.get("dormers", ()):
        q = Piece()
        q.o.box((0.7, 0.6, 0.6), (0, 0.3, -0.1), PLASTER, wc, 0.01)
        kit.window(q, rng, (0, 0.1, 0.21), 0.34, 0.4, box=lod == 0, lit=True, lod=lod)
        q.o.tri((-0.35, 0.6, 0.2), (0.35, 0.6, 0.2), (0, 0.98, 0.2), PLASTER, wc)
        kit.gable_roof(q, rng, 0.7, 0.62, 0.6, 0.38, spec["roof"], lod, over=0.12, finial=False)
        p.stamp(q, (side * uw * 0.3, eave + rise * 0.22, rng.uniform(-0.4, 0.4)), side * math.pi / 2)


PLANTS = ("blob", "flower", "flower_patch", "broad_leaves", "hanging", "ivy")


@contextlib.contextmanager
def planting(rng, states, replay):
    """Plants drawn with the random states of another build of the same house:
    what grows on it does not change because a roof has more tiles. `states`
    (name -> list) is filled, or read back in the same order when `replay`."""
    real, depth, seen = {n: getattr(flora, n) for n in PLANTS}, [0], collections.Counter()

    def wrap(name):
        def call(piece, r, *a, **kw):
            if r is rng and not depth[0]:
                n, seen[name] = seen[name], seen[name] + 1
                if not replay:
                    states[name].append(r.getstate())
                elif n < len(states[name]):
                    r.setstate(states[name][n])
            depth[0] += 1
            try:
                return real[name](piece, r, *a, **kw)
            finally:
                depth[0] -= 1
        return call

    for n in PLANTS:
        setattr(flora, n, wrap(n))
    try:
        yield
    finally:
        for n, f in real.items():
            setattr(flora, n, f)


def build(spec, lod=0):
    rng = random.Random(spec["seed"])
    p = Piece()
    states, drawn = [], None
    if any("was" in v for v in spec["volumes"]):  # first the house at its old sizes, for its plants
        drawn = random.Random(spec["seed"])
        for k, v in enumerate(spec["volumes"]):
            old = dict(v, **v.get("was", {}))
            if k == 0:
                old.update(stair=spec.get("stair", ()), turn=v.get("yaw", 0.0))
            states.append(collections.defaultdict(list))
            with planting(drawn, states[k], False):
                volume(Piece(), drawn, old, lod, {"holes": [], "upper": []} if spec.get("interior") and k == 0 else None)
    for k, v in enumerate(spec["volumes"]):
        q = Piece()
        inside = {"holes": [], "upper": []} if spec.get("interior") and k == 0 else None
        with planting(rng, states[k], True) if states else contextlib.nullcontext():
            volume(q, rng, dict(v, stair=spec.get("stair", ()), turn=v.get("yaw", 0.0)) if k == 0 else
                   dict(v, turn=v.get("yaw", 0.0)), lod, inside,
                   [b for j, b in enumerate(footprints(spec)) if j != k])
        x, z = v.get("at", (0, 0))
        turn = v.get("yaw", 0.0)
        p.stamp(q, (x, 0, z), turn)
        if inside is not None:  # the openings, in the house frame
            def place(cx, out, yaw):
                return rot_y(turn) @ (rot_y(yaw) @ [cx, 0, out]) + [x, 0, z]

            p.holes, p.upper = [], []
            for src, dst in ((inside["holes"], p.holes), (inside["upper"], p.upper)):
                for cx, out, y, w, h, yaw in src:
                    c = place(cx, out, yaw)
                    dst.append((float(c[0]), float(c[2]), y, w, h, turn + yaw))
            dx, out, dw, dh, yaw, leaf = inside["door"]
            c, hinge = place(dx, out, yaw), place(dx - dw / 2, out + 0.02, yaw)
            p.door = (float(c[0]), float(c[2]), dw, dh, turn + yaw)
            p.leaf = Piece()  # origin on the hinge, closed at yaw 0
            p.leaf.stamp(leaf, (-(dx - dw / 2), 0, -0.02))
            p.hinge = (float(hinge[0]), float(hinge[2]), turn + yaw)
    if drawn is not None:
        rng = drawn  # ivy and extras draw what they drew before the storeys grew
    for foot, yaw, width, height in spec.get("ivy", ()):
        flora.ivy(p, rng, (foot[0], 0.02, foot[1]), yaw, width, height, lod, spec.get("bloom"))
    for extra in spec.get("extras", ()):
        extra(p, rng, lod)
    return p


def footprints(spec):
    """[(x, z, width, depth, eave)] of every volume, in the house frame."""
    out = []
    for v in spec["volumes"]:
        x, z = v.get("at", (0, 0))
        w, d = v["w"], v["d"]
        if abs(math.sin(v.get("yaw", 0.0))) > 0.5:
            w, d = d, w
        out.append((x, z, w, d, v.get("ground", GROUND) + (v.get("upper", UPPER) if v.get("floors", 2) > 1 else 0)))
    return out


# ---- what makes each building its own -----------------------------------------

def porch(x, z, width, depth=0.9, height=1.7, colour="#8a6a9c"):
    def f(p, rng, lod):
        for s in (-1, 1):
            p.o.tube([(x + s * width / 2, 0, z + depth), (x + s * width / 2, height - 0.25, z + depth)], 0.06, PLANK,
                     linear(kit.BEAM), 8 if lod == 0 else 4)
        kit.slope(p, rng, (x + width / 2 + 0.15, height - 0.28, z + depth + 0.15), (-width - 0.3, 0, 0),
                  (0, 0.42, -depth - 0.15), colour, lod, 0.2)
        if lod == 0:
            for s in (-1, 1):
                flora.ivy(p, rng, (x + s * width / 2, 0.0, z + depth + 0.02), 0.0, 0.25, height - 0.3,
                          bloom="#ffc3d6")
    return f


def balcony(x, y, z, width):
    def f(p, rng, lod):
        p.o.box((width, 0.09, 0.55), (x, y, z + 0.27), PLANK, linear(kit.WOOD), 0.015 if lod == 0 else 0)
        n = int(width / 0.2) if lod == 0 else 2
        for i in range(n + 1):
            p.o.box((0.045, 0.42, 0.045), (x - width / 2 + 0.05 + i * (width - 0.1) / n, y + 0.25, z + 0.52), PLANK,
                    linear(kit.TRIM) * 0.85)
        p.o.box((width + 0.04, 0.06, 0.09), (x, y + 0.47, z + 0.52), PLANK, linear(kit.BEAM), 0.012 if lod == 0 else 0)
        for i in range(int(width / 0.7)):
            kit.bush(p, rng, (x - width / 2 + 0.35 + i * 0.72, y + 0.45, z + 0.52), 0.26, lod, True)
    return f


def barn_doors(z):
    def f(p, rng, lod):
        for s in (-1, 1):
            r = rot_y(s * 0.0 if s < 0 else 0.55)
            hinge = np.array([s * 0.95, 0, z + 0.04])
            boards = 6 if lod == 0 else 1
            for i in range(boards):
                c = hinge + r @ [-s * (i + 0.5) * 0.93 / boards, 0.94, 0.02]
                p.o.box((0.93 / boards - 0.01, 1.88, 0.05), c, PLANK, kit.tint("#b56a52", rng), 0.01 if lod == 0 else 0, rot=r)
            for dy in (0.3, 1.55):
                p.o.box((0.9, 0.09, 0.02), hinge + r @ [-s * 0.46, dy, 0.06], PLANK, linear(kit.TRIM), rot=r)
            p.o.box((1.5, 0.08, 0.02), hinge + r @ [-s * 0.46, 0.93, 0.065], PLANK, linear(kit.TRIM),
                    rot=r @ rot_z(s * 1.02))
        p.o.quad((-0.96, 0, z + 0.015), (0.96, 0, z + 0.015), (0.96, 1.9, z + 0.015), (-0.96, 1.9, z + 0.015), INTERIOR,
                 linear("#6a4a3a"))
        straw = linear("#dcb866")
        for x, y in ((0.2, 0.2), (0.62, 0.2), (0.42, 0.55)):
            p.o.box((0.42, 0.36, 0.34), (x, y, z + 0.22), THATCH, straw * rng.uniform(0.9, 1.1), 0.07 if lod == 0 else 0)
    return f


def inn_sign(x, z):
    def f(p, rng, lod):
        kit.sign(p, rng, (x, 2.35, z), "moon", lod)
    return f


def belfry(eave):
    """The village landmark on its square tower: clock drum, open bells, tall roof."""
    def add(p, rng, lod):
        stone, beam = linear("#d6cab4"), linear(kit.BEAM)
        fine = lod == 0
        # the cornice rests on the walls: any lower, its underside leaves with the fake rooms
        p.o.box((3.2, 0.12, 3.2), (0, eave + 0.06, 0), kit.STONE, stone, 0.03 if fine else 0)
        p.o.box((2.5, 0.9, 2.5), (0, eave + 0.55, 0), PLASTER, linear("#efe4cc"), 0.03 if fine else 0, skip=("-y",))
        p.o.box((2.75, 0.1, 2.75), (0, eave + 1.05, 0), kit.STONE, stone, 0.025 if fine else 0)
        q = Piece()
        kit.round_window(q, rng, (0, 0, 0), 0.34, lod)
        p.stamp(q, (0, eave + 0.55, 1.26))
        for end in ((0, 0.24), (0.17, 0.0)):
            p.o.tube([(0, eave + 0.55, 1.33), (end[0], eave + 0.55 + end[1], 1.33)], 0.02, kit.METAL,
                     linear(kit.IRON), 6)
        for x in (-0.95, 0, 0.95):
            for z in (-0.95, 0, 0.95):
                if x or z:
                    p.o.box((0.16, 1.0, 0.16), (x, eave + 1.6, z), PLANK, beam, 0.025 if fine else 0)
        p.o.lathe([(0.42, 0), (0.33, 0.1), (0.24, 0.42), (0.14, 0.56), (0.001, 0.6)], (0, eave + 1.3, 0),
                  kit.METAL, linear("#b98f4a"), 24 if fine else 8)
        p.o.tube([(0, eave + 1.86, 0), (0, eave + 2.12, 0)], 0.03, kit.METAL, linear(kit.IRON), 8)  # the bell hangs
        p.o.box((2.4, 0.12, 2.4), (0, eave + 2.14, 0), PLANK, beam, 0.02 if fine else 0)
        p.o.lathe([(1.15, 0), (1.85, 0), (1.3, 0.45), (0.62, 1.35), (0.001, 2.3)], (0, eave + 2.18, 0), kit.CLAY,
                  linear("#5f6f86"), 32 if fine else 8)
        p.o.lathe([(0.05, 0), (0.03, 0.3), (0.09, 0.38), (0.001, 0.5)], (0, eave + 4.4, 0), kit.METAL,
                  linear("#c8a050"), 10)
    return add


def V(**kw):
    return kw


def specs():
    """name -> spec, all facing +Z."""
    out = {}
    out["h_bakery"] = dict(seed=11, volumes=[
        V(w=3.9, d=3.5, wall="#eed9ae", jetty=0.0, roof="#cc6b4c", shutters="#4f8f86", shop="bread", awn=("#e8705f", "#fbf0dc"),
          upper=1.55, rise=1.95, cap=0.55),
        V(w=1.7, d=1.9, floors=1, at=(-2.45, -0.9), wall="#efd5ae", roof="#cc6b4c", door=False, chimney=True,
          rise=0.8, material=BRICK, timber=False, rounds=())],
        ivy=[((-1.7, 1.85), 0.0, 0.7, 2.3)])
    out["h_potion"] = dict(seed=27, volumes=[
        V(w=2.9, d=3.0, ground=1.75, wall="#b9c4a8", jetty=0.22, timber=True, roof="#6c7fa6", shutters="#c9704c", shop="moon", door_x=-0.5,
          rise=1.95, dormers=(1,), upper=1.5, cap=0.56)],
        ivy=[((1.2, 1.6), 0.0, 0.7, 3.0), ((1.6, 0.2), math.pi / 2, 1.5, 2.4)], bloom="#b9a2ec")
    out["h_tea"] = dict(seed=35, volumes=[
        V(w=3.1, d=3.8, yaw=math.pi / 2, front=-math.pi / 2, wall="#e6d3b3", material=BRICK, roof="#8a5a48", shutters="#5d86a8",
          shop="cup", awn=("#5fb3a8", "#fbf0dc"), rise=1.15, dormers=(-1,), door_x=-1.0, rounds=(0.0, math.pi), upper=1.66, cap=0.32)])
    out["h_flower"] = dict(seed=48, volumes=[
        V(w=3.0, d=2.7, wall="#e9c46f", roof="#5d7a6a", jetty=0.05, shutters="#6f9a58", doorc="#4f7d8c", shop="flower",
          awn=("#8a78b8", "#f4e6b8"), upper=1.5, rise=1.6, cap=0.46)],
        ivy=[((1.25, 1.45), 0.0, 0.8, 2.6), ((1.65, 0.0), math.pi / 2, 1.8, 2.2)], bloom="#f29ab5")
    out["h_thatch_a"] = dict(seed=63, volumes=[
        V(w=2.7, d=2.9, floors=1, wall="#f8ead8", thatch=True, shutters="#d9776a", timber=False, rise=1.9)],
        ivy=[((-1.0, 1.55), 0.0, 0.8, 1.6)], bloom="#fff0dc")
    out["h_tall"] = dict(seed=52, volumes=[
        V(w=2.9, d=3.7, ground=1.7, wall="#a9bcc4", jetty=0.0, roof="#c2754a", shutters="#e0a043", doorc="#8f4f5a", dormers=(1, -1),
          rise=1.62, upper=1.62, cap=0.46)],
        ivy=[((-1.0, 1.95), 0.0, 0.7, 2.8)])
    out["h_inn"] = dict(seed=71, volumes=[
        V(w=3.9, d=5.6, yaw=math.pi / 2, front=-math.pi / 2, ground=1.75, wall="#e8d5a8", roof="#b95a45",
          shutters="#3f7f78", door_x=-0.45, door_size=(1.0, 1.36), rise=1.55, upper=1.78, dormers=(-1,), rounds=(0.0, math.pi)),
        V(w=2.7, d=3.0, at=(1.75, 1.9), ground=1.75, wall="#d8bc90", roof="#b95a45", shutters="#3f7f78", door=False,
          material=RUBBLE, gable=PLASTER, rise=1.35, upper=1.78)],
        extras=[porch(-0.1, 1.95, 1.7, 0.95, 1.85, "#b95a45"), balcony(-1.75, 1.82, 2.09, 1.7), inn_sign(0.95, 2.1)],
        ivy=[((-2.55, 2.0), 0.0, 0.7, 2.9), ((3.1, 2.3), math.pi / 2, 1.3, 2.6)], bloom="#ff9d7c")
    out["h_mill"] = dict(seed=83, volumes=[
        V(w=4.1, d=3.6, ground=1.8, jetty=0.0, wall="#e9ddc6", material=RUBBLE, gable=PLANK, roof="#5f7f9a", shutters="#d9776a",
          timber=False, rise=1.82, rounds=(0.0,), upper=1.55, cap=0.52)],
        ivy=[((1.7, 1.9), 0.0, 0.8, 2.4)])
    out["h_barn"] = dict(seed=91, volumes=[
        V(w=3.9, d=3.8, floors=1, ground=2.25, wall="#8f6248", material=PLANK, thatch=True, door_x=0.3, door_size=(1.2, 1.7), doorc="#7a4a36", timber=False,
          rise=2.1, plinth=0.3, chimney=False)],
        extras=[], ivy=[((-1.95, 0.4), -math.pi / 2, 1.6, 2.0)])
    out["h_ell"] = dict(seed=17, volumes=[
        V(w=2.4, d=3.8, yaw=math.pi / 2, front=-math.pi / 2, floors=1, wall="#f3d9c0", roof="#5f9088",
          shutters="#c8574a", door_x=0.55, rise=1.5, timber=False, rounds=(0.0, math.pi)),
        V(w=2.1, d=2.6, at=(-0.9, 0.7), floors=1, wall="#f6e6cc", roof="#5f9088", shutters="#c8574a", door=False, rise=1.7)],
        ivy=[((1.6, 1.25), 0.0, 0.6, 1.5)], bloom="#ffd45e")
    out["h_narrow"] = dict(seed=23, volumes=[
        V(w=2.9, d=3.1, ground=1.65, wall="#d8d2c4", roof="#4f5f72", jetty=0.18, shutters="#e0a043", doorc="#4f7d8c", door_x=0.3,
          rise=1.6, upper=1.52, cap=0.46)],
        ivy=[((-1.45, 0.0), -math.pi / 2, 1.5, 2.6)])
    out["h_thatch_b"] = dict(seed=29, volumes=[
        V(w=2.3, d=3.6, yaw=math.pi / 2, front=-math.pi / 2, floors=1, wall="#dfe8cf", thatch=True, shutters="#8f6a9c",
          timber=True, door_x=-0.8, rise=1.6, rounds=(0.0, math.pi))])
    out["h_long"] = dict(seed=37, volumes=[
        V(w=2.9, d=4.4, yaw=math.pi / 2, front=-math.pi / 2, wall="#c98e62", roof="#6c7fa6", shutters="#6f9a58",
          door_x=0.9, rise=1.12, dormers=(-1,), jetty=0.1, rounds=(0.0, math.pi), upper=1.66, cap=0.3)],
        ivy=[((-2.0, 1.6), 0.0, 0.9, 2.2)])
    out["h_stone"] = dict(seed=41, volumes=[
        V(w=2.9, d=2.9, jetty=0.0, wall="#ded3c0", material=RUBBLE, gable=PLASTER, roof="#8c5a50", shutters="#4f8f86", rise=1.3,
          timber=False, upper=1.57, cap=0.36),
        V(w=1.6, d=2.0, at=(2.2, -0.2), floors=1, wall="#c49a72", material=PLANK, roof="#8c5a50", door=False,
          timber=False, rise=0.75, chimney=False, rounds=())],
        ivy=[((-1.05, 1.55), 0.0, 1.0, 2.7)], bloom="#fff0dc")
    out["h_tower"] = dict(seed=6, volumes=[
        V(w=3.0, d=3.0, ground=1.8, upper=1.8, jetty=0.0, wall="#e4d8c0", material=RUBBLE, gable=PLASTER, shutters=None,
          roof="#5f6f86", belfry=True, door_size=(kit.DOOR_W, 1.2), door_x=0.5, doorc="#4f7d8c", timber=False,
          chimney=False, rounds=(), plinth=0.55)],
        extras=[belfry(3.6)])
    # the rise before the storeys grew, volume by volume
    before = {"h_bakery": [None], "h_potion": [2.1], "h_tea": [1.35], "h_flower": [None], "h_tall": [1.8],
              "h_inn": [1.9, 1.6], "h_mill": [2.0], "h_narrow": [1.75], "h_long": [1.3],
              "h_stone": [1.5], "h_tower": [None]}
    for name, rises in before.items():
        for v, rise in zip(out[name]["volumes"], rises):
            v["was"] = dict(rise=rise, upper=UPPER)
    for name, spec in out.items():
        spec["interior"] = True
    return out


def windmill_sails():
    """Hub and four sails of a windmill around the wind shaft (+Z), turned by the engine."""
    p = Piece()
    p.o.tube([(0, 0, -0.2), (0, 0, 0.2)], 0.28, PLANK, linear("#6f5240"), 10)
    for k in range(4):
        a = k * math.pi / 2 + 0.5
        r = np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]])
        p.o.box((0.14, 4.4, 0.1), r @ [0, 2.2, 0], PLANK, linear("#8d684c"), rot=r)
        p.o.box((0.9, 3.2, 0.04), r @ [0.5, 2.6, 0], FLAT, linear("#f1e3c4"), rot=r)
    p.o.spin(5)
    return p


def mill_wheel(lod=0):
    """Water wheel around its axle (+Z), turned by the engine."""
    p = Piece()
    r, wood = 0.95, linear("#9c7456")
    n = 16 if lod == 0 else 8
    for z in (-0.2, 0.2):
        ring = [(math.cos(a) * r, math.sin(a) * r, z) for a in np.linspace(0, math.tau, n + 1)]
        p.o.tube(ring, 0.05, PLANK, wood, 6 if lod == 0 else 3)
        for k in range(8):
            a = k * math.tau / 8
            p.o.tube([(0, 0, z), (math.cos(a) * r, math.sin(a) * r, z)], 0.032, PLANK, wood * 0.85, 4)
    for k in range(n):
        a = (k + 0.5) * math.tau / n
        p.o.box((0.26, 0.035, 0.46), (math.cos(a) * r, math.sin(a) * r, 0), PLANK, wood * (0.85 + 0.2 * (k % 2)),
                rot=rot_z(a))
    p.o.tube([(0, 0, -0.32), (0, 0, 0.75)], 0.08, PLANK, linear(kit.BEAM), 8)
    p.o.spin(1)
    return p
