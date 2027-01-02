"""Composes the village and its surroundings from the kit and writes meshes,
light map and layout.

    python3 art/village/build.py        (needs numpy and Pillow)

Output goes to art/village/out/ (not versioned): glTF modules with their levels
of detail, merged clusters, ground sectors, horizon wedges and placement.json.
Village space: +Z is south (the way in), the square is around (0, -2), the
terrace is north, the stream crosses at z = 9.45.
"""

import json
import contextlib
import io
import itertools
import math
import os
import subprocess
import sys
import pathlib
import random
import shutil
import time

import numpy as np
from PIL import Image

import flora
import floors
import folk
import houses
import coplanar
import hidden
import interiors
from jobs import parallel
import simplify
import stamp
import upstairs
import kit
import lodcolour
import mesh as meshlib
import weather
from kit import Piece
from mesh import (COBBLE, FLAT, GLOW, GRASS, METAL, MOSS, PLANK, RUBBLE, SOIL, SPIN, STONE, Mesh, Occlusion, bake, linear, rot_x, rot_y,
                  write_glb)

STARTED = time.time()  # an input written after this may not be the one imported
OUT = pathlib.Path(__file__).resolve().parent / "out"
PLANTING = pathlib.Path(__file__).resolve().with_name("planting.json")
ROOT = OUT.parents[2]
HALF = 32.0           # detailed ground
SECTOR = 16.0
WORLD = 224.0         # the horizon
TERRACE_H = 1.2
TERRACE = (-10.6, 10.6, -17.0, -9.4)  # x0, x1, z0, z1
STAIRS = (-1.2, 1.2, -9.4, -7.2)
TREE = (-2.6, -2.6)
BRIDGE_X = 1.25
BRIDGE_Z = (7.6, 11.3)
BRIDGE_H = 0.62
WATER_Y = -0.1
SPRING = -74.0
CLUSTER_DISTANCE = 8.0
S, E, W, N = 0.0, math.pi / 2, -math.pi / 2, math.pi  # way a front looks

SPECS = houses.specs()
PAVERS = ["#d3bd99", "#bba58b", "#e2cca6", "#a99c99", "#cda789", "#d9c29c"]
ROSE = 2.66

# name, x, y, z, yaw
PLACES = [
    ("h_bakery", -3.7, 0, 14.0, E), ("h_potion", 3.6, 0, 14.4, W - 0.06), ("h_narrow", -3.5, 0, 19.6, E + 0.12),
    ("h_thatch_a", 4.3, 0, 19.4, W - 0.25), ("h_tea", -4.0, 0, 4.7, E), ("h_flower", 3.5, 0, 5.2, W),
    ("h_inn", 10.6, 0, -3.2, W), ("h_stone", 9.6, 0, 3.6, W - 0.3), ("h_tall", -8.0, 0, 2.7, N),
    ("h_long", -12.9, 0, 2.9, N + 0.08), ("h_thatch_b", -8.3, 0, -5.9, S), ("h_ell", -13.4, 0, -6.2, S + 0.12),
    ("h_thatch_a", -19.0, 0, -1.4, E + 0.1), ("h_thatch_b", -6.9, TERRACE_H, -13.4, S + 0.14),
    ("h_narrow", -1.9, TERRACE_H, -14.8, S), ("h_flower", 6.6, TERRACE_H, -13.0, S - 0.14),
    ("h_mill", -13.2, 0, 12.7, S + 0.05), ("h_barn", 12.4, 0, 15.6, W + 0.12),
    ("h_tower", 2.4, TERRACE_H, -13.4, -0.08),
]


