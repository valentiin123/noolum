#!/usr/bin/env python3
"""Cooks the village of `art/village/out/` into one binary file for the engine.

usage: cook_village.py <village out directory> <result.nvil> [--fast]
Needs numpy and Pillow. astcenc is downloaded once (pinned version) unless the
ASTCENC environment variable names a binary.

Reads versions 1 and 2 of `placement.json`. Layout (little endian): "NVIL",
u32 version, u32 section count, then (tag, offset, size, count) per section.
The readers are `core/src/village.rs` and `engine/.../Village.swift`.
"""
import hashlib
import io
import json
import math
import os
import platform
import struct
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

import flat_uv
from PIL import Image

from village_parts import MESH, PART, add_parts
from bake_light import bake, lamps
from pack_assets import pack_file

ASTCENC = "5.7.1"
# 28 bytes: position as fractions of the mesh box, uv as half floats.
VERTEX = np.dtype([("position", "<u2", 4), ("uv", "<f2", 2), ("normal", "i1", 4), ("tangent", "i1", 4),
                   ("color", "u1", 4), ("extra", "u1", 4)])
OPAQUE, FOLIAGE, WATER = 0, 1, 2


def astcenc():
    if os.environ.get("ASTCENC"):
        return os.environ["ASTCENC"]
    name = "macos-universal" if platform.system() == "Darwin" else (
        "linux-arm64" if platform.machine() == "aarch64" else "linux-x64")
    folder = Path(__file__).resolve().parent.parent / "build" / f"astcenc-{ASTCENC}-{name}"
    if not folder.exists():
        base = f"https://github.com/ARM-software/astc-encoder/releases/download/{ASTCENC}/"
        archive = f"astcenc-{ASTCENC}-{name}.zip"
        sums = urllib.request.urlopen(base + "release-sha256.txt", timeout=60).read().decode()
        data = urllib.request.urlopen(base + archive, timeout=300).read()
        if hashlib.sha256(data).hexdigest() not in sums:
            sys.exit("astcenc: checksum mismatch")
        zipfile.ZipFile(io.BytesIO(data)).extractall(folder)
    found = sorted(p for p in folder.rglob("astcenc*") if p.is_file())
    pick = next((p for p in found if p.name in ("astcenc", "astcenc-neon", "astcenc-avx2")), found[0])
    pick.chmod(0o755)
    return str(pick)


def read_glb(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    blob = data[28 + size:]

    def accessor(i):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        return np.frombuffer(blob, kind, a["count"] * width, view["byteOffset"]).reshape(a["count"], width)

    primitive = doc["meshes"][0]["primitives"][0]
    out = {name: accessor(i) for name, i in primitive["attributes"].items()}
    out["indices"] = accessor(primitive["indices"]).reshape(-1)
    return out


def unit_bytes(v, width):
    out = np.zeros((len(v), 4), "i1")
    out[:, :width] = np.clip(np.round(v[:, :width] * 127), -127, 127)
    return out


def dress_ground(position, color, uv2, indices):
    """Breaks up the regular paving (one stone = 11 or 13 vertices, see `cobble` in
    art/village/build.py) and calms the violet dots lying on the ground."""
    parent = list(range(len(position)))

    def root(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b, c in indices.reshape(-1, 3).tolist():
        a, b, c = root(a), root(b), root(c)
        parent[b] = a
        parent[root(c)] = a
    parts = {}
    for i in range(len(position)):
        parts.setdefault(root(i), []).append(i)
    rng = np.random.default_rng(7)
    layer = np.round(uv2[:, 0]).astype(int)
    stones = 0
    for members in parts.values():
        m = np.array(members)
        if len(m) not in (11, 13) or layer[m[0]] not in (1, 2):
            continue
        p = position[m]
        size = p.max(0) - p.min(0)
        if size[1] > 0.08 or max(size[0], size[2]) > 0.6:
            continue
        centre = p[1:].mean(0)
        angle = rng.uniform(-0.55, 0.55)
        cos, sin = math.cos(angle), math.sin(angle)
        x, z = p[:, 0] - centre[0], p[:, 2] - centre[2]
        grow = rng.choice([0.72, 0.9, 1.0, 1.08, 1.2], p=[0.12, 0.2, 0.3, 0.26, 0.12])
        sx, sz = grow * rng.uniform(0.88, 1.12), grow * rng.uniform(0.88, 1.12)
        position[m, 0] = centre[0] + (x * cos - z * sin) * sx + rng.uniform(-0.02, 0.02)
        position[m, 2] = centre[2] + (x * sin + z * cos) * sz + rng.uniform(-0.02, 0.02)
        tone = rng.uniform(0.62, 1.18)
        hue = np.array([1.0, 1.0, 1.0])
        if rng.random() < 0.14:
            hue = np.array([0.72, 0.96, 0.55])  # mossy
        elif rng.random() < 0.2:
            hue = np.array([1.12, 0.88, 0.76])  # warm
        color[m, :3] = np.clip(color[m, :3] * tone * hue, 0, 1)
        stones += 1
    r, g, b = color[:, 0], color[:, 1], color[:, 2]
    violet = (layer == 12) & (b > g * 1.15) & (r > g * 1.02) & (position[:, 1] < 0.45)
    color[violet, :3] = color[violet, :3] * np.array([1.05, 1.0, 0.55])
    print("ground: %d stones varied, %d violet vertices calmed" % (stones, violet.sum()))
    return position, color


def thicken_tuft(g):
    """A lone pointed tuft becomes a small soft clump: two smaller turned
    copies join the close level only, so the far cost does not change."""
    n = len(g["POSITION"])
    parts = {key: [value] for key, value in g.items()}
    for k, (dx, dz, yaw, scale) in enumerate(((0.19, 0.07, 2.1, 0.66), (-0.11, -0.17, 4.3, 0.52))):
        cos, sin = math.cos(yaw), math.sin(yaw)
        turn = np.array([[cos, 0, sin], [0, 1, 0], [-sin, 0, cos]], "f4")
        for key, value in g.items():
            if key == "POSITION":
                value = (value @ turn.T) * scale + np.array([dx, 0, dz], "f4")
            elif key == "NORMAL":
                value = value @ turn.T
            elif key == "TANGENT":
                value = value.copy()
                value[:, :3] = value[:, :3] @ turn.T
            elif key == "indices":
                value = value + n * (k + 1)
            parts[key].append(value)
    return {key: np.concatenate(value) for key, value in parts.items()}


CREASE = math.cos(math.radians(50))


def smooth_normals(position, normal):
    """Averages the normals of vertices that share a place and differ by less
    than 50 degrees: rounded things stop showing their facets, real edges stay.
    Cook time only."""
    key = np.round(position * 1000).astype(np.int64)
    order = np.lexsort(key.T)
    key, n = key[order], normal[order].astype("f4")
    total = n.copy()
    for k in range(1, 24):
        if k >= len(n):
            break
        same = np.all(key[k:] == key[:-k], axis=1) & (np.sum(n[k:] * n[:-k], axis=1) > CREASE)
        at = np.flatnonzero(same)
        total[at] += n[at + k]
        total[at + k] += n[at]
    total /= np.maximum(np.linalg.norm(total, axis=1), 1e-6)[:, None]
    out = np.empty_like(total)
    out[order] = total
    return out


def slim(v, indices):
    """What of a cooked mesh draws something: the triangles kept (a mask), the
    records to keep and the new indices. Triangles with two corners at one place
    (same wind) go, twin records are welded; order is kept
    (docs/tech/optim-decor-026.md)."""
    tri = np.asarray(indices, np.int64).reshape(-1, 3)
    place = np.concatenate([v["position"][:, :3], v["extra"]], 1)
    q = np.unique(place, axis=0, return_inverse=True)[1].reshape(-1)[tri]
    keep = (q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 0] != q[:, 2])
    if not keep.any():  # a mesh is never emptied
        return np.ones(len(tri), bool), v, tri.reshape(-1)
    _, first, twin = np.unique(v.view(f"V{v.dtype.itemsize}"), return_index=True, return_inverse=True)
    tri = first[twin.reshape(-1)][tri[keep]]
    used = np.zeros(len(v), bool)
    used[tri] = True
    return keep, v[used], (np.cumsum(used) - 1)[tri].reshape(-1)


def slim_village(meshes, vertices, indices, parts):
    """`slim` over the cooked village, once its draw order is final (after
    `add_parts`): the MESH records, vertices, index bytes and PART records."""
    records, kept, out, runs = [], [], bytearray(), []
    by_mesh = {}
    for raw in parts:
        by_mesh.setdefault(PART.unpack(raw)[0], []).append(PART.unpack(raw))
    total = 0
    for m, raw in enumerate(meshes):
        first, n, at, count, size, material, *box = MESH.unpack(raw)
        v = vertices[first:first + n]
        idx = np.frombuffer(bytes(indices[at:at + count * size]), "<u2" if size == 2 else "<u4")
        if material != WATER:
            keep, v, idx = slim(v, idx)
            before = np.r_[0, np.cumsum(keep)]  # triangles kept ahead of each one
            for _, a, length, *part_box in by_mesh.get(m, []):
                a, b = before[a // 3], before[(a + length) // 3]
                if b > a:
                    runs.append(PART.pack(m, a * 3, (b - a) * 3, *part_box))
        size = 2 if len(v) <= 0xFFFF else 4
        out += b"\0" * (-len(out) % 4)
        records.append(MESH.pack(total, len(v), len(out), len(idx), size, material, *box))
        out += idx.astype("<u2" if size == 2 else "<u4").tobytes()
        kept.append(v)
        total += len(v)
    return records, np.concatenate(kept), out, runs


class Cooker:
    def __init__(self, source):
        self.solid = {}  # opaque triangles by mesh, for the camera field
        self.source = source
        self.meshes = []
        self.vertices = []
        self.indices = bytearray()
        self.vertex_count = 0
        self.cache = {}

    def add(self, position, uv, normal, tangent, color, extra, indices, material):
        n = len(position)
        v = np.zeros(n, VERTEX)
        low, high = position.min(0), position.max(0)
        v["position"][:, :3] = np.round((position - low) / np.maximum(high - low, 1e-6) * 65535)
        layer = extra[:, 0].astype(int)
        v["uv"], tangent = flat_uv.cooked(position, uv, normal, tangent, layer, indices, material == OPAQUE)
        v["normal"], v["tangent"] = unit_bytes(normal, 3), unit_bytes(tangent, 3)
        v["color"], v["extra"] = color, extra
        size = 2 if n <= 0xFFFF else 4
        self.indices += b"\0" * (-len(self.indices) % 4)
        if material == OPAQUE:
            self.solid[len(self.meshes)] = np.asarray(position, "f4")[np.asarray(indices).reshape(-1, 3)]
        self.meshes.append(struct.pack("<6I6f", self.vertex_count, n, len(self.indices), len(indices), size, material,
                                       *position.min(0), *position.max(0)))
        self.indices += indices.astype("<u2" if size == 2 else "<u4").tobytes()
        self.vertices.append(v)
        self.vertex_count += n
        return len(self.meshes) - 1

    def mesh(self, info, material):
        key = (info["file"], material)
        if key not in self.cache:
            g = read_glb(self.source / info["file"])
            name = Path(info["file"]).name
            if name.startswith("tuft_") and "_lod0" in name:
                g = thicken_tuft(g)
            c = g["COLOR_0"] / 65535.0
            if material == OPAQUE and Path(info["file"]).name.startswith("ground_"):
                g["POSITION"], c = dress_ground(g["POSITION"].copy(), c.copy(), g["TEXCOORD_1"], g["indices"])
            color = np.zeros((len(c), 4), "u1")
            # Square root coding keeps the dark linear tints.
            color[:, :3] = np.round(np.sqrt(c[:, :3]) * 255)
            color[:, 3] = np.round(c[:, 3] * 255)
            uv2 = g["TEXCOORD_1"]
            extra = np.zeros((len(c), 4), "u1")
            if material == FOLIAGE:
                extra[:, 1] = np.clip(np.round(uv2[:, 0] * 255), 0, 255)
            else:
                layer = np.round(uv2[:, 0]).astype(int)
                extra[:, 0], extra[:, 3] = layer % 256, layer // 256  # layer, turning part
            extra[:, 2] = np.clip(np.round(uv2[:, 1] / 1.6 * 255), 0, 255)
            if material == OPAQUE:
                g["NORMAL"] = smooth_normals(g["POSITION"], g["NORMAL"])
            self.cache[key] = self.add(g["POSITION"], g["TEXCOORD_0"], g["NORMAL"], g["TANGENT"], color, extra,
                                       g["indices"], material)
        return self.cache[key]

    def water(self, info, half):
        """The water sheet, limited to the village: the world has its own rivers."""
        g = read_glb(self.source / info["file"])
        p, tri = g["POSITION"], g["indices"].reshape(-1, 3)
        centre = p[tri].mean(axis=1)
        tri = tri[(np.abs(centre[:, 0]) <= half) & (np.abs(centre[:, 2]) <= half)]
        used, remap = np.unique(tri, return_inverse=True)
        p = p[used]
        n = len(p)
        color = np.full((n, 4), 255, "u1")
        up = np.tile(np.array([0, 1, 0], "f4"), (n, 1))
        mesh = self.add(p, g["TEXCOORD_0"][used], up, current(p), color, np.zeros((n, 4), "u1"), remap.reshape(-1), WATER)
        return mesh, p, remap.reshape(-1, 3)


def current(points):
    """Direction of the stream at each vertex of its sheet (unit, downstream is
    +X): the slope of the middle line, from the two banks of each cross section."""
    xs, at = np.unique(np.round(points[:, 0], 3), return_inverse=True)
    middle = np.bincount(at, points[:, 2]) / np.bincount(at)
    d = np.stack([np.ones(len(xs)), np.zeros(len(xs)), np.gradient(middle, xs)], 1)
    return (d / np.linalg.norm(d, axis=1, keepdims=True))[at].astype("f4")


def model(lods, lod_distance, max_distance, shadow, flags=0):
    slots = [-1, -1, -1, -1]
    for level, parts in enumerate(lods[:2]):
        for material, mesh in parts.items():
            slots[level * 2 + material] = mesh
    return struct.pack("<4i2f2I", *slots, lod_distance or 0.0, max_distance or 0.0, int(bool(shadow)), flags)


def parts_of(cooker, entry):
    return {m: cooker.mesh(entry[k], m) for k, m in (("opaque", OPAQUE), ("foliage", FOLIAGE)) if k in entry}


def field(solid, models, instances, skip):
    """Distances to the built geometry, what the camera keeps away from
    (`core/src/sight.rs`). Grid of 0.2 m over the village, one byte per cell in
    steps of 2 cm: triangles are sampled every 10 cm, then one exact transform.
    Left out: water, door leaves, fake rooms and things under 35 cm across,
    and thin upright things, which the camera looks through."""
    from scipy.ndimage import distance_transform_edt
    cell, low, size = 0.2, np.array([-32.0, -1.0, -32.0]), np.array([320, 48, 320])
    occupied = np.zeros(size[::-1], bool)
    for n, (record, x, y, z, yaw, scale, _) in enumerate(instances):
        mesh, flags = struct.unpack_from("<i", models[record])[0], struct.unpack_from("<I", models[record], 28)[0]
        if n in skip or flags & 2 or mesh not in solid:
            continue
        c, s = math.cos(yaw) * scale, math.sin(yaw) * scale
        t = solid[mesh] @ np.array([[c, 0, -s], [0, scale, 0], [s, 0, c]]) + (x, y, z)
        span = t.reshape(-1, 3).max(0) - t.reshape(-1, 3).min(0)
        # Thin and upright (posts, trunks): dithered when in the way, not an obstacle.
        if max(span[0], span[2]) < 0.35 or (flags == 0 and span[1] > 0.5 and max(span[0], span[2]) < 0.9):
            continue
        edge = np.linalg.norm(t - np.roll(t, 1, 1), axis=2).max(1)
        steps = np.clip(np.ceil(edge / 0.1), 1, 400).astype(int)
        for k in np.unique(steps):
            u = np.array([(i, j, k - i - j) for i in range(k + 1) for j in range(k + 1 - i)]) / k
            points = np.einsum("pc,tcd->tpd", u, t[steps == k]).reshape(-1, 3)
            at = np.floor((points - low) / cell).astype(int)
            at = at[((at >= 0) & (at < size)).all(1)]
            occupied[at[:, 2], at[:, 1], at[:, 0]] = True
    far = distance_transform_edt(~occupied, sampling=cell)
    data = np.minimum(np.round(far / 0.02), 255).astype("u1")
    return struct.pack("<3I4f", *size, cell, *low) + data.tobytes()


def voxels(solid, models, instances, skip):
    """Where the built geometry is, one bit per cell of 0.1 x 0.2 x 0.1 m: the
    middle of the walker never enters one (`core/src/walk.rs`). Same things left
    out as the camera field."""
    cell, low, size = np.array([0.1, 0.2, 0.1]), np.array([-32.0, -1.0, -32.0]), np.array([640, 48, 640])
    occupied = np.zeros(size[::-1], bool)
    for n, (record, x, y, z, yaw, scale, _) in enumerate(instances):
        mesh, flags = struct.unpack_from("<i", models[record])[0], struct.unpack_from("<I", models[record], 28)[0]
        if n in skip or flags & 2 or mesh not in solid:
            continue
        c, s = math.cos(yaw) * scale, math.sin(yaw) * scale
        t = solid[mesh] @ np.array([[c, 0, -s], [0, scale, 0], [s, 0, c]]) + (x, y, z)
        span = t.reshape(-1, 3).max(0) - t.reshape(-1, 3).min(0)
        if max(span[0], span[2]) < 0.35 or (flags == 0 and span[1] > 0.5 and max(span[0], span[2]) < 0.9):
            continue
        edge = np.linalg.norm(t - np.roll(t, 1, 1), axis=2).max(1)
        steps = np.clip(np.ceil(edge / 0.03), 1, 600).astype(int)
        for k in np.unique(steps):
            u = np.array([(i, j, k - i - j) for i in range(k + 1) for j in range(k + 1 - i)]) / k
            group = t[steps == k]
            for part in range(0, len(group), max(1, 200000 // len(u))):
                points = np.einsum("pc,tcd->tpd", u, group[part:part + max(1, 200000 // len(u))]).reshape(-1, 3)
                at = np.floor((points - low) / cell).astype(int)
                at = at[((at >= 0) & (at < size)).all(1)]
                occupied[at[:, 2], at[:, 1], at[:, 0]] = True
    bits = np.packbits(occupied.ravel(), bitorder="little")
    return struct.pack("<3I5f", *size, cell[0], cell[1], *low) + bits.tobytes()


def storeys(interiors):
    """`levels` and `stairs` of the interiors (civilisation.md, 3.7) as records
    of 8 floats: kind, x, z, hx, hz, yaw, two heights. Kinds: 0 floor (top,
    underside), 1 hole (floor height), 2 wall or rail (feet from, to), 3 flight
    (high end, rise), 4 camera room (bottom, top). Walls of level 0 are already
    in `IBOX`."""
    out = []
    for entry in interiors:
        levels = sorted(entry.get("levels", []), key=lambda level: level["index"])
        for k, level in enumerate(levels):
            floor, ceiling = level["floor_height"], level["ceiling_height"]
            under = levels[k - 1]["ceiling_height"] if k else floor
            out += [(0, *r, floor, under) for r in level["floors"]]
            out += [(1, *r, floor, 0) for r in level["holes"]]
            walls = (level["walls"] if k else []) + level["rails"]
            out += [(2, *r, floor - 0.06, level.get("blocked_to", ceiling) - 0.06) for r in walls]
            for room in level["rooms"]:
                x, y, z, hx, hy, hz, yaw = room["volume"]
                out.append((4, x, z, hx, hz, yaw, y - hy, y + hy))
        for stair in entry.get("stairs", []):
            for f in stair["flights"]:
                (ax, ay, az), (bx, by, bz) = f["a"], f["b"]
                out.append((3, (ax + bx) / 2, (az + bz) / 2, f["width"] / 2, math.hypot(bx - ax, bz - az) / 2,
                            math.atan2(bx - ax, bz - az), by, by - ay))
            out += [(0, *p["rect"], p["height"], p["height"] - 0.1) for p in stair.get("landings", [])]
    return b"".join(struct.pack("<8f", *r) for r in out), len(out)


def grids(placement, water_points, water_tris):
    """Half metre grids over the village: flags (1 no grass, 2 water), height of
    the surface walked on and height the world terrain must take under it."""
    half = placement["half_extent"]
    cell = 0.5
    n = int(half * 4)
    axis = -half + cell * (np.arange(n) + 0.5)
    x, z = np.meshgrid(axis, axis)
    bare = np.array([[c == "1" for c in row] for row in placement["no_grass_grid"]["rows_z_then_x"]])
    water = np.zeros((n, n), bool)
    for tri in water_tris:
        a, b, c = water_points[tri][:, [0, 2]]
        lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
        i0, i1 = max(0, int((lo[0] + half) / cell)), min(n, int((hi[0] + half) / cell) + 1)
        j0, j1 = max(0, int((lo[1] + half) / cell)), min(n, int((hi[1] + half) / cell) + 1)
        if i0 >= i1 or j0 >= j1:
            continue
        px, pz = x[j0:j1, i0:i1], z[j0:j1, i0:i1]
        edge = lambda p, q: (q[0] - p[0]) * (pz - p[1]) - (q[1] - p[1]) * (px - p[0])
        e = np.stack([edge(a, b), edge(b, c), edge(c, a)])
        water[j0:j1, i0:i1] |= (e >= -1e-6).all(0) | (e <= 1e-6).all(0)
    heights = placement["collision"].get("ground_height")
    if heights:
        rows = np.array(heights["rows_z_then_x"], float)
        fx = np.clip((x - heights["origin"][0]) / heights["cell"], 0, rows.shape[1] - 1.001)
        fz = np.clip((z - heights["origin"][1]) / heights["cell"], 0, rows.shape[0] - 1.001)
        i, j = fx.astype(int), fz.astype(int)
        tx, tz = fx - i, fz - j
        surface = ((rows[j, i] * (1 - tx) + rows[j, i + 1] * tx) * (1 - tz)
                   + (rows[j + 1, i] * (1 - tx) + rows[j + 1, i + 1] * tx) * tz)
        # The village brings its own ground: the world stays well below.
        terrain = surface - 0.35
    else:
        surface = np.zeros((n, n))
        terrain = surface - 0.03
        # Version 1 has no stream bed: dig one, with sloping banks.
        depth = np.zeros((n, n))
        grown = water.copy()
        for amount in (0.3, 0.17, 0.11):
            depth[grown] += amount
            g = grown.copy()
            g[1:] |= grown[:-1]
            g[:-1] |= grown[1:]
            g[:, 1:] |= grown[:, :-1]
            g[:, :-1] |= grown[:, 1:]
            grown = g
        terrain = terrain - depth
    flags = (bare.astype("u1") | (water.astype("u1") * 2))
    return (struct.pack("<I2f", n, cell, -half) + flags.tobytes() + b"\0" * (-(n * n) % 4)
            + surface.astype("<f4").tobytes() + terrain.astype("<f4").tobytes())


def compress(tool, image, block, srgb, preset):
    with tempfile.TemporaryDirectory() as tmp:
        image.save(f"{tmp}/in.png")
        subprocess.run([tool, "-cs" if srgb else "-cl", f"{tmp}/in.png", f"{tmp}/out.astc", f"{block}x{block}", preset,
                        "-silent"], check=True, stdout=subprocess.DEVNULL)
        return Path(f"{tmp}/out.astc").read_bytes()[16:]


def mips(image, srgb, coverage):
    """Mip chain down to 4 texels. Colours are averaged in linear light; with
    `coverage`, alpha is rescaled so that cut-out leaves do not melt away."""
    a = np.asarray(image.convert("RGBA"), np.float32) / 255
    if coverage:
        # Colour bleeds into the transparent texels, so filtering keeps no dark rim.
        solid = (a[..., 3] > 0.3).astype(np.float32)
        rgb = a[..., :3] * solid[..., None]
        for _ in range(12):
            grown = sum(np.roll(rgb, s, ax) for s in (-1, 1) for ax in (0, 1))
            weight = sum(np.roll(solid, s, ax) for s in (-1, 1) for ax in (0, 1))
            new = (solid == 0) & (weight > 0)
            rgb[new] = grown[new] / weight[new, None]
            solid[new] = 1
        a[..., :3] = np.where(solid[..., None] > 0, rgb, a[..., :3])
    wanted = (a[..., 3] > 0.45).mean()
    if srgb:
        a[..., :3] = a[..., :3] ** 2.2
    out = []
    while True:
        level = a.copy()
        if coverage and out:
            lo, hi = 0.2, 6.0
            for _ in range(18):
                mid = (lo + hi) / 2
                lo, hi = (mid, hi) if (np.clip(level[..., 3] * mid, 0, 1) > 0.45).mean() < wanted else (lo, mid)
            level[..., 3] = np.clip(level[..., 3] * hi, 0, 1)
        if srgb:
            level[..., :3] = level[..., :3] ** (1 / 2.2)
        out.append(Image.fromarray((level * 255 + 0.5).astype(np.uint8), "RGBA"))
        if a.shape[0] <= 4:
            return out
        a = (a[0::2, 0::2] + a[1::2, 0::2] + a[0::2, 1::2] + a[1::2, 1::2]) / 4


def texture(tool, images, block, srgb, preset, coverage=False):
    chains = [mips(image, srgb, coverage) for image in images]
    body = b"".join(compress(tool, level, block, srgb, preset) for chain in chains for level in chain)
    size = images[0].size[0]
    return struct.pack("<6I", size, size, len(images), len(chains[0]), block, int(srgb)) + body


def main():
    source, result = Path(sys.argv[1]), Path(sys.argv[2])
    preset = "-fastest" if "--fast" in sys.argv else "-medium"
    p = json.loads((source / "placement.json").read_text())
    if p.get("format") != "noolume-village" or p.get("version") not in (1, 2):
        sys.exit(f"unknown village format {p.get('format')} {p.get('version')}")
    half = p["half_extent"]
    cooker = Cooker(source)
    models, instances, clusters = [], [], []
    ids = {}

    for name, entry in p["kit"].items():
        if name not in p["instances"]:
            continue
        ids[name] = len(models)
        models.append(model([parts_of(cooker, lod) for lod in entry["lods"]], entry["lod_distance"],
                            entry["max_distance"], entry["cast_shadow"], 4 if name.startswith("h_") else 0))
    index = {}
    for name, list_ in p["instances"].items():
        for i, (x, y, z, yaw, scale) in enumerate(list_):
            index[name, i] = len(instances)
            instances.append([ids[name], x, y, z, yaw, scale, -1])

    # Unique geometry: one instance at the origin. The far countryside of
    # version 2 is left out: the engine's own world provides the horizon.
    for name, sector in p["sectors"].items():
        if sector.get("kind") == "horizon":
            continue
        instances.append([len(models), 0, 0, 0, 0, 1, -1])
        models.append(model([parts_of(cooker, lod) for lod in sector["lods"]], sector.get("lod_distance"),
                            sector.get("max_distance"), True))

    for c in p.get("clusters", []):
        for name, members in c["members"].items():
            for i in members:
                instances[index[name, i]][6] = len(clusters)
        record = len(models)
        models.append(model([parts_of(cooker, c["mesh"])], 0, 0, True, 1))
        shadow = -1
        if "shadow" in c:  # one merged caster replaces the shadows of the members
            shadow = len(models)
            models.append(model([{OPAQUE: cooker.mesh(c["shadow"], OPAQUE)}], 0, 0, True, 1))
        clusters.append((record, p["cluster_distance"], shadow))
    if "far" in p:  # version 1: one block replaces the whole village
        for inst in instances:
            inst[6] = len(clusters)
        clusters.append((len(models), p["far_lod_distance"], -1))
        models.append(model([{OPAQUE: cooker.mesh(p["far"], OPAQUE)}], 0, 0, False, 1))

    # The street lamps of the art (reach 3.8 m, power 1.2) are the main light of
    # the street at dusk: given more here than their neighbours.
    lights = [dict(x, power=x["power"] * 2.4, radius=x["radius"] * 1.25) if round(x["radius"], 2) == 3.8 else x
              for x in p["lights"]]
    print("street lamps: %d" % sum(round(x["radius"], 2) == 3.8 for x in p["lights"]))

    water_mesh, water_points, water_tris = cooker.water(p["water"], half)
    instances.append([len(models), 0, 0, 0, 0, 1, -1])
    models.append(model([{OPAQUE: water_mesh}], 0, 0, False, 2))

    # Houses one can walk into: the furnished room, the door and the fake rooms
    # behind the windows are handled one by one by the core.
    rooms, inner = b"", []
    col = p["collision"]
    for r in p.get("interiors", []):
        parts = {m: cooker.mesh(r["mesh"][k], m) for k, m in (("opaque", OPAQUE), ("foliage", FOLIAGE)) if k in r["mesh"]}
        x, y, z, yaw = r["transform"]
        record = len(instances)
        instances.append([len(models), x, y, z, yaw, 1, -1])
        models.append(model([parts], 0, 0, False, 8))
        cx, _, cz = r["room"]["center"]
        width, height, depth = r["room"]["size"]
        hx, hz = width / 2, depth / 2
        ryaw = r["room"]["yaw"]
        walls, furniture = [], []
        for b in r["collision"]["boxes_x_z_hx_hz_yaw"]:
            dx, dz = b[0] - cx, b[1] - cz
            lx, lz = math.cos(ryaw) * dx - math.sin(ryaw) * dz, math.sin(ryaw) * dx + math.cos(ryaw) * dz
            (walls if abs(lx) > hx - 0.01 or abs(lz) > hz - 0.01 else furniture).append(b)
        first = len(inner)
        inner += walls + furniture
        door = r["portals"][0]["center"]
        occluders = r["replaces_occluders"]
        rooms += struct.pack("<8I10f2I", record, index[r["door"]["module"], r["door"]["instance"]],
                             index[r["backs"]["module"], r["backs"]["instance"]], first, len(walls),
                             len(walls) + len(furniture), min(occluders), len(occluders),
                             cx, cz, ryaw, hx, hz, r["floor_height"], height, door[0], door[2],
                             # Folded well back: at the angle of the art (95°) the leaf stands
                             # in front of the camera of whoever has just walked in.
                             2.7, 0, 0)
    replaced = {i for r in p.get("interiors", []) for i in r["collision"]["replaces_boxes"]}
    terrace, bridge = col["terrace"], col["bridge"]
    meta = struct.pack("<17f", half, *terrace["rect_x0_x1_z0_z1"], terrace["height"], *terrace["stairs_x0_x1_z0_z1"],
                       bridge["half_width"], *bridge["z"], bridge["height"], p.get("water_level", 0.05),
                       p["lod_hysteresis"], p["shadow_distance"])

    textures = source / "textures"
    tool = astcenc()

    def layers(name):
        sheet = Image.open(textures / name).convert("RGBA")
        t = sheet.size[0] // 4
        return [sheet.crop((i % 4 * t, i // 4 * t, i % 4 * t + t, i // 4 * t + t)) for i in range(16)]

    boxes = [b for i, b in enumerate(col["boxes_x_z_hx_hz_yaw"]) if i not in replaced]
    indirect, density = bake(source, p, read_glb)
    # Large meshes cut into parts, culled one by one (reorders their triangles).
    vertices = np.concatenate(cooker.vertices)
    parts = add_parts(cooker.meshes, vertices, cooker.indices)
    cooker.meshes, vertices, cooker.indices, parts = slim_village(cooker.meshes, vertices, cooker.indices, parts)
    cooker.vertex_count = len(vertices)
    sections = [
        (b"MESH", b"".join(cooker.meshes), len(cooker.meshes)),
        (b"VERT", vertices.tobytes(), cooker.vertex_count),
        (b"INDX", bytes(cooker.indices), len(cooker.indices)),
        (b"PART", b"".join(parts), len(parts)),
        (b"MODL", b"".join(models), len(models)),
        (b"INST", b"".join(struct.pack("<I5fiI", *i, 0) for i in instances), len(instances)),
        (b"CLUS", b"".join(struct.pack("<Ifi", *c) for c in clusters), len(clusters)),
        (b"CIRC", b"".join(struct.pack("<3f", *c) for c in col["circles_xz_r"]), len(col["circles_xz_r"])),
        (b"BOXS", b"".join(struct.pack("<5f", *b) for b in boxes), len(boxes)),
        (b"OCCL", b"".join(struct.pack("<7f", *o["center"], o["yaw"], *o["size"]) for o in p["occluders"]),
         len(p["occluders"])),
        (b"META", meta, 17),
        (b"ROOM", rooms, len(p.get("interiors", []))),
        (b"IBOX", b"".join(struct.pack("<5f", *b) for b in inner), len(inner)),
        (b"GRID", grids(p, water_points, water_tris), 1),
        (b"LEVL", *storeys(p.get("interiors", []))),
        (b"DIST", field(cooker.solid, models, instances,
                        {index[r[k]["module"], r[k]["instance"]] for r in p.get("interiors", []) for k in ("door", "backs")}), 1),
        (b"SOLV", voxels(cooker.solid, models, instances,
                        {index[r[k]["module"], r[k]["instance"]] for r in p.get("interiors", []) for k in ("door", "backs")}), 1),
        (b"SMOK", b"".join(struct.pack("<3f", *s) for s in p["smoke"]), len(p["smoke"])),
        (b"TALB", texture(tool, layers("albedo.png"), 6, True, preset), 16),
        (b"TNRM", texture(tool, layers("normal.png"), 5, False, preset), 16),
        (b"TORM", texture(tool, layers("orm.png"), 6, False, preset), 16),
        (b"GIVL", indirect, 1),
        (b"LAMP", lamps(density, lights, half), 1),
        (b"HALO", b"".join(struct.pack("<4f", *h) for h in p["halos"]), len(p["halos"])),
        (b"TFOL", texture(tool, [Image.open(textures / "foliage.png").convert("RGBA")], 5, True, preset, True), 1),
    ]
    # Full then lean: distance factors and number of houses kept detailed.
    tiers = p.get("tiers", {})
    packed = b""
    for name in ("full", "lean"):
        t = tiers.get(name, {})
        houses = t.get("max_detailed_houses")
        packed += struct.pack("<2fI", t.get("lod_scale", 1.0), t.get("sight_scale", 1.0),
                              0xFFFFFFFF if houses is None else houses)
    sections.append((b"TIER", packed, 2))
    header = 12 + 16 * len(sections)
    table, body = b"", bytearray()
    for tag, data, count in sections:
        body += b"\0" * (-(header + len(body)) % 16)
        table += struct.pack("<4s3I", tag, header + len(body), len(data), count)
        body += data
    result.parent.mkdir(parents=True, exist_ok=True)
    result.write_bytes(struct.pack("<4s2I", b"NVIL", 1, len(sections)) + table + body)
    raw_size = result.stat().st_size
    pack_file(result)
    print("village v%d: %d models, %d instances, %d clusters, %d meshes, %d vertices, %.1f MB"
          % (p["version"], len(models), len(instances), len(clusters), len(cooker.meshes), cooker.vertex_count,
             raw_size / 1e6))
    for tag, data, count in sections:
        print("  %s %8.2f MB  %d" % (tag.decode(), len(data) / 1e6, count))


if __name__ == "__main__":
    main()