def smooth(x, a, b):
    t = np.clip((np.asarray(x, float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def noise(x, z):
    return np.sin(x * 1.7 + np.sin(z * 0.9) * 2) * np.sin(z * 2.1 + x * 0.6)


def fbm(x, z):
    return (np.sin(x * 0.047 + np.sin(z * 0.031) * 2) * np.cos(z * 0.053 - x * 0.017) * 0.62
            + np.sin(x * 0.11 + z * 0.07 + 2) * np.sin(z * 0.13 - x * 0.05) * 0.26
            + noise(x * 0.16, z * 0.16) * 0.12)


# ---- the lie of the land ------------------------------------------------------

def stream_z(x):
    x = np.asarray(x, float)
    near = smooth(np.abs(x), 3.0, 8.0) * (0.55 * np.sin(x * 0.33 + 1.2) + 0.2 * np.sin(x * 0.9))
    return 9.45 + near + smooth(np.abs(x), 22, 70) * 11 * np.sin(x * 0.042 + 0.6)


def stream_w(x):
    """Half width: irregular, wider away from the village, a pond at the spring."""
    x = np.asarray(x, float)
    w = 1.18 + smooth(np.abs(x), 2.0, 6.0) * (0.2 * np.sin(x * 0.85) + 0.13 * np.sin(x * 2.3 + 1))
    w = w + smooth(np.abs(x), 30, 80) * 1.6 + 6.0 * np.exp(-((x - SPRING - 5) / 6.0) ** 2)
    return w * smooth(x, SPRING - 4, SPRING + 3)


def stream_distance(x, z):
    """Signed distance to the water's edge, negative in the water."""
    w = stream_w(x)
    return np.where(w > 0.05, np.abs(z - stream_z(x)) - w, 99.0)


ROADS = [
    [(0, 22.5), (0.6, 30), (-2.5, 42), (-9, 58), (-6, 80), (6, 108), (2, 150), (14, 230)],
    [(-17, -1.8), (-24, -2.5), (-31, -8), (-44, -12), (-58, -30), (-62, -55), (-86, -84), (-95, -230)],
    [(8.0, -6.5), (13, -10), (22, -14), (30, -26), (48, -34), (66, -58), (104, -66), (230, -80)],
    [(9, 12.2), (13, 20), (20, 25), (34, 30), (60, 52), (140, 66), (230, 90)],
]


def segment_distance(x, z, line):
    best = np.full(np.shape(x), 1e9)
    for (ax, az), (bx, bz) in zip(line, line[1:]):
        dx, dz = bx - ax, bz - az
        t = np.clip(((x - ax) * dx + (z - az) * dz) / (dx * dx + dz * dz), 0, 1)
        best = np.minimum(best, np.hypot(x - ax - dx * t, z - az - dz * t))
    return best


def road_distance(x, z):
    return np.minimum.reduce([segment_distance(x, z, r) for r in ROADS])


def paved_distance(x, z):
    """Signed distance to the paving, with a ragged edge."""
    lane = segment_distance(x, z, [(0, 2), (0, 12), (0.3, 18), (0, 22.6)]) - 1.45
    square = (np.hypot(x / 6.6, (z + 2.0) / 5.9) - 1.0) * 5.9
    west = segment_distance(x, z, [(-4, -1.6), (-10, -1.35), (-17.2, -1.8)]) - 1.6
    north = segment_distance(x, z, [(0, -2), (0, -7.6)]) - 1.3
    east = np.maximum(np.maximum(3.0 - x, x - 7.4), np.maximum(-6.6 - z, z - 3.0))
    mill = segment_distance(x, z, [(-1.2, 12.6), (-6, 14.6), (-11, 15.6), (-13.2, 15.0)]) - 0.55
    d = np.minimum.reduce([lane, square, west, north, east, mill])
    return d + 0.22 * noise(x * 1.3, z * 1.1) + 0.1 * noise(x * 3.1, z * 2.7)


def height(x, z):
    x, z = np.asarray(x, float), np.asarray(z, float)
    r = np.hypot(x * 0.92, z)
    f = fbm(x, z)
    hills = smooth(r, 30, 85) * (4.5 + 6.5 * f) + smooth(r, 80, 215) * (17 + 17 * fbm(x * 0.6 + 40, z * 0.6 - 9))
    hills = hills * (0.12 + 0.88 * smooth(np.abs(z - stream_z(x)), 3, 34)) * (0.3 + 0.7 * smooth(road_distance(x, z), 2, 20))
    # the ground rises behind the terrace so that it is a slope, not a box
    back = TERRACE_H * smooth(-z, 16.2, 17.4) * (1 - smooth(np.abs(x), 10.8, 17.0))
    y = hills + back
    d = stream_distance(x, z)
    bed = -0.12 - 0.34 * smooth(-d, 0, 0.8)
    shore = -0.12 * (1 - smooth(d, 0.0, 0.55))
    return np.where(d < 0, bed, y + shore)


def on_terrace(x, z):
    return TERRACE[0] < x < TERRACE[1] and TERRACE[2] < z < TERRACE[3]


def house_boxes(places=None):
    """[(x, z, half width, half depth, yaw, y, eave)] of every building volume."""
    out = []
    for name, x, y, z, yaw in PLACES if places is None else places:
        for cx, cz, w, d, eave in houses.footprints(SPECS[name]):
            q = rot_y(yaw) @ [cx, 0, cz]
            out.append((x + q[0], z + q[2], w / 2, d / 2, yaw, y, eave))
    return out


BOXES = house_boxes()


def inside_house(x, z, margin=0.0, boxes=None):
    for cx, cz, hx, hz, yaw, *_ in BOXES if boxes is None else boxes:
        dx, dz = x - cx, z - cz
        c, s = math.cos(yaw), math.sin(yaw)
        if abs(c * dx - s * dz) < hx + margin and abs(s * dx + c * dz) < hz + margin:
            return True
    return False


def free(x, z, margin=0.0):
    if inside_house(x, z, margin) or stream_distance(x, z) < margin * 0.5:
        return False
    return not (TERRACE[0] - 0.3 < x < TERRACE[1] + 0.3 and TERRACE[2] < z < STAIRS[3])


# ---- terrain ------------------------------------------------------------------

FIELDS = ["#e6c566", "#a994cc", "#b58a5e", "#e8d45a", "#8fb457", "#a9c46a", "#d9a85c", "#7ea653"]


def terrain_colour(x, z, y):
    base = np.empty(x.shape + (3,))
    a = np.clip(0.5 + 0.7 * noise(x * 0.23, z * 0.19) + 0.3 * noise(x * 0.9, z * 1.1), 0, 1)[..., None]
    base[:] = linear("#86a94f") * (1 - a) + linear("#a9c265") * a
    # patchwork of fields, on a tilted grid, away from the village
    u, v = x * 0.93 + z * 0.37 + 5 * np.sin(z * 0.03), z * 0.93 - x * 0.37 + 5 * np.sin(x * 0.037)
    cu, cv = np.floor(u / 17.0), np.floor(v / 13.0)
    pick = np.abs(np.sin(cu * 12.99 + cv * 78.23) * 43758.5453) % 1.0
    r = np.hypot(x, z)
    field = (r > 34) & (pick < 0.62) & (stream_distance(x, z) > 2.5)
    cols = np.array([linear(c) for c in FIELDS])
    index = (pick / 0.62 * len(FIELDS)).astype(int) % len(FIELDS)
    furrow = 0.9 + 0.16 * (np.sin(u * (3.0 + 2 * (index % 3))) > 0)
    edge = (np.minimum(u % 17.0, v % 13.0) < 0.9)
    base = np.where(field[..., None], cols[index] * furrow[..., None], base)
    base = np.where((field & edge)[..., None], linear("#6f8f45"), base)
    # worn earth: roads, paving rims, wall feet, stream shore
    def blend(t, colour):
        t = np.clip(t, 0, 1)[..., None]
        return base * (1 - t) + linear(colour) * t
    base = blend(1 - smooth(paved_distance(x, z) + 0.3 * noise(x * 2, z * 2), 0.0, 0.75), "#93895a")
    base = blend(1 - smooth(paved_distance(x, z), -0.5, 0.0), "#7d6b50")
    road = road_distance(x, z) + 0.35 * noise(x * 0.8, z * 0.8)
    base = blend((1 - smooth(road, 0.7, 1.7)) * smooth(paved_distance(x, z), 0, 0.5), "#c4a374")
    base = blend((1 - smooth(road, 0.0, 0.35)) * smooth(r, 24, 30) * 0.6, "#93a558")
    d = stream_distance(x, z)
    base = blend(1 - smooth(d + 0.2 * noise(x * 3, z * 3), 0.1, 0.7), "#8d8560")
    base = blend(1 - smooth(d, -0.45, 0.05), "#5d6a55")
    wet = 1 - 0.18 * (1 - smooth(d, 0, 2.5))
    return base * wet[..., None]


def terrain_tile(m, x0, z0, size, cell, skirt=0.6):
    n = int(round(size / cell))
    gx, gz = np.meshgrid(x0 + np.arange(n + 1) * cell, z0 + np.arange(n + 1) * cell)
    y = height(gx, gz) - 0.004
    y = y + 0.006 * (1 - smooth(paved_distance(gx, gz), -0.3, 0.1))  # joints full of earth
    e = 0.25
    nx = height(gx - e, gz) - height(gx + e, gz)
    nz = height(gx, gz - e) - height(gx, gz + e)
    nrm = np.stack([nx, np.full(gx.shape, 2 * e), nz], -1)
    col = terrain_colour(gx, gz, y)
    pts = np.stack([gx, y, gz], -1)
    base = np.arange((n + 1) * (n + 1)).reshape(n + 1, n + 1)
    a, b, c, d = base[:-1, :-1], base[:-1, 1:], base[1:, 1:], base[1:, :-1]
    idx = np.concatenate([np.stack([a, c, b], -1).reshape(-1, 3), np.stack([a, d, c], -1).reshape(-1, 3)])
    uv = pts[..., [0, 2]] / 2.6
    m.add(pts.reshape(-1, 3), nrm.reshape(-1, 3), (1, 0, 0), uv.reshape(-1, 2), col.reshape(-1, 3), GRASS, idx)
    for line, out in ((base[0], (0, 0, -1)), (base[-1], (0, 0, 1)), (base[:, 0], (-1, 0, 0)), (base[:, -1], (1, 0, 0))):
        top = pts.reshape(-1, 3)[line]
        low = top - [0, skirt, 0]
        k = len(top)
        ids = []
        for i in range(k - 1):
            ids += [(i, i + 1, k + i + 1), (i, k + i + 1, k + i)]
        m.add(np.concatenate([top, low]), out, (1, 0, 0), np.concatenate([top[:, [0, 2]], low[:, [0, 2]] + 0.2]) / 2.6,
              np.tile(col.reshape(-1, 3)[line], (2, 1)) * 0.85, GRASS, ids)


# ---- paving -------------------------------------------------------------------

def cobble(m, x, y, z, rx, rz, turn, colour, h=0.032, sides=6, layer=STONE, rng=None):
    """One rounded paving stone: a low irregular dome."""
    if meshlib.SMOOTH and sides == 6:
        sides = 8
    pts, nrm = [(x, y + h, z)], [(0, 1, 0)]
    wob = [rng.uniform(0.8, 1.18) if rng else 1.0 for _ in range(sides)]
    for scale, up, lean in ((0.74, 0.92, 0.35), (1.0, 0.05, 1.3)):
        for i in range(sides):
            a = turn + i * math.tau / sides
            pts.append((x + math.cos(a) * rx * scale * wob[i], y + h * up, z + math.sin(a) * rz * scale * wob[i]))
            nrm.append((math.cos(a) * lean, 1, math.sin(a) * lean))
    idx = []
    for i in range(sides):
        j = (i + 1) % sides
        idx += [(0, 1 + i, 1 + j), (1 + i, 1 + sides + i, 1 + sides + j), (1 + i, 1 + sides + j, 1 + j)]
    uv = [(p[0] / 1.4, p[2] / 1.4) for p in pts]
    shade = np.outer([1.07] + [1.0] * sides + [0.72] * sides, colour)
    m.add(pts, nrm, (1, 0, 0), uv, shade, layer, idx)


DOORS = []
for _name, _x, _y, _z, _yaw in PLACES:
    _v = SPECS[_name]["volumes"][0]
    _q = rot_y(_yaw) @ [_v.get("door_x", 0.4), 0, (_v["w"] if _v.get("yaw") else _v["d"]) / 2 + 0.5]
    DOORS.append((_x + _q[0], _z + _q[2]))


def wear(x, z):
    """How much feet have polished the ground here, 0..1."""
    paths = [[(0.1, 23), (-0.25, 17), (0.15, 9), (-0.2, 3), (0.4, -3), (0, -7.5)], [(0.3, -3), (-6, -1.3), (-17, -1.9)],
             [(0.2, -1), (4.6, -2.6), (6.6, -3.4)], [(-0.2, 12.6), (-6, 14.6), (-13, 15)]]
    d = min(float(segment_distance(x, z, p)) for p in paths)
    for dx, dz in DOORS:
        d = min(d, math.hypot(x - dx, z - dz) * 0.85)
    return max(0.0, 1.0 - d / 0.85)


def paving(p, rng, lod):
    """Cobbles over everything paved: calm in the middle, broken and grown over
    at the edges, polished where people walk."""
    step_x, step_z = (0.305, 0.265) if lod == 0 else (1.0, 1.0)
    z, row = -8.3, 0
    while z < 23.2:
        x = -18.6 + (row % 2) * step_x * 0.5
        while x < 8.4:
            # laid by hand: stones of many lengths on courses that wander
            stretch = 1.0 if lod else rng.choice([0.72, 0.85, 1.0, 1.0, 1.18, 1.42])
            jx = x + step_x * (stretch - 1) / 2 + rng.uniform(-0.025, 0.025)
            jz = z + rng.uniform(-0.03, 0.03) + (0 if lod else 0.07 * math.sin(x * 1.1 + z * 2.3) + 0.04 * math.sin(x * 2.9 - z))
            x += step_x * stretch
            sd = float(paved_distance(jx, jz))
            if sd > 0.35 or on_terrace(jx, jz) or inside_house(jx, jz, -0.05) or stream_distance(jx, jz) < 0.25:
                continue
            if math.dist((jx, jz), TREE) < ROSE + 0.1 or (STAIRS[0] < jx < STAIRS[1] and jz < -7.2):
                continue
            col = linear(rng.choice(PAVERS))
            col = col * 0.45 + np.mean([linear(c) for c in PAVERS], axis=0) * 0.55  # one quarry
            col = col * (1.0 + 0.13 * float(noise(jx * 0.45, jz * 0.45)))
            if lod:
                if sd < 0.0:
                    p.o.quad((jx - 0.51, 0.014, jz + 0.51), (jx + 0.51, 0.014, jz + 0.51), (jx + 0.51, 0.014, jz - 0.51),
                             (jx - 0.51, 0.014, jz - 0.51), COBBLE, col * 0.92, normal=(0, 1, 0))
                continue
            edge = float(smooth(sd, -0.75, 0.35))
            if rng.random() < edge ** 2 * 0.85:
                # a stone is missing: grass, moss or a daisy takes the joint
                if rng.random() < 0.75:
                    flora.blades(p.f, rng, (jx, 0.005, jz), rng.randrange(4, 10), rng.uniform(0.05, 0.12), 0.09,
                                 width=0.016, sway=0.2)
                if rng.random() < 0.45:
                    flora.moss_cushion(p.o, rng, (jx, 0.004, jz), 0.13, 0.12, 0.022, 7)
                if rng.random() < 0.09:
                    flora.flower(p.f, rng, (jx + 0.04, 0.07, jz), 0.028, rng.choice(["#fff4e0", "#ffd45e", "#f6b6cc"]),
                                 stem=False, sway=0.15)
                continue
            w = wear(jx, jz)
            green = max(0.0, edge - 0.12) * (0.55 + 0.45 * float(noise(jx * 2.2, jz * 1.9))) * (1 - w)
            col = col * (1 - green) + linear("#8ca356") * green
            col = col * (1.0 + 0.14 * w) * rng.uniform(0.9, 1.08)
            big = (1.0 + 0.16 * float(noise(jx * 1.9, jz * 1.3)) + 0.1 * w - 0.22 * edge) * rng.choice([0.82, 0.95, 1.0, 1.0, 1.12])
            cobble(p.o, jx, 0.002, jz, rng.uniform(0.146, 0.172) * big * stretch, rng.uniform(0.126, 0.148) * big,
                   rng.uniform(0, 1.0), col, rng.uniform(0.022, 0.036) * (1.0 - 0.5 * w) + 0.006, sides=5, rng=rng)
            # joints: thin grass and moss where nobody treads
            if w < 0.1 and rng.random() < 0.045 + 0.3 * edge:
                flora.blades(p.f, rng, (jx + step_x * 0.5, 0.004, jz + 0.05), rng.randrange(2, 6), 0.055, 0.04,
                             width=0.012, sway=0.15)
        z += step_z
        row += 1
    rose_window(p, rng, lod)
    if lod:
        return
    kerbs(p, rng)
    beds(p, rng)


def rose_window(p, rng, lod):
    """Six rings of set stones round the old tree, two of them terracotta."""
    for k, r in enumerate((0.95, 1.28, 1.62, 1.95, 2.3, ROSE - 0.05)):
        n = int(math.tau * r / ((0.34 if k != 5 else 0.24) if lod == 0 else 1.1))
        for i in range(n):
            a = i * math.tau / n + k * 0.2
            x, z = TREE[0] + math.cos(a) * r, TREE[1] + math.sin(a) * r
            if inside_house(x, z, 0.0):
                continue
            col = linear("#bd8474" if k in (2, 5) else rng.choice(["#e6d5b4", "#d2c2aa", "#eddcbc"]))
            p.o.box((math.tau * r / n - 0.028, 0.05, 0.3 if k != 5 else 0.2), (x, 0.014, z), STONE,
                    col * rng.uniform(0.9, 1.08), 0.016 if lod == 0 else 0, rot=-a + math.pi / 2, skip=("-y",))


def kerbs(p, rng):
    """Dressed stones edging the way in."""
    for s in (-1, 1):
        z = 3.2
        while z < 21.8:
            w = rng.uniform(0.3, 0.55)
            x = s * 1.55 + rng.uniform(-0.025, 0.025)
            door = any(math.dist((x, z + w / 2), d) < 0.7 for d in DOORS)
            if not (BRIDGE_Z[0] - 0.4 < z + w / 2 < BRIDGE_Z[1] + 0.4) and not door and rng.random() < 0.9:
                p.o.box((0.15, 0.1, w - 0.03), (x, 0.022, z + w / 2), STONE,
                        linear(rng.choice(["#d9ccb2", "#b9ab9b", "#cfc0a2"])), 0.03, rot=rng.uniform(-0.06, 0.06),
                        skip=("-y",))
            z += w


BEDS = [(-5.2, -5.6, 0.62), (0.9, -5.9, 0.55), (-5.6, -0.9, 0.5), (3.6, 1.9, 0.5), (1.95, 3.6, 0.38),
        (-1.95, 17.9, 0.34), (1.95, 13.0, 0.34), (-2.0, 9.0 - 3.4, 0.36)]


def beds(p, rng):
    """Planted beds: a ring of stones, earth, and three heights of flowers."""
    for x, z, r in BEDS:
        if inside_house(x, z, r * 0.6):
            continue
        n = int(math.tau * r / 0.2)
        for i in range(n):
            a = i * math.tau / n
            p.o.box((math.tau * r / n - 0.015, 0.13, 0.12), (x + math.cos(a) * r, 0.05, z + math.sin(a) * r), STONE,
                    linear(rng.choice(["#d9ccb4", "#bcae9d", "#cdbfa6"])), 0.03, rot=-a + math.pi / 2, skip=("-y",))
        flora.moss_cushion(p.o, rng, (x, 0.04, z), r * 0.95, r * 0.95, 0.08, 12, "#6a5a3a")
        colours = rng.sample(["#f29ab5", "#ffd45e", "#b9a2ec", "#fff0dc", "#ff7f66"], 3)
        for k in range(int(r * r * 75)):
            a, d = rng.uniform(0, math.tau), math.sqrt(rng.random()) * r * 0.82
            q = (x + math.cos(a) * d, 0.08, z + math.sin(a) * d)
            inner = 1 - d / r
            flora.flower_patch(p.f, rng, q, 0.07, 3, 0.1 + 0.3 * inner, colours[int(d / r * 2.99)])
            if k % 3 == 0:
                flora.broad_leaves(p.f, rng, q, 0.1, 5)


# ---- terrace, bridge, banks ---------------------------------------------------

def masonry(p, rng, lod):
    x0, x1, z0, z1 = TERRACE
    top = TERRACE_H - 0.005
    for xa in np.arange(x0, x1 - 0.01, 1.06):
        xb = min(x1, xa + 1.06)
        for za, zb in ((z0, -13.4), (-13.4, -11.6), (-11.6, z1)):
            col = linear("#8fab58") * (1 + 0.08 * float(noise(xa, za)))
            p.o.quad((xa, top, zb), (xb, top, zb), (xb, top, za), (xa, top, za), GRASS, col, normal=(0, 1, 0))
    # flagged upper yard, ragged
    z = -12.7
    while z < z1 - 0.3:
        x = x0 + 0.4
        while x < x1 - 0.4:
            if not inside_house(x, z, 0.0) and (lod == 0) and rng.random() < 0.95 - 0.5 * smooth(-z, 11.6, 12.7):
                cobble(p.o, x + rng.uniform(-0.05, 0.05), TERRACE_H - 0.002, z + rng.uniform(-0.04, 0.04),
                       rng.uniform(0.17, 0.22), rng.uniform(0.14, 0.18), rng.uniform(0, 1),
                       linear(rng.choice(["#cbb797", "#d6c2a0", "#b9a58d"])), 0.022, rng=rng)
                if rng.random() < 0.12:
                    flora.blades(p.f, rng, (x + 0.19, TERRACE_H, z), 4, 0.07, 0.05, width=0.012)
            x += 0.4
        z += 0.34
    walls = [((x0, 0, z1), (STAIRS[0], 0, z1)), ((STAIRS[1], 0, z1), (x1, 0, z1)), ((x1, 0, z1), (x1, 0, z0 + 0.4)),
             ((x0, 0, z0 + 0.4), (x0, 0, z1))]
    for a, b in walls:
        kit.stone_course(p, rng, a, b, TERRACE_H - 0.08, 5, 0.2, lod,
                         ["#cfc2ab", "#bcae9d", "#dbcfb8", "#aca39b", "#a9ad8a"])
        a, b = np.array(a, float), np.array(b, float)
        d = b - a
        length = np.linalg.norm(d)
        u = d / length
        yaw = math.atan2(-u[2], u[0])
        n = max(1, int(length / (0.55 if lod == 0 else 4)))
        for i in range(n):
            c = a + u * (i + 0.5) * length / n + [0, TERRACE_H - 0.02, 0]
            p.o.box((length / n - 0.015, 0.11, 0.34), c, STONE, linear("#e6dac4") * rng.uniform(0.9, 1.05),
                    0.03 if lod == 0 else 0, rot=yaw)
        if lod == 0:  # plants living in the wall
            out = np.cross(u, [0, 1, 0])
            out = -out if np.dot(out, [0, 0, 1]) < -0.5 else out
            face = math.atan2(-u[2], u[0])
            for i in range(int(length / 0.55)):
                c = a + u * rng.uniform(0.1, length - 0.1) + np.array([math.sin(face), 0, math.cos(face)]) * 0.13
                k = rng.random()
                if k < 0.35:
                    flora.hanging(p.f, rng, c + [0, TERRACE_H - 0.03, 0], rng.uniform(0.25, 0.7), 4)
                elif k < 0.55:
                    flora.fern(p.f, rng, c + [0, rng.uniform(0.2, 0.8), 0], 0.22, 5)
                elif k < 0.8:
                    flora.blob(p.f, rng, c + [0, rng.uniform(0.2, 0.9), 0], (0.13, 0.1, 0.13), 30, 0.07,
                               ["#7f9c45", "#8fab4c", "#c08fd0"])
    steps = 9
    run = (STAIRS[3] - STAIRS[2]) / steps
    for i in range(steps):
        h = TERRACE_H * (i + 1) / steps
        z = STAIRS[3] - (i + 0.5) * run
        for k in range(3 if lod == 0 else 1):
            w = (STAIRS[1] - STAIRS[0]) / (3 if lod == 0 else 1)
            p.o.box((w - 0.012, 0.09, run + 0.05), (STAIRS[0] + w * (k + 0.5), h - 0.045, z + 0.01), STONE,
                    linear(rng.choice(["#e0d3bc", "#cbbda9", "#d6c6b0"])), 0.025 if lod == 0 else 0)
        p.o.box((STAIRS[1] - STAIRS[0], h - 0.08, run), (0, (h - 0.08) / 2, z - 0.03), RUBBLE, linear("#cdbfa8"),
                skip=("-y", "+y"))
        if lod == 0:
            for s in (-1, 1):
                if rng.random() < 0.7:
                    flora.moss_cushion(p.o, rng, (s * rng.uniform(0.85, 1.12), h, z - 0.02), 0.11, 0.06, 0.025, 7)
                    flora.blades(p.f, rng, (s * 1.12, h, z), 4, 0.07, 0.04, width=0.012)
    for s in (-1, 1):
        x = s * (STAIRS[1] + 0.14)
        n = 5 if lod == 0 else 2
        for i in range(n):
            t = (i + 0.5) / n
            h = TERRACE_H * t + 0.2
            z = STAIRS[3] - (STAIRS[3] - STAIRS[2]) * t
            p.o.box((0.26, h, (STAIRS[3] - STAIRS[2]) / n - 0.02), (x, h / 2, z), STONE,
                    linear("#c9bba5") * rng.uniform(0.9, 1.1), 0.035 if lod == 0 else 0)
    for a, b in (((x0 + 0.2, z1 - 0.12), (STAIRS[0] - 0.4, z1 - 0.12)),
                 ((STAIRS[1] + 0.4, z1 - 0.12), (x1 - 0.2, z1 - 0.12))):
        n = int((b[0] - a[0]) / (0.5 if lod == 0 else 1.6))
        for i in range(n + 1):
            x = a[0] + (b[0] - a[0]) * i / n
            p.o.box((0.07, 0.4, 0.07), (x, TERRACE_H + 0.23, a[1]), PLANK, linear("#e8dcc0"), 0.015 if lod == 0 else 0)
        p.o.box((b[0] - a[0] + 0.1, 0.07, 0.13), ((a[0] + b[0]) / 2, TERRACE_H + 0.46, a[1]), PLANK, linear("#b98a62"),
                0.02 if lod == 0 else 0)
        if lod == 0:
            for i in range(int((b[0] - a[0]) / 1.4)):
                flora.ivy(p, rng, (a[0] + 0.6 + i * 1.4, TERRACE_H, a[1] + 0.03), 0.0, 0.6, 0.45, bloom="#ffc3d6")


def bridge_height(z):
    t = (z - BRIDGE_Z[0]) / (BRIDGE_Z[1] - BRIDGE_Z[0])
    return BRIDGE_H * math.sin(math.pi * min(max(t, 0.0), 1.0)) + 0.02


def bridge(p, rng, lod):
    n = 13 if lod == 0 else 6
    zs = np.linspace(*BRIDGE_Z, n + 1)
    for za, zb in zip(zs, zs[1:]):
        ya, yb = bridge_height(za), bridge_height(zb)
        p.o.quad((-BRIDGE_X, yb - 0.02, zb), (BRIDGE_X, yb - 0.02, zb), (BRIDGE_X, ya - 0.02, za),
                 (-BRIDGE_X, ya - 0.02, za), SOIL, linear("#a8957a"))
        ang = math.atan2(yb - ya, zb - za)
        length = math.hypot(yb - ya, zb - za)
        for s in (-1, 1):
            x = s * (BRIDGE_X + 0.1)
            mid = (x, (ya + yb) / 2, (za + zb) / 2)
            p.o.box((0.26, 0.17, length - 0.012), (x, mid[1] - 0.1, mid[2]), STONE,
                    linear(rng.choice(["#d5c7ae", "#c0b29e", "#b0b095"])), 0.035 if lod == 0 else 0, rot=rot_x(-ang))
            for k in range(2 if lod == 0 else 1):
                p.o.box((0.18, 0.12, length - 0.02), (x, mid[1] + 0.07 + k * 0.125, mid[2] + (k * 0.11 if lod == 0 else 0)),
                        STONE, linear(rng.choice(["#cfc0a8", "#b8ab9a", "#dccfb6"])), 0.035 if lod == 0 else 0,
                        rot=rot_x(-ang))
            p.o.box((0.27, 0.065, length + 0.01), (x, mid[1] + 0.29, mid[2]), STONE, linear("#e8dcc4"),
                    0.022 if lod == 0 else 0, rot=rot_x(-ang))
    if lod == 0:
        for z in np.arange(BRIDGE_Z[0] + 0.1, BRIDGE_Z[1], 0.23):
            for x in np.arange(-BRIDGE_X + 0.14, BRIDGE_X - 0.05, 0.27):
                edge = abs(x) / BRIDGE_X
                col = linear(rng.choice(["#cbb797", "#d6c2a0", "#bfae96"])) * (1.1 - 0.2 * edge)
                if edge > 0.7 and rng.random() < 0.45:
                    col = col * 0.45 + linear("#8ca356") * 0.55
                    flora.blades(p.f, rng, (x, bridge_height(z), z), 4, 0.07, 0.05, width=0.012)
                cobble(p.o, x + rng.uniform(-0.03, 0.03), bridge_height(z) - 0.008, z, 0.14, 0.118, rng.uniform(0, 1),
                       col, 0.03, rng=rng)
        for s in (-1, 1):
            for k in range(5):
                z = rng.uniform(BRIDGE_Z[0] + 0.3, BRIDGE_Z[1] - 0.3)
                flora.hanging(p.f, rng, (s * (BRIDGE_X + 0.24), bridge_height(z) + 0.1, z), rng.uniform(0.25, 0.6), 4)
    for s in (-1, 1):
        for z in BRIDGE_Z:
            x = s * (BRIDGE_X + 0.1)
            p.o.box((0.34, 0.68, 0.34), (x, 0.24, z), STONE, linear("#d9ccb4"), 0.05 if lod == 0 else 0)
            p.o.lathe([(0.2, 0), (0.12, 0.08), (0.05, 0.1), (0.1, 0.19), (0.07, 0.26), (0.0, 0.3)], (x, 0.58, z),
                      STONE, linear("#e8dcc4"), 8 if lod == 0 else 4)


def banks(p, rng, lod):
    """Stones, pebbles and roots of an irregular shore."""
    if lod:
        return
    x = -30.0
    while x < 30.0:
        for side in (-1, 1):
            z = float(stream_z(x) + side * stream_w(x))
            if abs(x) < 1.7:
                continue
            k = rng.random()
            if k < 0.55:
                r = rng.uniform(0.09, 0.27)
                flora.rock(p.o, rng, (x + rng.uniform(-0.1, 0.1), -0.09, z + side * rng.uniform(-0.12, 0.16)),
                           (r, r * rng.uniform(0.55, 0.8), r * rng.uniform(0.7, 1.1)), moss=rng.uniform(0, 0.8))
            for _ in range(rng.randrange(0, 4)):
                r = rng.uniform(0.03, 0.07)
                cobble(p.o, x + rng.uniform(-0.2, 0.2), float(height(x, z + side * 0.1)), z + side * rng.uniform(-0.1, 0.3),
                       r, r * 0.8, rng.uniform(0, 3), linear(rng.choice(["#b9b0a4", "#cabfac", "#8f948c"])), r * 0.7, 5)
            if rng.random() < 0.5:
                zz = z + side * rng.uniform(0.02, 0.35)
                flora.blades(p.f, rng, (x, float(height(x, zz)), zz), rng.randrange(8, 20), rng.uniform(0.14, 0.34), 0.14)
            if rng.random() < 0.18:
                zz = z + side * rng.uniform(0.05, 0.3)
                flora.broad_leaves(p.f, rng, (x, float(height(x, zz)) + 0.02, zz), rng.uniform(0.14, 0.26))
        x += rng.uniform(0.22, 0.42)


def ground(lod):
    """One Piece per core sector, plus the masonry shared with them."""
    rng = random.Random(5)
    p = Piece()
    paving(p, rng, lod)
    masonry(p, rng, lod)
    bridge(p, rng, lod)
    banks(p, rng, lod)
    # stepping stones across the grass to gardens and doors
    for path in ([(-1.6, 20.8), (-8, 19), (-11.5, 15.4)], [(1.7, 11.9), (6.5, 13.4), (10, 15.6)],
                 [(7.6, 6.4), (11, 7.4), (14, 6.6)], [(-13.3, -0.2), (-13.4, -4.6)], [(4.6, 19.4), (8, 21.5), (12, 19)]):
        for a, b in zip(path, path[1:]):
            for i in range(int(math.dist(a, b) / 0.42)):
                t = i * 0.42 / math.dist(a, b)
                x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                if stream_distance(x, z) > 0.3 and paved_distance(x, z) > 0.2 and not inside_house(x, z) and lod == 0:
                    cobble(p.o, x + rng.uniform(-0.12, 0.12), float(height(x, z)) - 0.008, z + rng.uniform(-0.12, 0.12),
                           rng.uniform(0.15, 0.23), rng.uniform(0.13, 0.19), rng.uniform(0, 1),
                           linear("#cfc3ae") * rng.uniform(0.85, 1.05), 0.045, 7, rng=rng)
    tiles = split(p)
    count = int(2 * HALF / SECTOR)
    for i in range(count):
        for j in range(count):
            q = tiles.setdefault((i, j), Piece())
            terrain_tile(q.o, -HALF + i * SECTOR, -HALF + j * SECTOR, SECTOR, 0.5 if lod == 0 else 1.0)
    return tiles


# ---- the horizon --------------------------------------------------------------

def far_cell(x0, z0):
    """Mesh step of the countryside sector whose corner is (x0, z0)."""
    cx, cz = x0 + SECTOR / 2, z0 + SECTOR / 2
    r = math.hypot(cx, cz)
    cell = 2.0 if r < 44 else 4.0 if r < 100 else 8.0
    xs = np.linspace(x0, x0 + SECTOR, 9)
    if x0 > SPRING - 12 and np.any(np.abs(stream_z(xs) - cz) < SECTOR / 2 + 3):
        cell = min(cell, 4.0)
    return cell


def land(x, z):
    """Height of the countryside as drawn: the triangles of its coarse mesh."""
    x0, z0 = math.floor(x / SECTOR) * SECTOR, math.floor(z / SECTOR) * SECTOR
    if -HALF <= x0 < HALF and -HALF <= z0 < HALF:
        return float(height(x, z))
    c = far_cell(x0, z0)
    i, j = math.floor((x - x0) / c), math.floor((z - z0) / c)
    u, v = (x - x0) / c - i, (z - z0) / c - j
    ax, az = x0 + i * c, z0 + j * c
    h = height(np.array([ax, ax + c, ax + c, ax]), np.array([az, az, az + c, az + c])) - 0.004
    a, b, cc, d = (float(q) for q in h)
    return a + (b - a) * u + (cc - b) * v if u > v else a + (cc - d) * u + (d - a) * v


# What stands beyond the village square and stops the walker: x, z, radius.
FAR_SOLIDS = []


def far_tree(m, rng, x, z, s=1.0, pine=False):
    # Trunk where there is one; else the foot of the crown, down to the ground.
    FAR_SOLIDS.append([x, z, (0.8 if pine else 0.2 if math.hypot(x, z) < 90 else 0.9) * s])
    y = land(x, z)
    col = linear(rng.choice(["#6f9a52", "#86ab57", "#5c8a55", "#98b55c", "#7aa060"]))
    if rng.random() < 0.05:
        col = linear(rng.choice(["#eeb5c4", "#e8c768"]))
    trunk = math.hypot(x, z) < 90
    if trunk:
        m.box((0.28 * s, 1.35 * s, 0.28 * s), (x, y + 0.33 * s, z), FLAT, linear("#8a6a58"), skip=("-y", "+y", "-z", "+z"))
    if pine:
        m.lathe([(0.0, 0.75 * s), (1.0 * s, 0.6 * s), (0.45 * s, 2.0 * s), (0.62 * s, 1.95 * s), (0.0, 3.6 * s)], (x, y - (0 if trunk else 0.65 * s), z), FLAT,
                col * 0.8, 6)
    else:
        m.ball((x, y + (1.75 if trunk else 1.1) * s, z), (1.25 * s * rng.uniform(0.8, 1.2), 1.2 * s, 1.25 * s), FLAT, col, *((3, 7) if math.hypot(x, z) < 85 else (2, 5)))


def far_house(m, rng, x, z, yaw):
    y = land(x, z) - 0.15
    w, d, h = rng.uniform(2.6, 4.2), rng.uniform(2.4, 3.4), rng.uniform(1.6, 2.8)
    wc = linear(rng.choice(["#f6e2bd", "#f4cfc6", "#dfe8cf", "#f7ead2", "#c6dcea"]))
    rc = linear(rng.choice(["#cc6b4c", "#a65d6e", "#6c7fa6", "#d9b877", "#5f9088"]))
    q = Mesh()
    q.box((w, h, d), (0, h / 2, 0), FLAT, wc, skip=("-y", "+y"))
    a, b, top = w / 2 + 0.3, d / 2 + 0.25, h + w * 0.5
    q.quad((a, h - 0.1, b), (a, h - 0.1, -b), (0, top, -b), (0, top, b), FLAT, rc)
    q.quad((-a, h - 0.1, -b), (-a, h - 0.1, b), (0, top, b), (0, top, -b), FLAT, rc * 0.85)
    for s in (1, -1):
        q.tri((-s * w / 2, h, s * d / 2), (s * w / 2, h, s * d / 2), (0, top, s * d / 2), FLAT, wc)
        for sx in (-0.25, 0.25):
            q.quad((s * (sx * w - 0.2), 0.7, s * (d / 2 + 0.02)), (s * (sx * w + 0.2), 0.7, s * (d / 2 + 0.02)),
                   (s * (sx * w + 0.2), 1.2, s * (d / 2 + 0.02)), (s * (sx * w - 0.2), 1.2, s * (d / 2 + 0.02)), 100,
                   linear("#ffc873"))
    q.box((0.35, 0.9, 0.35), (w * 0.22, h + w * 0.35, 0), FLAT, linear("#c8826a"))
    m.stamp(q, (x, y, z), yaw)


HUB = (0.0, 5.6, 1.75)


def windmill(m, x, z, yaw):
    y = land(x, z)
    q = Mesh()
    q.lathe([(1.9, 0), (1.3, 5.2)], (0, 0, 0), RUBBLE, linear("#eadfc6"), 10)
    q.lathe([(1.55, 5.2), (0.9, 6.3), (0.0, 7.0)], (0, 0, 0), FLAT, linear("#b95a45"), 10)
    # the wind shaft, from inside the cap out to the hub
    q.tube([(0, HUB[1], 0.6), (0, HUB[1], HUB[2])], 0.16, PLANK, linear("#6f5240"), 8)
    start = len(q.parts)
    q.stamp(houses.windmill_sails().o, HUB)
    # The far countryside is one static mesh, which the engine does not draw:
    # the rotor only turns once placed as its own model, its origin on the hub.
    q.spin(0, start)
    m.stamp(q, (x, y - 0.2, z), yaw)


HAMLETS = [(-46, 22, 4), (38, -52, 5), (-30, -62, 5), (52, 34, 4), (-70, 66, 6), (20, 92, 5), (96, -24, 5),
           (-104, -30, 4), (8, -112, 6), (120, 92, 4)]


def ribbon(wedge, line, width, colour, lift=0.07):
    """A path laid on the coarse countryside, sample by sample."""
    for (ax, az), (bx, bz) in zip(line, line[1:]):
        length = math.hypot(bx - ax, bz - az)
        n = max(1, int(length / 1.2))
        px, pz = -(bz - az) / length * width / 2, (bx - ax) / length * width / 2
        for i in range(n):
            x0, z0 = ax + (bx - ax) * i / n, az + (bz - az) * i / n
            x1, z1 = ax + (bx - ax) * (i + 1) / n, az + (bz - az) * (i + 1) / n
            if max(abs(x0), abs(z0), abs(x1), abs(z1)) < HALF - 1 or stream_distance((x0 + x1) / 2, (z0 + z1) / 2) < 0.5:
                continue
            c = [(x0 + px, z0 + pz), (x1 + px, z1 + pz), (x1 - px, z1 - pz), (x0 - px, z0 - pz)]
            pts = [(x, land(x, z) + lift, z) for x, z in c]
            wedge((x0 + x1) / 2, (z0 + z1) / 2).quad(*pts, FLAT, colour, normal=(0, 1, 0))


def furrowed_field(wedge, rng, cx, cz, w, d, yaw, crop):
    """Ridges and furrows, some carrying a young or ripe crop."""
    soil, top = {"plough": ("#8a6248", "#a87c58"), "wheat": ("#c9a04e", "#efcf72"), "green": ("#7a6a44", "#8fbc52"),
                 "lavender": ("#8a7a5a", "#a48ad0"), "squash": ("#8a6a48", "#6f9d4c")}[crop]
    c, s = math.cos(yaw), math.sin(yaw)
    at = lambda u, v: (cx + c * u + s * v, cz - s * u + c * v)
    nu, nv = max(1, int(w / 2.0)), max(1, int(d / 2.0))
    for i in range(nu):  # trodden headland under the whole parcel
        for k in range(nv):
            q = [at(-w / 2 - 0.7 + (w + 1.4) * (i + a) / nu, -d / 2 - 0.7 + (d + 1.4) * (k + b) / nv)
                 for a, b in ((0, 1), (1, 1), (1, 0), (0, 0))]
            wedge(*at(0, 0)).quad(*[(x, land(x, z) + 0.025, z) for x, z in q], FLAT, linear("#a8935c"), normal=(0, 1, 0))
    rows, seg = int(d / 0.85), int(w / 1.6)
    high = {"plough": 0.2, "wheat": 0.42, "green": 0.3, "lavender": 0.34, "squash": 0.2}[crop]
    for k in range(rows):
        v = -d / 2 + (k + 0.5) * d / rows
        tone = rng.uniform(0.9, 1.1)
        for i in range(seg):
            u0, u1 = -w / 2 + i * w / seg, -w / 2 + (i + 1) * w / seg
            m = wedge(*at(u0, v))
            pts = []
            for u in (u0, u1):
                for dv, dy in ((-0.34, 0.03), (0.0, high), (0.34, 0.03)):
                    x, z = at(u, v + dv)
                    pts.append((x, land(x, z) + dy, z))
            a0, b0, c0, a1, b1, c1 = pts
            m.quad(c0, c1, b1, b0, FLAT, linear(top) * tone)
            m.quad(b0, b1, a1, a0, FLAT, linear(soil) * tone)
        if crop == "squash":
            for i in range(seg):
                x, z = at(-w / 2 + (i + rng.random()) * w / seg, v)
                wedge(x, z).ball((x, land(x, z) + 0.28, z), (0.24, 0.19, 0.24), FLAT, linear("#e8902e"), 2, 5)


def hedge(wedge, rng, a, b):
    length = math.dist(a, b)
    for i in range(int(length / 0.85) + 1):
        t = i * 0.85 / length
        x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        if stream_distance(x, z) < 0.8 or road_distance(x, z) < 1.4:
            continue
        r = rng.uniform(0.48, 0.72)
        col = linear(rng.choice(["#5c8a4e", "#6f9d4c", "#4f7d48"]))
        flora.lumps(wedge(x, z), rng, (x, land(x, z) + r * 0.5, z), (r, r * 0.85, r), col, 3, 6, 0.3)


def orchard(wedge, rng, cx, cz, nx, nz, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    fruit = linear(rng.choice(["#e2574c", "#f2a93b", "#f29ab5"]))
    for i in range(nx):
        for k in range(nz):
            u, v = (i - (nx - 1) / 2) * 2.7, (k - (nz - 1) / 2) * 2.7
            x, z = cx + c * u + s * v, cz - s * u + c * v
            if stream_distance(x, z) < 1.5 or road_distance(x, z) < 1.8:
                continue
            m, y = wedge(x, z), land(x, z)
            m.tube([(x, y - 0.1, z), (x, y + 0.9, z)], [0.11, 0.07], FLAT, linear("#8a6a58"), 4)
            flora.lumps(m, rng, (x, y + 1.35, z), (0.85, 0.7, 0.85), "#7aa449", 3, 7)
            for _ in range(6):
                a, h = rng.uniform(0, math.tau), rng.uniform(-0.3, 0.35)
                m.ball((x + math.cos(a) * 0.8, y + 1.35 + h, z + math.sin(a) * 0.8), 0.09, FLAT, fruit, 2, 4)


# x, z of the farms of the near ring; each gets fields, a hedge and a path
FARMS = [(-44, 2), (-36, 34), (-14, 46), (24, 44), (46, 12), (42, -22), (18, -44), (-20, -42), (-46, -26)]


def ring(wedge, rng, busy):
    """Farms, furrowed fields, hedges and orchards between 33 and 70 m."""
    taken = []

    def fits(x, z, r):
        return (max(abs(x), abs(z)) - r > HALF and stream_distance(x, z) > r * 0.8 and road_distance(x, z) > r * 0.75
                and all(math.hypot(x - a, z - b) > r + q for a, b, q in taken))

    crops = ["plough", "wheat", "green", "lavender", "squash"]
    for n, (fx, fz) in enumerate(FARMS):
        for k in range(24):  # nudge the farm until it stands clear
            x, z = fx + (rng.uniform(-7, 7) if k else 0), fz + (rng.uniform(-7, 7) if k else 0)
            if fits(x, z, 4.5):
                break
        else:
            continue
        taken.append((x, z, 4.5))
        busy.append((x, z))
        yaw = math.atan2(-x, -z)
        far_house(wedge(x, z), rng, x, z, yaw)
        bx, bz = x + math.cos(yaw) * 5.0, z - math.sin(yaw) * 5.0
        if stream_distance(bx, bz) > 3 and road_distance(bx, bz) > 2.5:
            far_house(wedge(bx, bz), rng, bx, bz, yaw + 1.57)
            busy.append((bx, bz))
        for _ in range(5):  # haystacks and beasts in the yard
            hx, hz = x + rng.uniform(-4, 4), z + rng.uniform(-4, 4)
            if math.hypot(hx - x, hz - z) > 2.6 and stream_distance(hx, hz) > 1:
                y = land(hx, hz)
                if rng.random() < 0.4:
                    wedge(hx, hz).lathe([(0.8, -0.1), (0.75, 0.5), (0.0, 1.3)], (hx, y, hz), FLAT, linear("#e0bf6c"), 8)
                else:
                    wedge(hx, hz).ball((hx, y + 0.32, hz), (0.3, 0.34, 0.42), FLAT, linear("#efe6d2"), 3, 6)
                    wedge(hx, hz).ball((hx, y + 0.5, hz + 0.4), 0.17, FLAT, linear("#6d5663"), 3, 5)
        # the path home, to the closest way out of the village
        ends = [r[0] for r in ROADS] + [(-31, -8), (30, -26), (34, 30), (-9, 58)]
        ex, ez = min(ends, key=lambda e: math.dist(e, (x, z)))
        mid = ((x + ex) / 2 + rng.uniform(-4, 4), (z + ez) / 2 + rng.uniform(-4, 4))
        ribbon(wedge, [(x, z), mid, (ex, ez)], 2.6, linear("#9d9a5c"), 0.05)
        ribbon(wedge, [(x, z), mid, (ex, ez)], 1.6, linear("#d2ae7c"), 0.1)
        placed, orchard_done = 0, False
        for k in range(60):
            if placed >= 3:
                break
            a, r = rng.uniform(0, math.tau), rng.uniform(8, 20)
            px, pz = x + math.cos(a) * r, z + math.sin(a) * r
            w, d = rng.uniform(8, 13), rng.uniform(6, 9)
            radius = max(w, d) / 2
            if not fits(px, pz, radius):
                continue
            taken.append((px, pz, radius * 0.9))
            busy.append((px, pz))
            turn = rng.uniform(-0.5, 0.5) + math.atan2(px, pz)
            if not orchard_done and placed == 1:
                orchard(wedge, rng, px, pz, 4, 3, turn)
                orchard_done = True
            else:
                furrowed_field(wedge, rng, px, pz, w, d, turn, crops[(n + placed) % len(crops)])
            c, s = math.cos(turn), math.sin(turn)
            corner = lambda u, v: (px + c * u + s * v, pz - s * u + c * v)
            hw, hd = w / 2 + 0.8, d / 2 + 0.8
            hedge(wedge, rng, corner(-hw, -hd), corner(hw, -hd))
            hedge(wedge, rng, corner(-hw, -hd), corner(-hw, hd))
            placed += 1
    for hx, hz, _ in HAMLETS:  # every hamlet is reached by a way
        if math.hypot(hx, hz) < 120:
            points = [p for r in ROADS for p in r]
            ex, ez = min(points, key=lambda e: math.dist(e, (hx, hz)))
            ribbon(wedge, [(hx, hz), ((hx + ex) / 2 + 3, (hz + ez) / 2 - 3), (ex, ez)], 1.3, linear("#c9a878"))
    for road in ROADS:
        ribbon(wedge, road, 1.7, linear("#cfae7e"), 0.09)
    return taken


def horizon():
    """Sixteen wedges (half as much drawn past the edges of the view) of rolling country: terrain, fields, woods, hamlets."""
    rng = random.Random(19)
    wedges = [Mesh() for _ in range(16)]

    def wedge(x, z):
        return wedges[int((math.atan2(z, x) + math.pi) / math.tau * 16) % 16]

    n = int(2 * WORLD / SECTOR)
    for i in range(n):
        for j in range(n):
            x0, z0 = -WORLD + i * SECTOR, -WORLD + j * SECTOR
            if -HALF <= x0 < HALF and -HALF <= z0 < HALF:
                continue
            cx, cz = x0 + SECTOR / 2, z0 + SECTOR / 2
            terrain_tile(wedge(cx, cz), x0, z0, SECTOR, far_cell(x0, z0), 1.2)
    busy = []
    for hx, hz, count in HAMLETS:
        for _ in range(count):
            x, z = hx + rng.uniform(-9, 9), hz + rng.uniform(-9, 9)
            if stream_distance(x, z) > 4 and road_distance(x, z) > 3 and all(math.dist((x, z), b) > 6 for b in busy):
                busy.append((x, z))
                far_house(wedge(x, z), rng, x, z, rng.uniform(0, math.tau))
                for _ in range(3):
                    far_tree(wedge(x, z), rng, x + rng.uniform(-5, 5), z + rng.uniform(4, 7), rng.uniform(0.7, 1.1))
    for x, z, yaw in ((-52, -40, 0.7), (78, -46, -0.9), (-18, 118, math.pi)):
        windmill(wedge(x, z), x, z, yaw)

    taken = ring(wedge, rng, busy)

    def clear(x, z):
        if any(math.hypot(x - a, z - b) < q + 1 for a, b, q in taken):
            return False
        return (stream_distance(x, z) > 1.5 and road_distance(x, z) > 2.2 and math.hypot(x, z) > 25
                and all(math.dist((x, z), b) > 4.5 for b in busy))

    # woods: clumps, denser towards the crests
    for _ in range(125):
        r = 30 + 190 * rng.random() ** 1.3
        a = rng.uniform(0, math.tau)
        cx, cz = r * math.cos(a), r * math.sin(a)
        pine = rng.random() < 0.25
        for _ in range(rng.randrange(3, 11 if r < 120 else 16)):
            x, z = cx + rng.gauss(0, 4), cz + rng.gauss(0, 4)
            if clear(x, z):
                far_tree(wedge(x, z), rng, x, z, rng.uniform(0.75, 1.35), pine)
    # trees along the stream and the roads
    for x in np.arange(SPRING - 6, WORLD - 5, 3.4):
        for side in (-1, 1):
            z = float(stream_z(x)) + side * (float(stream_w(x)) + rng.uniform(1.0, 3.5))
            if rng.random() < 0.6 and abs(x) > 30:
                far_tree(wedge(x, z), rng, float(x), z, rng.uniform(0.6, 1.0))
    # the spring: rocks the water comes out of
    for _ in range(26):
        x, z = SPRING - rng.uniform(-1.5, 5), float(stream_z(SPRING)) + rng.uniform(-6, 6)
        size = (rng.uniform(1, 2.6), rng.uniform(0.8, 3.2), rng.uniform(1, 2.6))
        FAR_SOLIDS.append([x, z, 0.9 * min(size[0], size[2])])
        flora.rock(wedge(x, z), rng, (x, land(x, z), z), size, moss=0.6)
    # hay bales and field fences nearer by
    for _ in range(90):
        x, z = rng.uniform(-60, 60), rng.uniform(-60, 60)
        if clear(x, z) and max(abs(x), abs(z)) > 33:
            y = land(x, z)
            wedge(x, z).tube([(x - 0.4, y + 0.4, z), (x + 0.4, y + 0.4, z)], 0.42, FLAT, linear("#e0bf6c"), 8)
            for s in (-0.4, 0.4):
                wedge(x, z).lathe([(0.001, 0), (0.42, 0.001)], (x + s, y + 0.4, z), FLAT, linear("#cfa95a"), 8,
                                  rot=np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]]))
    for road in ROADS:
        for a, b in zip(road, road[1:]):
            length = math.dist(a, b)
            ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            for t in np.arange(0, length, 2.2):
                x, z = a[0] + ux * t - uz * 1.9, a[1] + uz * t + ux * 1.9
                if 28 < math.hypot(x, z) < 110 and stream_distance(x, z) > 1:
                    y = land(x, z)
                    wedge(x, z).box((0.12, 0.7, 0.12), (x, y + 0.3, z), PLANK, linear("#b59a7a"), skip=("-y",))
    return wedges


# ---- modules ------------------------------------------------------------------

def take_inside(mesh, hx, hz, top, bottom=-math.inf):
    """Removes from `mesh` the triangles that stand inside the room, and returns
    them: fake rooms behind the windows, walls of a wing crossing the hall.
    Only between `bottom` and `top`: a jettied upper room is wider than the
    walls under it, and must not reach down to them."""
    taken, kept = Mesh(), []
    for part in mesh.parts:
        v = part[0][part[6]]  # any corner clearly past the inner faces, or wholly on them
        c = v.mean(axis=1)
        deep = (np.abs(v[..., 0]) < hx - 0.008) & (np.abs(v[..., 2]) < hz - 0.008) & (v[..., 1] < top) & (v[..., 1] > bottom)
        inside = deep.any(axis=1) | ((np.abs(c[:, 0]) < hx) & (np.abs(c[:, 2]) < hz) & (c[:, 1] < top) & (c[:, 1] > bottom))
        for mask, out in ((inside, taken.parts), (~inside, kept)):
            if mask.any():
                used, remap = np.unique(part[6][mask], return_inverse=True)
                out.append(tuple(a[used] for a in part[:6]) + (remap.reshape(-1, 3),))
    mesh.parts = kept
    return taken


FURNISHED = {}


def outside_taken(name, tris):
    """How many of `tris` (n,3,3, house frame: what leaves when the room takes
    over) lie wholly on or beyond an outer wall. Any of them is a piece of the
    facade that vanishes as one walks up. One pass, O(n)."""
    first = SPECS[name]["volumes"][0]
    x, z, w, d, eave = houses.footprints(SPECS[name])[0]
    g = first.get("ground", houses.GROUND)
    jetty = first.get("jetty", 0.14) if first.get("floors", 2) > 1 else 0.0
    # above the string course the facade is the upper storey's, further out
    grow = np.where(tris[..., 1].mean(axis=1) > g + 0.1, jetty, 0.0)[:, None]
    out = np.maximum(np.abs(tris[..., 0] - x) - w / 2, np.abs(tris[..., 2] - z) - d / 2) - grow
    return int(((out > -0.005).all(axis=1) & (tris[..., 1].max(axis=1) < eave)).sum())


def furnished(name):
    """A house one can enter: its levels without what stood inside, that
    content apart (`backs`), and the room."""
    if name not in FURNISHED:
        spec = SPECS[name]
        count = sum(p[0] == name for p in PLACES)
        x, z, w, d, _ = houses.footprints(spec)[0]
        hx, hz = w / 2 - interiors.WALL, d / 2 - interiors.WALL
        top = spec["volumes"][0].get("ground", houses.GROUND) + 0.03
        spec.pop("flight", None), spec.pop("stair", None)
        door = houses.build(spec, 0).door
        faults, best = "no stair fits", None
        def stairs():
            if name not in upstairs.PLANS:
                yield None
                return
            for wide in upstairs.WIDTHS[-1:] if name in upstairs.NARROW else upstairs.WIDTHS:
                upstairs.widen(wide)
                yield from upstairs.candidates(name, door, hx, hz, top)

        def cost(said):
            """Pieces left without a place, a dweller or a bed counting for more."""
            return sum({"mimo": 5, "bed": 3, "hearth": 3}.get(w, 1) for line in said.splitlines()
                       if "no room for" in line for w in line.split("no room for ")[1].split(", "))

        for got in stairs():
            # the door decides the stair, the stair decides the windows; the walk decides.
            # Among the stairs the hero passes, the one that leaves most furniture.
            if got and best and got["width"] < kit.HERO_W:
                break
            if got:
                spec["flight"], spec["stair"] = got, got["taken"]
            near = houses.build(spec, 0)
            with contextlib.redirect_stdout(io.StringIO()) as said:
                own = [interiors.build(name, spec, near, k) for k in range(count)]
            FURNISHED[name] = {"levels": (near, None), "rooms": own}
            faults = [f for e in rooms([], only=name) for f in floors.walk(e)] if got else []
            del FURNISHED[name]
            if not faults and (best is None or cost(said.getvalue()) < best[0]):
                best = cost(said.getvalue()), got, near, own, said.getvalue()
                if not best[0]:
                    break
        if best is None:
            raise ValueError("%s: no stair can be walked (%s)" % (name, faults))
        _, got, near, own, said = best
        if got:
            upstairs.widen(got["width"])
            spec["flight"], spec["stair"] = got, got["taken"]
            print(f"stair {name}: {got['width']:.2f} m")
        print(said, end="")
        meshlib.SMOOTH = False
        far = houses.build(spec, 1)
        meshlib.SMOOTH = True
        room = own[0]
        if name == "h_mill" and abs(room.off[2] - interiors.SHIFT_Z) > 1e-3:
            raise ValueError("the mill stair moved: interiors.SHIFT_Z and SPIN_PIVOT no longer fit")
        backs = Piece()
        for kind in ("o", "f"):
            taken = take_inside(getattr(near, kind), room.hx, room.hz, room.height - 0.02)
            if room.upper and room.stair["kind"] != "loft":
                j = spec["volumes"][0].get("jetty", 0.14)
                taken.parts += take_inside(getattr(near, kind), room.hx + j, room.hz + j,
                                           room.upper["eave"], top + 0.07).parts
            setattr(backs, kind, taken)
        bare = sum(outside_taken(name, p[0][p[6]]) for m in (backs.o, backs.f) for p in m.parts)
        if bare:
            raise ValueError("%s: %d triangles of the facade leave with the fake rooms" % (name, bare))
        FURNISHED[name] = {"levels": (near, far), "backs": backs, "rooms": own}
    return FURNISHED[name]


def _furnish(name):
    """furnished() of one house in a worker: what it changed and what it said."""
    with contextlib.redirect_stdout(io.StringIO()) as said:
        done = furnished(name)
    chosen = {k: SPECS[name][k] for k in ("flight", "stair") if k in SPECS[name]}
    return chosen, done, said.getvalue()


def modules():
    """name -> (builder(lod) -> Piece, has a far level, casts shadows, sight, lod distance, clustered)"""
    def single(f):
        def build(lod):
            p = Piece()
            f(p, lod)
            return p
        return build

    out = {}

    def add(name, build, far=True, shadow=True, sight=0, near=9.0, cluster=True):
        out[name] = (build, far, shadow, sight, near, cluster)

    enter = [name for name in SPECS if name in interiors.NAMES]
    for name, (chosen, done, said) in zip(enter, parallel(_furnish, enter)):
        SPECS[name].pop("flight", None), SPECS[name].pop("stair", None)
        SPECS[name].update(chosen)  # the stair chosen for it
        FURNISHED[name] = done
        print(said, end="")

    for name, spec in SPECS.items():
        if name not in interiors.NAMES:
            add(name, lambda lod, s=spec: houses.build(s, lod), near=6.0)
            continue
        near, far = furnished(name)["levels"]
        add(name, lambda lod, a=(near, far): a[lod], near=6.0)
        add("door_" + name, lambda lod, a=(near, far): a[lod].leaf, near=6.0)
        add("backs_" + name, lambda lod, b=furnished(name)["backs"]: b, far=False, shadow=False, near=6.0)
    add("mill_wheel", houses.mill_wheel, cluster=False, shadow=False, near=14.0)
    for name, seed, colours, kind in (("stall_fruit", 2, ("#e8705f", "#fbf0dc"), "fruit"),
                                      ("stall_veg", 6, ("#7ba85a", "#f4e6b8"), "veg"),
                                      ("stall_potion", 8, ("#8a78b8", "#f0dff0"), "potion")):

        add(name, lambda lod, a=(seed, colours, kind): kit.stall(*a, lod=lod), sight=45)
    add("lamp", lambda lod: kit.lamp_post(random.Random(3), lod), shadow=False, sight=45)
    add("well", lambda lod: kit.well(5, lod=lod), sight=45)
    add("bench", single(lambda p, lod: kit.bench(p, random.Random(1), (0, 0, 0), 0, lod)), shadow=False, sight=32)
    add("tea", single(lambda p, lod: kit.tea_table(p, random.Random(2), (0, 0, 0), lod)), shadow=False, sight=32)
    for name, seed in (("clutter_a", 21), ("clutter_b", 37)):
        add(name, single(lambda p, lod, s=seed: kit.clutter(p, random.Random(s), (0, 0, 0), 0, lod)), shadow=False, sight=36)

    def pots(seed):
        def f(p, lod):
            rng = random.Random(seed)
            for k in range(3):
                kit.pot(p, rng, (rng.uniform(-0.28, 0.28), 0, rng.uniform(-0.1, 0.1) + k * 0.06), rng.uniform(0.75, 1.35), lod)
        return single(f)

    add("pots_a", pots(1), shadow=False, sight=30)
    add("pots_b", pots(7), shadow=False, sight=30)

    def fence(p, lod):
        rng = random.Random(4)
        kit.fence(p, rng, (-0.75, 0, 0), (0.75, 0, 0), lod)
        for _ in range(3 if lod == 0 else 1):
            x = rng.uniform(-0.6, 0.6)
            flora.flower_patch(p.f, rng, (x, 0.0, rng.uniform(0.06, 0.14)), 0.12, 4 if lod == 0 else 1, rng.uniform(0.2, 0.42))
            flora.blades(p.f, rng, (x + 0.2, 0, -0.05), 14 if lod == 0 else 5, 0.2, 0.12)

    add("fence", single(fence), shadow=False, sight=38)

    # trees
    def tree(seed, h, r, colours, blossom=None, fruit=None, lanterns=False):
        def f(p, lod):
            rng = random.Random(seed)
            crown = flora.tree(p, rng, (0, 0, 0), h, r, lod, colours, blossom, fruit)
            if lanterns:
                for k in range(6):
                    a = k * math.tau / 6 + 0.3
                    q = crown + [math.cos(a) * r * 0.82, -r * 0.4, math.sin(a) * r * 0.82]
                    drop = 0.12 + 0.1 * (k % 3)
                    kit.paper_lantern(p, q - [0, drop + 0.09, 0], ["#ffd98a", "#ff9e7a", "#ffc3d0"][k % 3], 0.08,
                                      light=k % 2 == 0, lod=lod)
                    p.o.tube([crown + (q - crown) * 0.2 + [0, 0.5, 0], q + [0, 0.05, 0], q - [0, drop, 0]], 0.005, FLAT, linear("#6b5a4a"), 3)
        return single(f)

    add("tree_square", tree(31, 5.0, 2.35, ["#8fb955", "#a6c862", "#78a552"], None, None, True), near=13.0)
    add("tree_blossom", tree(32, 3.4, 1.35, ["#8fb35c"], "#f7b9cd"), near=11.0)
    add("tree_green", tree(33, 4.0, 1.6, ["#5c8a4e", "#6f9d4c", "#85ad55"]), near=11.0)
    add("tree_apple", tree(34, 3.0, 1.25, ["#7aa449", "#93b554"], None, "#e2574c"), near=11.0)
    add("bush_a", single(lambda p, lod: kit.bush(p, random.Random(12), (0, 0, 0), 0.75, lod)), shadow=False)
    add("bush_b", single(lambda p, lod: kit.bush(p, random.Random(13), (0, 0, 0), 0.65, lod, True)), shadow=False)

    # ground plants and stones: instanced, never merged
    def plant(name, f, sight, shadow=False, near=8.0):
        # one instanced level near; the showy ones also go, simplified, in the far clusters
        add(name, single(f), far=True, shadow=shadow, sight=min(sight, 14), near=60.0,
            cluster=name in ("reeds", "vegetables"))

    def tuft(seed, height_, count):
        def f(p, lod):
            rng = random.Random(seed)
            flora.blades(p.f, rng, (0, 0, 0), count if lod == 0 else count // 3, height_, 0.15,
                         width=0.022 if lod == 0 else 0.045)
        return f

    plant("tuft_a", tuft(1, 0.2, 30), 20, near=7.0)
    plant("tuft_b", tuft(2, 0.34, 24), 24, near=7.0)
    plant("flowers_a", lambda p, lod: flora.flower_patch(p.f, random.Random(3), (0, 0, 0), 0.2, 7 if lod == 0 else 2, 0.22,
                                                          "#fff0dc"), 20, near=7.0)
    plant("flowers_b", lambda p, lod: flora.flower_patch(p.f, random.Random(4), (0, 0, 0), 0.18, 6 if lod == 0 else 2, 0.36,
                                                          "#f29ab5"), 24, near=7.0)
    plant("flowers_c", lambda p, lod: flora.flower_patch(p.f, random.Random(6), (0, 0, 0), 0.16, 5 if lod == 0 else 2, 0.5,
                                                          "#b9a2ec"), 24, near=7.0)
    plant("fern", lambda p, lod: flora.fern(p.f, random.Random(5), (0, 0, 0), 0.42, 7 if lod == 0 else 4), 22)
    plant("leaves", lambda p, lod: flora.broad_leaves(p.f, random.Random(8), (0, 0.02, 0), 0.24, 9 if lod == 0 else 4), 20)
    plant("reeds", lambda p, lod: flora.reeds(p.f, random.Random(9), (0, -0.06, 0)), 30, near=10.0)
    plant("lily", lambda p, lod: flora.lily(p.f, random.Random(10), (0, 0, 0), 0.14), 24)

    def shroom(p, lod):
        rng = random.Random(9)
        for x, z, s in ((0, 0, 1.3), (0.17, 0.06, 0.8), (-0.1, 0.14, 0.6)):
            kit.mushroom(p, rng, (x, 0, z), s, lod)

    plant("shroom", shroom, 16)

    def cabbage(p, lod):
        rng = random.Random(14)
        for i in range(4):
            x = -0.45 + i * 0.3
            flora.broad_leaves(p.f, rng, (x, 0.03, 0), 0.15, 9 if lod == 0 else 4, ["#8fbf78", "#a9cf8a"])
            p.o.ball((x, 0.06, 0), (0.06, 0.055, 0.06), FLAT, linear("#b7d48f"), 4, 7)
        p.o.box((1.3, 0.05, 0.3), (0, 0.0, 0), SOIL, linear("#8a6a4c"), 0.02)

    plant("vegetables", cabbage, 26)

    # animals and traces of life
    def prop(name, f, sight, shadow=False, cluster=True):
        add(name, single(f), shadow=shadow, sight=sight, near=8.0, cluster=cluster)

    prop("wheelbarrow", lambda p, lod: folk.wheelbarrow(p, random.Random(2), lod), 32)
    prop("woodpile", lambda p, lod: folk.woodpile(p, random.Random(3), lod), 32)
    prop("picnic", lambda p, lod: folk.picnic(p, random.Random(4), lod), 30, cluster=False)
    prop("beehive", lambda p, lod: folk.beehive(p, random.Random(5), lod), 30)
    prop("mailbox", lambda p, lod: folk.mailbox(p, random.Random(6), lod), 30)
    prop("chalk", lambda p, lod: folk.chalk(p, random.Random(7), lod), 20, cluster=False)
    prop("scarecrow", lambda p, lod: folk.scarecrow(p, random.Random(8), lod), 40)
    for name, seed in (("workshop", 11), ("washing", 12), ("garden_tools", 13), ("baskets", 14)):
        prop(name, lambda p, lod, f=getattr(folk, name), s=seed: f(p, random.Random(s), lod), 30)
    prop("pebbles", lambda p, lod: folk.pebbles(p, random.Random(15), lod), 13, cluster=False)
    for name, args in folk.MIMOS.items():
        add(name, lambda lod, a=args: folk.mimo(*a, lod=lod), far=False, shadow=False, sight=30, cluster=False)
    prop("duck", lambda p, lod: folk.duck(p, random.Random(1)), 28, cluster=False)
    prop("duckling", lambda p, lod: folk.duck(p, random.Random(2), "#ffe58a"), 24, cluster=False)
    prop("hen", lambda p, lod: folk.hen(p, random.Random(3)), 24, cluster=False)
    prop("sheep", lambda p, lod: folk.sheep(p, random.Random(4), lod), 60, cluster=False)
    prop("snail", lambda p, lod: folk.snail(p, random.Random(5)), 10, cluster=False)
    return out


def dress_house(name, x, y, z, yaw):
    """[[model, x, y, z, yaw, scale]] against the walls of one house, from a generator of its own."""
    rng = random.Random("house %s %.3f %.3f" % (name, x, z))
    items = []

    def put(model, q, turn, scale=1.0):
        px, pz = x + q[0], z + q[2]
        items.append([model, px, y if y else float(height(px, pz)), pz, turn, scale])

    def clear(q, margin, water=None):
        return not inside_house(x + q[0], z + q[2], margin) and \
            (water is None or stream_distance(x + q[0], z + q[2]) > water)

    boxes = houses.footprints(SPECS[name])
    r = rot_y(yaw)
    _, _, w, d, _ = boxes[0]
    side = rng.choice([-1, 1])
    q = r @ [side * (w / 2 + 0.36), 0, d / 2 - rng.uniform(0.5, 1.0)]
    if clear(q, 0.1, 0.6):
        put(rng.choice(["clutter_a", "clutter_b"]), q, yaw + side * math.pi / 2, 0.9)
    for s in (-1, 1):
        q = r @ [s * (w / 2 - 0.15), 0, d / 2 + 0.34]
        if rng.random() < 0.6 and clear(q, 0.05):
            put(rng.choice(["pots_a", "pots_b"]), q, yaw, rng.uniform(0.8, 1.05))
    # a belt of plants hugs every wall
    for cx, cz, bw, bd, _ in boxes:
        for side_yaw in (0, math.pi / 2, math.pi, -math.pi / 2):
            length, depth = (bw, bd) if side_yaw in (0, math.pi) else (bd, bw)
            t = -length / 2
            while t < length / 2:
                t += rng.uniform(0.18, 0.42)
                q = r @ (np.array([cx, 0, cz]) + rot_y(side_yaw) @ [t, 0, depth / 2 + rng.uniform(0.1, 0.24)])
                door = any(math.dist((x + q[0], z + q[2]), dd) < 0.75 for dd in DOORS)
                if door or not clear(q, 0.04) or stream_distance(x + q[0], z + q[2]) < 0.1:
                    continue
                kind = rng.choices(["tuft_a", "tuft_b", "flowers_a", "flowers_b", "flowers_c", "fern", "leaves", "shroom"],
                                   [30, 16, 10, 10, 8, 10, 12, 2])[0]
                put(kind, q, rng.uniform(0, 6.3), rng.uniform(0.6, 1.15))
    q = r @ [-side * (w / 2 + 0.5), 0, -d / 2 + 0.3]
    if clear(q, 0.2, 0.5):
        put(rng.choice(["bush_a", "bush_b"]), q, rng.uniform(0, 6.3), rng.uniform(0.8, 1.25))
    # a corner with a story, against a side wall
    for turn in (side, -side):
        q = r @ [turn * (w / 2 + 0.3), 0, d / 2 - 0.55]
        if clear(q, 0.12, 0.6):
            put(rng.choice(["workshop", "washing", "garden_tools", "baskets"]), q, yaw + turn * math.pi / 2)
            break
    return items


def scatter():
    """Instances of every module: name -> [x, y, z, yaw, scale]."""
    planting = json.loads(PLANTING.read_text())
    out = {}

    def put(name, x, z, yaw=0.0, scale=1.0, y=None):
        if name.split("_")[0] in ("tuft", "flowers", "fern", "leaves", "shroom", "bush", "pebbles") and \
                indoors(x, z, 0.3 * scale + (0.4 if name.startswith("bush") else 0.0)):
            return
        y = float(height(x, z)) if y is None else y
        out.setdefault(name, []).append([round(float(v), 3) for v in (x, y, z, yaw, scale)])

    for name, x, y, z, yaw in PLACES:
        put(name, x, z, yaw, 1.0, y)
        if name in interiors.NAMES:
            hx, hz, face = furnished(name)["levels"][0].hinge
            q = rot_y(yaw) @ [hx, 0, hz]
            put("door_" + name, x + q[0], z + q[2], yaw + face, 1.0, y)
            put("backs_" + name, x, z, yaw, 1.0, y)
    # on the axle of the gearing inside, so that the two shafts are one
    _, mx, my, mz, myaw = next(p for p in PLACES if p[0] == "h_mill")
    q = rot_y(myaw) @ [interiors.PIT[0], 0, interiors.WHEEL_Z]
    put("mill_wheel", mx + q[0], mz + q[2], myaw, 1.0, my + interiors.PIT[1])
    put("stall_fruit", 5.7, -4.6, W, y=0)
    put("stall_veg", 6.1, -1.9, W + 0.15, y=0)
    put("stall_potion", 4.9, 1.7, W - 0.45, y=0)
    put("well", -4.4, 1.0, y=0)
    put("tree_square", *TREE, y=0)
    for a in (0.35, 1.75, 4.6):
        put("bench", TREE[0] + math.sin(a) * 1.85, TREE[1] + math.cos(a) * 1.85, a, y=0)
    put("bench", -1.95, 7.25, E, y=0)
    put("tea", -3.2, -11.0, y=TERRACE_H)
    put("tea", 4.2, -10.8, y=TERRACE_H)
    put("tea", -2.35, 2.1, y=0)
    put("bench", 8.7, -11.0, W, y=TERRACE_H)
    for x, z, yaw, y in ((-1.85, 16.9, 0.0, 0), (1.85, 12.1, N, 0), (-1.85, 3.2, 0.0, 0), (-5.9, -3.7, W, 0),
                         (4.1, -6.4, N, 0), (-10.8, 0.25, E, 0), (-5.0, -10.0, 0.0, TERRACE_H),
                         (5.2, -10.0, N, TERRACE_H)):
        put("lamp", x, z, yaw, 1.0, y)

    # what stands against each house's walls: kept for the houses planting.json knows, drawn for a new one
    kept = {tuple(h["house"]): h["items"] for h in planting["houses"]}
    new = []
    for house in PLACES:
        name, x, y, z, yaw = house
        items = kept.get((name, *(round(float(v), 3) for v in (x, y, z, yaw))))
        if items is None:
            new.append(house)
            items = dress_house(*house)
        for model, px, py, pz, turn, scale in items:
            put(model, px, pz, turn, scale, py)

    put("baskets", 6.5, -3.0, W, 1.0, 0.0)
    put("baskets", 4.95, -0.2, W, 0.9, 0.0)
    # plants, pebbles, woods and animals: frozen as they were in 0.13.0, so that no house moves them.
    # Only the walls of a house added since take some away.
    added = house_boxes(new)
    for model, spots in planting["ground"].items():
        for px, py, pz, turn, scale in spots:
            if not inside_house(px, pz, 0.04, added):
                put(model, px, pz, turn, scale, py)

    # kitchen garden by the barn, orchard and hives by the mill
    for j in range(5):
        for i in range(3):
            put("vegetables", 6.9 + i * 1.45, 16.6 + j * 0.75, 0.0, 1.0)
    # in the middle row: in the last one it stood in the lane along the barn,
    # where the camera cannot swing round it
    put("scarecrow", 8.35, 18.4, -0.9)
    put("wheelbarrow", 5.6, 15.9, 0.8)
    put("wheelbarrow", -9.9, 14.2, -2.2, 0.95)
    put("woodpile", -10.9, 12.2, E)
    put("woodpile", 12.7, 12.3, 0.1)
    for x, z, yaw in ((1.95, 17.9, W), (-1.95, 12.2, E), (5.4, 3.4, W), (-6.6, 0.7, N)):
        put("mailbox", x, z, yaw)
    put("picnic", -9.2, 16.6, 0.4)

    def line(a, b):
        n = int(round(math.dist(a, b) / 1.5))
        yaw = math.atan2(-(b[1] - a[1]), b[0] - a[0])
        for i in range(n):
            t = (i + 0.5) / n
            put("fence", a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, yaw, math.dist(a, b) / n / 1.5)

    line((2.2, 7.3), (6.6, 7.3))
    line((-6.4, 7.3), (-2.2, 7.3))
    line((2.2, 11.4), (6.0, 11.4))
    line((-9.4, 11.5), (-4.6, 11.5))
    line((6.2, 16.0), (8.9, 16.0))
    line((2.35, 16.6), (2.35, 19.1))  # open before the door of the cottage
    line((2.35, 20.35), (2.35, 21.6))
    line((6.2, 20.6), (10.8, 20.6))
    line((6.2, 16.0), (6.2, 20.6))
    line((14.0, 18.6), (20.0, 18.6))
    line((14.0, 24.0), (20.0, 24.0))
    line((20.0, 18.6), (20.0, 24.0))
    line((-20.5, -3.9), (-17.9, -3.9))

    # No standing figures: the inhabitants are animated characters (docs/design/habitants.md).
    for x, z, yaw in ((-4.6, None, 1.2), (4.2, None, -1.7), (-15.6, None, 0.6)):
        zz = float(stream_z(x))
        put("duck", x, zz, yaw, 1.0, WATER_Y - 0.012)
        for k in range(3):
            put("duckling", x - math.sin(yaw) * (0.28 + k * 0.2), zz - math.cos(yaw) * (0.28 + k * 0.2) + 0.03 * (k % 2),
                yaw, 0.55, WATER_Y - 0.008)
    put("snail", -0.9, 18.3, 1.9, 1.3, 0.04)
    put("snail", -1.25, 8.0, 0.4, 1.0, float(height(-1.25, 8.0)))
    return out


# where the lines strung over the lanes end: on a pole, or on a house front when
# a pole would cross it (flush.py checks both)
POLES = [(5.3, 3.8, -7.0), (-6.3, 3.9, -4.0), (4.4, 3.5, 3.0), (-5.8, 3.4, 1.9), (2.4, 3.1, 17.75)]
HOOKS = {"bakery": (-1.95, 4.0, 13.75), "potion": (1.92, 3.9, 13.61), "tea": (-2.11, 3.1, 5.02),
         "flower": (2.1, 3.1, 4.58), "narrow": (-1.88, 3.0, 18.6)}
LAUNDRY = (((-10.5, 2.3, 8.0), (-14.6, 2.35, 7.7)), ((14.6, 2.1, 8.3), (17.6, 2.1, 9.9)))


def dressing():
    """Lines strung high over the lanes, cats, birds, butterflies."""
    rng = random.Random(8)
    p = Piece()

    def pole(x, y, z, base=None):
        base = float(height(x, z)) - 0.08 if base is None else base
        p.o.tube([(x, base, z), (x, y + 0.14, z)], 0.02, METAL, linear(kit.IRON), 10)
        p.o.tube([(x, base, z), (x, base + 0.22, z)], 0.038, METAL, linear(kit.IRON), 10)
        p.o.ball((x, y + 0.17, z), 0.032, METAL, linear(kit.IRON), 6, 10)

    for a, b in LAUNDRY:
        kit.laundry(p, rng, a, b)
        pole(*a)
        pole(*b)
    market, west, flowers, hall, gate = POLES
    # few garlands, high enough never to cross the view
    for a, b in ((HOOKS["bakery"], HOOKS["potion"]), (market, (-2.2, 4.6, -3.4)), (west, (-3.0, 4.6, -2.6))):
        kit.bunting(p, rng, a, b)
    top = (TREE[0], 3.55, TREE[1])
    for a, b in ((west, top), (market, top), (flowers, top), (hall, top), (HOOKS["tea"], HOOKS["flower"])):
        kit.lantern_string(p, rng, a, b)
    kit.bunting(p, rng, HOOKS["narrow"], gate)
    kit.bunting(p, rng, flowers, market)
    for end in POLES:
        pole(*end)
    for x, y, z, a, col in ((1.35, bridge_height(10.3) + 0.31, 10.3, 2.4, "#e89a52"), (-2.35, 0.34, 6.25, 0.7, "#8d8794"),
                            (-3.0, TERRACE_H + 0.5, -9.52, 1.5, "#f0d9b4"), (6.4, 0.5, 7.3, 1.4, "#5d5362")):
        kit.cat(p, rng, (x, y, z), a, col)
    for x, y, z, a in ((-1.35, bridge_height(8.6) + 0.31, 8.6, 0.4), (-3.96, 0.56, 1.44, 1.0), (2.6, 1.69, -9.52, 0.0),
                       (-4.4, 1.69, -9.52, 5.6), (1.1, 0.04, 0.2, 3.6), (1.5, 0.04, 0.55, 2.2), (0.75, 0.04, 0.7, 0.4),
                       (-0.9, 0.04, 15.8, 4.0), (-6.9, 0.47, 11.5, 2.0)):
        kit.bird(p, rng, (x, y, z), a, rng.choice(["#8fb6d6", "#f2b8a0", "#c9b6e4"]))
    # fallen petals under the blossom trees
    for cx, cz in ((-7.2, 13.0), (7.4, 12.2), (-7.0, 8.0)):
        n = 160
        g = np.random.default_rng(int(abs(cx * 10)))
        a, r = g.uniform(0, math.tau, n), np.sqrt(g.uniform(0, 1, n)) * 2.0
        base = np.stack([cx + np.cos(a) * r, np.full(n, 0.0), cz + np.sin(a) * r], 1)
        base[:, 1] = height(base[:, 0], base[:, 2]) + 0.02
        axis = np.stack([np.cos(a * 7), np.zeros(n), np.sin(a * 7)], 1)
        flora.leaves(p.f, base, axis, np.tile([0, 1, 0], (n, 1)), np.full(n, 0.05), np.full(n, 0.038),
                     np.tile(linear("#f6bfd0"), (n, 1)) * g.uniform(0.9, 1.15, (n, 1)), 0.0, 0.05)
    # signpost at the way in
    p.o.tube([(2.0, 0, 21.8), (2.0, 1.25, 21.8)], 0.05, PLANK, linear(kit.BEAM), 7)
    for y, yaw, col in ((1.12, 0.25, "#e2b987"), (0.9, -2.7, "#c9e0c4")):
        p.o.box((0.62, 0.16, 0.04), (2.0 + math.cos(yaw) * 0.25, y, 21.8 - math.sin(yaw) * 0.25), PLANK, linear(col),
                0.015, rot=yaw)
    kit.paper_lantern(p, (2.0, 1.4, 21.8), "#ffd98a", 0.11)
    return p


# ---- output -------------------------------------------------------------------

def sector_of(points):
    n = int(2 * HALF / SECTOR)
    return np.clip(np.floor((points + HALF) / SECTOR).astype(int), 0, n - 1)


def indoors(x, z, margin):
    """Inside (or within `margin` of) the walls of a house one can enter."""
    for name, px, _, pz, yaw in PLACES:
        if name not in interiors.NAMES:
            continue
        _, _, w, d, _ = houses.footprints(SPECS[name])[0]
        c, s = math.cos(yaw), math.sin(yaw)
        if abs(c * (x - px) - s * (z - pz)) < w / 2 - interiors.WALL + margin and \
                abs(s * (x - px) + c * (z - pz)) < d / 2 - interiors.WALL + margin:
            return True
    return False


def clear_floors(tiles):
    """Grass and moss of the ground never come up through a floor."""
    for piece in tiles.values():
        for i, part in enumerate(piece.f.parts):
            v = part[0][part[6]]
            keep = np.ones(len(part[6]), bool)
            for name, px, _, pz, yaw in PLACES:
                if name not in interiors.NAMES:
                    continue
                _, _, w, d, _ = houses.footprints(SPECS[name])[0]
                c, s = math.cos(yaw), math.sin(yaw)
                dx, dz = v[..., 0] - px, v[..., 2] - pz
                keep &= ~((np.abs(c * dx - s * dz) < w / 2 - 0.1) & (np.abs(s * dx + c * dz) < d / 2 - 0.1)
                          & (v[..., 1] < 1.0)).any(axis=1)
            if not keep.all():
                piece.f.parts[i] = part[:6] + (part[6][keep],)


def split(piece):
    """Cuts a unique piece into square sectors so each one can be culled."""
    out = {}
    for kind in ("o", "f"):
        a = getattr(piece, kind).arrays()
        if a is None:
            continue
        idx = a[6]
        keys = sector_of(a[0][idx].mean(axis=1)[:, [0, 2]])
        for key in sorted({(int(k[0]), int(k[1])) for k in np.unique(keys, axis=0)}):
            tris = idx[np.all(keys == key, axis=1)]
            m = getattr(out.setdefault(key, Piece()), kind)
            # one part per material: the colour of a level is matched per material
            layer = a[5][tris[:, 0], 0] if kind == "o" else np.zeros(len(tris))
            for value in np.unique(layer):
                used, remap = np.unique(tris[layer == value], return_inverse=True)
                m.parts.append(tuple(a[i][used] for i in range(6)) + (remap.reshape(-1, 3),))
    return out


def weld_positions(b):
    """A shadow caster is only drawn in depth: one vertex per position."""
    p, n, t, uv, c, uv2, idx = b
    _, first, inverse = np.unique(np.round(p * 500).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    idx = inverse.reshape(-1)[idx]
    idx = idx[(idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])]
    k = len(first)
    return (p[first], np.tile([0.0, 1.0, 0.0], (k, 1)), np.tile([1.0, 0.0, 0.0], (k, 1)), np.zeros((k, 2)),
            np.ones((k, 4)), np.zeros((k, 2)), idx)


def thin_ground(b, error, colour=simplify.COLOUR):
    """Thins the ground but not its stones: cook_village.py knows them by their
    11 or 13 vertices and varies them one by one."""
    tri = np.asarray(b[6]).reshape(-1, 3).astype(np.int64)
    part = np.arange(len(b[0]))
    for _ in range(8):
        np.minimum.at(part, tri.reshape(-1), np.repeat(part[tri].min(1), 3))
        part = part[part]
    size = np.bincount(part, minlength=len(part))[part]
    stone = np.isin(size, (11, 13))[tri[:, 0]]
    if stone.all() or not stone.any():
        return b if stone.all() else simplify.thin(b, error, colour)

    def only(mask):
        used, remap = np.unique(tri[mask], return_inverse=True)
        return tuple(x[used] for x in b[:6]) + (remap.reshape((-1,) + np.asarray(b[6]).shape[1:]),)

    rest, stones = simplify.thin(only(~stone), error, colour), only(stone)
    joined = tuple(np.concatenate([x, y]) for x, y in zip(rest[:6], stones[:6]))
    return joined + (np.concatenate([rest[6], stones[6] + len(rest[0])]).astype(np.asarray(b[6]).dtype),)


def lighten(name, b):
    """What no eye can reach goes, then what changes nothing one can see."""
    if name.startswith("shadow"):
        return simplify.thin(b, 0.04)
    if name.endswith("_f"):
        return coplanar.lift(b)  # leaves are cards: thinning could lose one
    if name.startswith("horizon"):
        return coplanar.clip(b)
    far = "_lod1" in name
    module = name.rsplit("_", 2)[0]
    turning = b[5][b[6][:, 0], 0] >= SPIN if name.endswith("_o") else np.zeros(len(b[6]), bool)
    whole = b  # turning triangles are never stripped, and they hide nothing
    if turning.any():
        b = (*b[:6], b[6][~turning])
    if name.endswith("_o") and not name.startswith(("ground", "backs_", "door_", "mill_wheel")):
        if name.startswith("in_"):
            lo, hi = b[0].min(0), b[0].max(0)
            xs, zs = (np.linspace(lo[a] + 0.33, hi[a] - 0.33, 4) for a in (0, 2))
            ys = [y for y in (0.3, 1.0, 1.5, 2.2, 2.9) if y < hi[1] - 0.05]
            b = hidden.strip(b, hidden.inside([(x, y, z) for x in xs for y in ys for z in zs]))
        elif len(b[6]) > 1500:
            views = hidden.outside(b[0])
            if module in interiors.NAMES:  # window frames and reveals are also seen from the room
                x, z, w, d, _ = houses.footprints(SPECS[module])[0]
                g = SPECS[module]["volumes"][0].get("ground", houses.GROUND)
                views = itertools.chain(views, hidden.inside(
                    [(x + i * (w / 2 - 0.35), y, z + j * (d / 2 - 0.35))
                     for i in (-1, 0, 1) for j in (-1, 0, 1) for y in (0.5, 1.3, g + 0.9)]))
            b = hidden.strip(b, views)
    if turning.any():  # put back with their own vertices: strip renumbers the others
        used, remap = np.unique(whole[6][turning], return_inverse=True)
        b = (*(np.concatenate([x, w[used]]) for x, w in zip(b[:6], whole[:6])),
             np.concatenate([b[6], (remap.reshape(-1, 3) + len(b[0])).astype(b[6].dtype)]))
    error = 0.015 if far else 0.005 if name.startswith("ground") else 0.002
    # far ground is flat: only the colour keeps a shaded corner from spreading over metres
    colour = 0.09 if far else simplify.COLOUR
    return coplanar.clip(thin_ground(b, error, colour) if name.startswith("ground") else simplify.thin(b, error))


JOBS = None  # while main() collects them: (info to fill, arguments) of every mesh to write


def save(name, mesh, occlusion, foliage=False, lamps=()):
    """What placement.json says of the mesh written, None if there is nothing to
    write. Inside main() the dict comes back empty and flush() fills it."""
    if JOBS is None:
        return write_mesh(name, mesh, occlusion, foliage, lamps)
    if not mesh.parts:
        return None
    frozen = Mesh()
    frozen.parts = list(mesh.parts)
    info = {}
    JOBS.append((info, (name, frozen, occlusion, foliage, lamps)))
    return info


BLIND = False  # a process found no OpenGL context: nothing was removed there


def flush():
    """Writes the collected meshes, the heaviest first."""
    global BLIND
    order = sorted(range(len(JOBS)), key=lambda i: -JOBS[i][1][1].triangles())
    for i, (info, blind) in zip(order, parallel(lambda i: (write_mesh(*JOBS[i][1]), hidden.blind()), order)):
        JOBS[i][0].update(info)
        BLIND |= blind


def write_mesh(name, mesh, occlusion, foliage, lamps):
    b = bake(mesh, occlusion, lamps, foliage)
    if b is None:
        return None
    if name.startswith("shadow"):
        b = weld_positions(b)
    b = lighten(name, b)
    write_glb(OUT / "mesh" / f"{name}.glb", b)
    p, idx = b[0], b[6]
    return {"file": f"mesh/{name}.glb", "triangles": len(idx), "vertices": len(p),
            "min": [round(float(v), 3) for v in p.min(0)], "max": [round(float(v), 3) for v in p.max(0)]}


def emit(name, level, piece, occlusion):
    parts = {}
    for kind, mesh, label in (("o", piece.o, "opaque"), ("f", piece.f, "foliage")):
        info = save(f"{name}_lod{level}_{kind}", mesh, occlusion, kind == "f")
        if info is not None:
            parts[label] = info
    return parts


def rooms(boxes, only=None):
    """`interiors` of placement.json. World coordinates, except the mesh, which
    is in the frame of its house (`transform`). `boxes` is the collision list."""
    out, first, seen = [], 0, {}
    places = PLACES if only is None else [p for p in PLACES if p[0] == only]
    for name, x, y, z, yaw in places:
        count = len(houses.footprints(SPECS[name]))
        mine, first = list(range(first, first + count)), first + count
        if name not in interiors.NAMES:
            continue
        k = seen.get(name, 0)
        seen[name] = k + 1
        room = furnished(name)["rooms"][k]
        label_ = "%s_%d" % (name, k) if k else name
        r, origin = rot_y(yaw), np.array([x, y, z])

        def world(px, py, pz):
            return [round(float(v), 3) for v in r @ [px, py, pz] + origin]

        def box(cx, cz, hx, hz):
            c = r @ [cx, 0, cz] + origin
            return [round(float(v), 3) for v in (c[0], c[2], hx, hz, yaw)]

        hx, hz, t = room.hx, room.hz, interiors.WALL
        dx, dz, dw, dh, face = room.door
        walls = []
        for side in range(4):  # +z, +x, -z, -x in the house frame
            angle = side * math.pi / 2
            half, depth = (hx, hz) if side % 2 == 0 else (hz, hx)
            turn = rot_y(angle)
            spans = [(-half - t, half + t)]
            if abs(math.remainder(face - angle, math.tau)) < 0.1:
                gap = float((rot_y(-angle) @ [dx, 0, dz])[0])
                spans = [(-half - t, gap - dw / 2), (gap + dw / 2, half + t)]
            for a, b in spans:
                if b - a > 0.05:
                    c = turn @ [(a + b) / 2, 0, depth + t / 2]
                    ex, ez = ((b - a) / 2, t / 2) if side % 2 == 0 else (t / 2, (b - a) / 2)
                    walls.append(box(c[0], c[2], ex, ez))
        for ox, oz, ow, od, _ in houses.footprints(SPECS[name])[1:]:  # the parts of a wing outside the hall
            x0, x1, z0, z1 = ox - ow / 2, ox + ow / 2, oz - od / 2, oz + od / 2
            if ox <= -hx:
                x1 = min(x1, -hx - t)
            elif ox >= hx:
                x0 = max(x0, hx + t)
            elif oz >= 0:
                z0 = max(z0, hz + t)
            else:
                z1 = min(z1, -hz - t)
            walls.append(box((x0 + x1) / 2, (z0 + z1) / 2, (x1 - x0) / 2, (z1 - z0) / 2))
        portals = [{"kind": "window", "center": world(px, py + h / 2, pz), "yaw": round(yaw + a, 4), "width": w,
                    "height": h} for px, pz, py, w, h, a in room.holes]
        portals.insert(0, {"kind": "door", "center": world(dx, dh / 2, dz), "yaw": round(yaw + face, 4), "width": dw,
                           "height": dh})
        mesh = {}
        occlusion = None if only else Occlusion([room.p.o], 4.0, 10.0)
        lamps = [(q, rad, pw) for q, rad, pw in room.p.lamps]
        for kind, part, label in (() if only else (("o", room.p.o, "opaque"), ("f", room.p.f, "foliage"))):
            info = save(f"in_{label_}_{kind}", part, occlusion, kind == "f", lamps)
            if info is not None:
                mesh[label] = info
        hinge = furnished(name)["levels"][0].hinge
        out.append({
            "name": label_, "house": {"module": name, "instance": k},
            "door": {"module": "door_" + name, "instance": k, "open_angle": 1.65, "hinge": world(hinge[0], 0, hinge[1]),
                     "closed_box": box(dx, dz, *((dw / 2, 0.05) if abs(math.sin(face)) < 0.5 else (0.05, dw / 2)))},
            "backs": {"module": "backs_" + name, "instance": k},
            "transform": [round(float(v), 4) for v in (x, y, z, yaw)], "mesh": mesh,
            "room": {"center": world(0, room.height / 2, 0), "yaw": round(yaw, 4),
                     "size": [round(2 * hx, 3), round(room.height, 3), round(2 * hz, 3)]},
            "floor_height": round(y + interiors.FLOOR, 3), "portals": portals,
            "load_distance": 14.0, "draw_distance": 6.0,
            "lights": [{"position": world(*q), "radius": rad, "power": pw} for q, rad, pw in room.p.lamps],
            "replaces_occluders": mine,
            "collision": {"replaces_boxes": mine, "boxes_x_z_hx_hz_yaw":
                          walls + [box(*b) for b in room.blocks]},
        })
        out[-1].update(levels=[floors.ground_level(out[-1])], stairs=[])
        up = room.upper
        if not up:
            continue

        def area(q):
            return box((q[0] + q[1]) / 2, (q[2] + q[3]) / 2, (q[1] - q[0]) / 2, (q[3] - q[2]) / 2)

        floor, ceil = round(y + up["floor"], 3), round(y + up["ceiling"], 3)
        volumes = [area(f) for f in up["floors"]]
        out[-1]["levels"].append({
            "index": 1, "floor_height": floor, "ceiling_height": ceil, "floors": volumes,
            "holes": [area(q) for q in up["holes"]], "walls": [area(q) for q in up["walls"]],
            "rails": [area(q) for q in up["rails"]],
            "rooms": [{"name": up["name"], "volume": [volumes[0][0], round((floor + ceil) / 2, 3), volumes[0][1],
                                                      volumes[0][2], round((ceil - floor) / 2, 3), volumes[0][3],
                                                      volumes[0][4]]}]})
        if "reach" in up:
            out[-1]["levels"][-1]["blocked_to"] = round(y + up["reach"], 3)
        flight = room.stair
        stair = {"from": 0, "to": 1, "flights": [{"a": world(*a), "b": world(*b), "width": flight["width"]}
                                                 for a, b in flight["flights"]]}
        if flight["landing"]:
            stair["landings"] = [{"rect": area(flight["landing"][0]), "height": round(y + flight["landing"][1], 3)}]
        out[-1]["stairs"] = [stair]
        if up["name"] != "loft":
            out[-1]["portals"] += [{"kind": "window", "center": world(px, py + h / 2, pz), "yaw": round(yaw + a, 4),
                                    "width": w, "height": h} for px, pz, py, w, h, a in room.upper_holes]
    return out


def water():
    """The stream from the spring to the horizon, v = across."""
    m = Mesh()
    x = SPRING - 3.0
    col = linear("#3f9fa8")
    while x < WORLD:
        step = 0.6 if abs(x) < HALF else 2.0
        xb = min(x + step, WORLD)
        za, zb = float(stream_z(x)), float(stream_z(xb))
        wa, wb = float(stream_w(x)) + 0.12, float(stream_w(xb)) + 0.12
        m.quad((x, WATER_Y, za + wa), (xb, WATER_Y, zb + wb), (xb, WATER_Y, zb - wb), (x, WATER_Y, za - wa), FLAT, col,
               normal=(0, 1, 0), uv=(x / 2, 0, xb / 2, 1))
        x = xb
    return m


# (radius, power) as the modules declare them -> kind of source, default colour
LIGHT_KINDS = {(3.8, 1.2): ("street_lamp", "#ffc979"), (3.4, 1.15): ("lantern", "#ffd08a"),
               (2.2, 0.55): ("paper_lantern", "#ffb98a"), (1.3, 0.5): ("sign_lamp", "#ffd9a0"),
               (1.7, 0.45): ("window", "#ffc873"), (1.6, 0.4): ("window", "#ffc873")}


def light_source(piece, q, rad, pw, world, scale, module, index):
    """One entry of `light_sources`: the colour is that of the glowing glass
    next to the light, when there is one."""
    kind, colour = LIGHT_KINDS.get((round(rad, 2), round(pw, 2)), ("other", "#ffc873"))
    rgb = linear(colour)
    if kind != "window":
        glow = [p[4][np.linalg.norm(p[0] - np.asarray(q), axis=1) < 0.2, :3] for p in piece.o.parts
                if p[5][0, 0] == GLOW]
        glow = np.concatenate(glow) if glow else np.empty((0, 3))
        if len(glow):
            rgb = glow.mean(axis=0)
    return {"position": [round(float(v), 3) for v in world], "color": [round(float(v), 4) for v in rgb],
            "intensity": pw, "range": round(float(rad * scale), 3), "type": kind, "module": module, "instance": index}


def light_map(lamps):
    """Lamp light seen from above, two height bands: red near the ground,
    green around the upper floors. Added to the emission at dusk."""
    n = 320
    xs = (np.arange(n) + 0.5) / n * 2 * HALF - HALF
    gx, gz = np.meshgrid(xs, xs)
    image = np.zeros((n, n, 3))
    for band, height_ in enumerate((0.3, 2.3)):
        for pos, radius, power in lamps:
            d2 = (gx - pos[0]) ** 2 + (gz - pos[2]) ** 2 + (height_ - pos[1]) ** 2 * 0.7
            # street lamps and lanterns make pools; windows only warm their sill
            weight = 1.5 if radius > 3.0 else 0.45
            image[:, :, band] += np.clip(1 - np.sqrt(d2) / (radius * 1.15), 0, 1) ** 2 * power * weight
    image = 1 - np.exp(-image * 1.3)
    (OUT / "textures").mkdir(parents=True, exist_ok=True)
    Image.fromarray((image * 255).astype(np.uint8)).save(OUT / "textures" / "lightmap.png")


def main():
    global JOBS, BLIND
    start = time.time()
    source = globals().get("SOURCE") or pathlib.Path(__file__).read_text()
    gl = stamp.opengl()
    env = stamp.environment(gl)
    before = stamp.files(ROOT)
    digest = stamp.fingerprint(ROOT, source, env, before)
    if not os.environ.get("VILLAGE_NOCACHE") and stamp.fresh(OUT, digest):
        print("village unchanged (%s): files verified, nothing rebuilt, %.0f s" % (digest[:12], time.time() - start))
        return
    stamp.forget(OUT)  # an interrupted build leaves no stamp
    JOBS, BLIND = [], False
    hidden.required = gl != "none"  # a process that loses OpenGL fails the build
    last = [time.time()]

    def lap(name):
        """Where the time goes, stage by stage."""
        now = time.time()
        print("  %-10s %6.1f s" % (name, now - last[0]))
        last[0] = now
    shutil.rmtree(OUT / "mesh", ignore_errors=True)
    (OUT / "mesh").mkdir(parents=True)
    mods = modules()
    lap("interiors")
    instances = scatter()
    missing = set(instances) - set(mods)
    assert not missing, missing
    def level(name, spec, lod):
        meshlib.SMOOTH = not lod and name != "sheep"  # wool is many bumps already
        piece = spec[0](lod)
        meshlib.SMOOTH = True
        return piece

    built = {name: [level(name, spec, 0), level(name, spec, 1) if spec[1] else None]
             for name, spec in mods.items() if name in instances}

    for name, levels in built.items():
        if name.startswith("h_") or name == "tower":
            weather.apply(levels[0])
    lap("levels")
    # Occlusion goes into the colours now, so that a far level and a cluster show
    # what the near level shows.
    layers = lodcolour.layer_colours(OUT / "textures" / "albedo.png")
    def colour(name):
        levels = built[name]
        for kind in ("o", "f"):
            pieces = [piece for piece in levels if piece is not None]
            meshes = [getattr(piece, kind) for piece in pieces]
            for piece, mesh in zip(pieces, meshes):
                occ = Occlusion([piece.o], 4.0, 10.0)
                mesh.parts = [lodcolour.shade(part, occ, kind == "f") for part in mesh.parts]
            if len(meshes) == 2:
                lodcolour.match(meshes[0], meshes[1], kind == "f")
        if len([p for p in levels if p is not None]) == 2:
            lodcolour.balance(levels[0], levels[1], layers)
        return [None if p is None else (p.o.parts, p.f.parts) for p in levels]

    names = list(built)
    for name, done in zip(names, parallel(colour, names)):
        for piece, parts in zip(built[name], done):
            if piece is not None:
                piece.o.parts, piece.f.parts = parts
    lap("colours")
    lamps, glows, smoke, sources = [], [], [], []

    def gather(piece, x, y, z, yaw, s, module="dressing", index=0):
        r, pos = rot_y(yaw), np.array([x, y, z])
        for q, rad, pw in piece.lamps:
            lamps.append((r @ (np.asarray(q) * s) + pos, rad * s, pw))
            sources.append(light_source(piece, q, rad, pw, r @ (np.asarray(q) * s) + pos, s, module, index))
        for q, size in piece.glows:
            glows.append([*(r @ (np.asarray(q) * s) + pos), size * s])
        for q in piece.smoke:
            smoke.append([*(r @ (np.asarray(q) * s) + pos)])

    for name, list_ in instances.items():
        for i, inst in enumerate(list_):
            gather(built[name][0], *inst, module=name, index=i)
    dress = dressing()
    gather(dress, 0, 0, 0, 0, 1)
    near = ground(0)
    meshlib.SMOOTH = False
    far = ground(1)
    meshlib.SMOOTH = True
    clear_floors(near)

    scene = Mesh()
    for name, list_ in instances.items():
        if not mods[name][5]:
            continue
        for x, y, z, yaw, s in list_:
            scene.stamp((built[name][1] or built[name][0]).o, (x, y, z), yaw, s)
    occlusion = Occlusion([scene] + [q.o for q in near.values()], HALF + 2)
    occlusion.floor = -0.6

    lap("ground")
    kit_out = {}
    for name, (_, _, shadows, sight, lod_distance, _) in mods.items():
        if name not in built:
            continue
        entry = {"lods": [], "cast_shadow": shadows, "max_distance": sight or None, "lod_distance": lod_distance}
        for lod, piece in enumerate(built[name]):
            if piece is not None:
                entry["lods"].append(emit(name, lod, piece, None))
        kit_out[name] = entry

    # Clusters: the far level of everything that never moves, merged per sector.
    groups = {}
    for name, list_ in instances.items():
        if not mods[name][5]:
            continue
        for i, inst in enumerate(list_):
            key = tuple(int(v) for v in sector_of(np.array([[inst[0], inst[2]]]))[0])
            groups.setdefault(key, []).append((name, i))
    clusters = []
    for key, members in sorted(groups.items()):
        merged = Piece()
        for name, i in members:
            x, y, z, yaw, s = instances[name][i]
            piece = built[name][1] or built[name][0]
            if name.startswith("backs_"):
                continue
            merged.o.stamp(piece.o, (x, y, z), yaw, s)
            merged.f.stamp(piece.f, (x, y, z), yaw, s)
        by_module = {}
        for name, i in members:
            by_module.setdefault(name, []).append(i)
        entry = {"name": "cluster_%d_%d" % key, "members": by_module,
                 "mesh": emit("cluster_%d_%d" % key, 1, merged, None)}
        # Sun map caster: only what throws a shadow worth seeing.
        caster = Mesh()
        for name, i in members:
            if mods[name][2] and name != "fence":
                x, y, z, yaw, s = instances[name][i]
                piece = built[name][1] or built[name][0]
                caster.stamp(piece.o, (x, y, z), yaw, s)
                if name.startswith("tree"):
                    caster.stamp(piece.f, (x, y, z), yaw, s)
        info = save("shadow_%d_%d" % key, caster, None, False)
        if info is not None:
            entry["shadow"] = info
        clusters.append(entry)

    sectors = {}

    def sector(name, kind, lods, occ, lod_distance=None, max_distance=None):
        entry = {"kind": kind, "lods": [], "lod_distance": lod_distance, "max_distance": max_distance}
        for lod, piece in enumerate(lods):
            entry["lods"].append(emit(name, lod, piece, occ))
        sectors[name] = entry

    for tiles in (near, far):
        for key, piece in split(dress).items():
            tiles[key].o.parts += piece.o.parts
            tiles[key].f.parts += piece.f.parts
    for key in sorted(near):
        for kind in ("o", "f"):
            meshes = [getattr(near[key], kind), getattr(far[key], kind)]
            for mesh in meshes:
                mesh.parts = [lodcolour.shade(part, occlusion, kind == "f") for part in mesh.parts]
            lodcolour.match(*meshes, kind == "f")
        lodcolour.balance(near[key], far[key], layers)
        sector("ground_%d_%d" % key, "ground", (near[key], far[key]), None, 5.0)
    meshlib.SMOOTH = False
    for i, part in enumerate(horizon()):
        q = Piece()
        q.o = part
        sector("horizon_%d" % i, "horizon", (q,), None)
    meshlib.SMOOTH = True
    wat = save("water", water(), None)

    occluders = [{"center": [round(float(cx), 3), round(float(y + (eave - 0.2) / 2), 3), round(float(cz), 3)],
                  "yaw": round(yaw, 4), "size": [round(hx * 2 - 0.55, 3), round(eave - 0.2, 3), round(hz * 2 - 0.55, 3)]}
                 for cx, cz, hx, hz, yaw, y, eave in BOXES]
    circles = [[-4.4, 1.0, 0.72], [TREE[0], TREE[1], 0.5]]
    for name, list_ in instances.items():
        radius = {"lamp": 0.12, "beehive": 0.25, "scarecrow": 0.15, "mailbox": 0.12, "sheep": 0.3}.get(name)
        if name.startswith("tree") and name != "tree_square":
            radius = 0.3
        if name.startswith("mimo"):
            radius = 0.2
        if radius:
            circles += [[x, z, radius * s] for x, y, z, yaw, s in list_]
    circles += FAR_SOLIDS
    boxes = [[cx, cz, hx + 0.12, hz + 0.12, yaw] for cx, cz, hx, hz, yaw, _, _ in BOXES]
    for name, list_ in instances.items():
        half = {"stall_fruit": (0.95, 0.55), "stall_veg": (0.95, 0.55), "stall_potion": (0.95, 0.55),
                "woodpile": (0.55, 0.22), "wheelbarrow": (0.3, 0.45), "bench": (0.62, 0.25), "fence": (0.75, 0.06)}.get(name)
        if half:
            boxes += [[x, z, half[0] * s, half[1] * s, yaw] for x, y, z, yaw, s in list_]
    x0, x1, z0, z1 = TERRACE
    for a, b in ((x0, STAIRS[0] - 0.2), (STAIRS[1] + 0.2, x1)):
        boxes.append([(a + b) / 2, z1 - 0.06, (b - a) / 2, 0.14, 0.0])
    for x in (x0, x1):
        boxes.append([x, (z0 + z1) / 2, 0.14, (z1 - z0) / 2, 0.0])
    for s in (-1, 1):
        boxes.append([s * (STAIRS[1] + 0.14), (STAIRS[2] + STAIRS[3]) / 2, 0.14, (STAIRS[3] - STAIRS[2]) / 2, 0.0])
        boxes.append([s * (BRIDGE_X + 0.14), sum(BRIDGE_Z) / 2, 0.14, (BRIDGE_Z[1] - BRIDGE_Z[0]) / 2 + 0.15, 0.0])
    cells = int(HALF * 4)
    grid = np.arange(cells) * 0.5 - HALF + 0.25
    gx, gz = np.meshgrid(grid, grid)
    no_grass = (paved_distance(gx, gz) < 0.1) | (stream_distance(gx, gz) < 0.1)
    cover = ["".join("1" if (no_grass[j, i] or on_terrace(x, z) or inside_house(x, z)) else "0"
                     for i, x in enumerate(grid)) for j, z in enumerate(grid)]

    xs = np.arange(-HALF, HALF + 0.1, 1.0)
    hx, hz = np.meshgrid(xs, xs)
    r3 = lambda rows: [[round(float(v), 3) for v in row] for row in rows]
    interiors_ = rooms(boxes)
    lap("sectors")
    flush()
    lap("meshes")
    JOBS = None
    for entry in kit_out.values():
        lodcolour.rebalance(OUT, entry["lods"], layers)  # thinning moved the means a little
    placement = {
        "interiors": interiors_,
        "floors": floors.RULES,
        "format": "noolume-village", "version": 2,
        "units": "metres, Y up, right handed, house fronts face +Z at yaw 0, yaw in radians about +Y",
        "half_extent": HALF, "world_extent": WORLD, "sector_size": SECTOR, "cluster_distance": CLUSTER_DISTANCE,
        "lod_hysteresis": 1.5, "shadow_distance": 24.0,
        "tiers": {"full": {"lod_scale": 1.0, "sight_scale": 1.0, "max_detailed_houses": None},
                  "lean": {"lod_scale": 0.5, "sight_scale": 0.75, "max_detailed_houses": 2}},
        "kit": kit_out,
        "instances": {name: r3(list_) for name, list_ in instances.items()},
        "clusters": clusters, "sectors": sectors, "water": wat, "water_level": WATER_Y,
        "textures": {"albedo_array": "textures/albedo.png", "normal_array": "textures/normal.png", "orm_array": "textures/orm.png",
                     "array_grid": [4, 4], "foliage_atlas": "textures/foliage.png", "lamp_map": "textures/lightmap.png",
                     "lamp_map_extent": HALF},
        "lights": [{"position": [round(float(v), 3) for v in q], "radius": round(float(rad), 3), "power": pw}
                   for q, rad, pw in lamps],
        "light_sources": sources,
        "halos": r3(glows), "smoke": r3(smoke), "occluders": occluders,
        "walks": {"mimo_wave": [[0.85, 17.3], [0.3, 12.5], [0, 9.4], [0.4, 5], [1.2, 1.5]],
                  "mimo_child": [[-0.55, 5.35], [-1, 2.2], [0.8, 0.6], [1.4, 3.4]],
                  "duck": [[x, round(float(stream_z(x)), 2)] for x in (-9, -6, -3, -6)]},
        "collision": {"circles_xz_r": r3(circles), "boxes_x_z_hx_hz_yaw": r3(boxes),
                      "terrace": {"rect_x0_x1_z0_z1": TERRACE, "height": TERRACE_H, "stairs_x0_x1_z0_z1": STAIRS},
                      "bridge": {"half_width": BRIDGE_X, "z": BRIDGE_Z, "height": BRIDGE_H},
                      "ground_height": {"cell": 1.0, "origin": [-HALF, -HALF],
                                        "rows_z_then_x": [[round(float(v), 2) for v in row] for row in height(hx, hz)]}},
        "no_grass_grid": {"cell": 0.5, "origin": [-HALF, -HALF], "rows_z_then_x": cover},
    }
    (OUT / "placement.json").write_text(json.dumps(placement, separators=(",", ":")))
    light_map(lamps)

    size = sum(f.stat().st_size for f in (OUT / "mesh").glob("*.glb"))
    print("village built in %.0f s: %d instances, %d lights, %.1f Mo of meshes" % (
        time.time() - start, sum(map(len, instances.values())), len(lamps), size / 1e6))
    subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("unfloat.py"))], check=True)
    lap("unfloat")
    # not stamped if the sources moved meanwhile, or if a worker lost OpenGL
    if (BLIND == (gl == "none") and not stamp.touched(ROOT, STARTED)
            and digest == stamp.fingerprint(ROOT, source, env)):
        stamp.record(OUT, digest)
    else:
        print("village: result not stamped, it will be rebuilt next time (%s)" % (
            "no OpenGL probe, yet OpenGL in a process" if BLIND != (gl == "none") else
            "changed during the build: %s" % ", ".join(
                stamp.changed(before, ROOT)[:5] or stamp.touched(ROOT, STARTED)[:5])))

if __name__ == "__main__":
    main()
