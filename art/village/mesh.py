"""Mesh building for the village: primitives, baked light and a small glTF writer.

Y is up, a house front faces +Z. Colours are given as sRGB hex and stored linear.
UVs are in metres divided by the texture's repeat length.
"""

import json
import math
import struct

import numpy as np

# Layers of the texture array (order = slot in the 4x4 sheet).
PLASTER, STONE, COBBLE, CLAY, PLANK, BRICK, LINEN, METAL, SOIL, FLAG, BARK, RUBBLE, FLAT, GRASS, THATCH, MOSS = range(16)
GLOW = 100  # self lit: lantern glass, jars
GLASS = 101  # window panes: reflective by day, lit at night
INTERIOR = 102  # room behind a recessed window: dim by day, warm at night if bright
REPEAT = [1.6, 1.4, 1.7, 0.9, 1.1, 1.0, 0.6, 0.8, 2.2, 2.0, 0.9, 1.7, 1.0, 2.6, 0.8, 0.7]


def linear(colour):
    if isinstance(colour, str):
        c = np.array([int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)])
        return np.where(c < 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.asarray(colour, float)


def rot_y(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rot_x(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def norm(v):
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-9)


SMOOTH = True  # off while far levels and the horizon are built


def segments(sides, radius):
    """Sides a round needs so that no facet shows: the chord strays less than
    2 mm from the circle. Callers that ask for fewer than six sides (far
    levels, square lanterns, wires) keep what they ask for."""
    if not SMOOTH or sides < 6 or not 0.025 < radius < 0.7:
        return sides
    return max(sides, min(24, math.ceil(math.pi / math.acos(max(1 - 0.002 / radius, -1.0)))))


def rounded(points, radii):
    """Catmull-Rom through a bent path, one extra point per segment."""
    d = norm(np.diff(points, axis=0))
    if not 3 <= len(points) <= 9 or np.sum(d[1:] * d[:-1], axis=1).min() > 0.985:
        return points, radii
    q = np.concatenate([[2 * points[0] - points[1]], points, [2 * points[-1] - points[-2]]])
    mid = (-q[:-3] + 9 * q[1:-2] + 9 * q[2:-1] - q[3:]) / 16
    out = np.empty((len(points) * 2 - 1, 3))
    out[::2], out[1::2] = points, mid
    r = np.empty(len(out))
    r[::2], r[1::2] = radii, (radii[:-1] + radii[1:]) / 2
    return out, r


SPIN = 256  # baked opaque UV2.x = layer + SPIN * turning part


class Mesh:
    """A bag of triangle soups; `extra` is (layer, sway) in UV2 for the shaders."""

    def __init__(self):
        self.parts = []  # (P, N, T, UV, C, UV2, I)

    def add(self, p, n, t, uv, colour, layer, idx, sway=0.0):
        p = np.asarray(p, float)
        count = len(p)
        if not count:
            return
        n = np.broadcast_to(np.asarray(n, float), (count, 3))
        t = np.broadcast_to(np.asarray(t, float), (count, 3))
        c = np.ones((count, 4))
        c[:, :3] = colour
        uv2 = np.zeros((count, 2))
        uv2[:, 0] = layer
        uv2[:, 1] = sway
        self.parts.append((p, norm(n), norm(t), np.asarray(uv, float), c, uv2, np.asarray(idx, int)))

    def stamp(self, other, pos=(0, 0, 0), rot=None, scale=1.0):
        """Instance a kit module."""
        r = np.eye(3) if rot is None else (rot_y(rot) if np.isscalar(rot) else rot)
        pos = np.asarray(pos, float)
        for p, n, t, uv, c, uv2, i in other.parts:
            self.parts.append(((p * scale) @ r.T + pos, n @ r.T, t @ r.T, uv, c.copy(), uv2, i))

    def arrays(self):
        if not self.parts:
            return None
        out = [np.concatenate([part[k] for part in self.parts]) for k in range(6)]
        offset = 0
        idx = []
        for part in self.parts:
            idx.append(part[6] + offset)
            offset += len(part[0])
        out.append(np.concatenate(idx))
        return out

    def triangles(self):
        return sum(len(p[6]) for p in self.parts)

    # ---- primitives -----------------------------------------------------

    def spin(self, part, start=0):
        """Names the turning part (`spin_part`, Scene.metal) of all that was added
        since `start`. Opaque meshes only."""
        for *_, uv2, _ in self.parts[start:]:
            uv2[:, 1] = -part  # negative: a sway is never mistaken for a part

    def quad(self, a, b, c, d, layer, colour, seg=0.0, sway=0.0, uv=None, normal=None, uv_off=(0, 0)):
        """Planar quad a-b (bottom) c-d (top), counter clockwise seen from the front.
        `sway` may be a pair (bottom, top)."""
        a, b, c, d = (np.asarray(v, float) for v in (a, b, c, d))
        w = max(np.linalg.norm(b - a), np.linalg.norm(c - d))
        h = max(np.linalg.norm(d - a), np.linalg.norm(c - b))
        nu = max(1, int(math.ceil(w / seg))) if seg else 1
        nv = max(1, int(math.ceil(h / seg))) if seg else 1
        u = np.linspace(0, 1, nu + 1)[None, :, None]
        v = np.linspace(0, 1, nv + 1)[:, None, None]
        p = (a * (1 - u) + b * u) * (1 - v) + (d * (1 - u) + c * u) * v
        if normal is None:
            normal = np.cross(b - a, d - a)
            if np.linalg.norm(normal) < 1e-9:
                normal = np.cross(c - a, d - a)
        tan = b - a
        if uv is None:
            rep = REPEAT[layer] if layer < len(REPEAT) else 1.0
            tex = np.stack([u[0, :, 0] * w / rep + uv_off[0] + 0 * v[:, :, 0],
                            (1 - v[:, :, 0]) * h / rep + uv_off[1] + 0 * u[:, :, 0]], -1)
        else:  # uv = (u0, v0, u1, v1) rectangle in an atlas, v0 is the top
            tex = np.stack([uv[0] + (uv[2] - uv[0]) * u[0, :, 0] + 0 * v[:, :, 0],
                            uv[3] + (uv[1] - uv[3]) * v[:, :, 0] + 0 * u[:, :, 0]], -1)
        base = np.arange(nv * (nu + 1) + nu + 1).reshape(nv + 1, nu + 1)
        i00, i10, i11, i01 = base[:-1, :-1], base[:-1, 1:], base[1:, 1:], base[1:, :-1]
        idx = np.concatenate([np.stack([i00, i10, i11], -1).reshape(-1, 3),
                              np.stack([i00, i11, i01], -1).reshape(-1, 3)])
        sw = sway
        if isinstance(sway, tuple):
            sw = (sway[0] + (sway[1] - sway[0]) * v[:, :, 0] + 0 * u[:, :, 0]).reshape(-1)
        self.add(p.reshape(-1, 3), normal, tan, tex.reshape(-1, 2), colour, layer, idx, sw)

    def tri(self, a, b, c, layer, colour, seg=0.0):
        a, b, c = (np.asarray(v, float) for v in (a, b, c))
        n = max(1, int(math.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - a)) / seg))) if seg else 1
        pts, ids = [], {}
        for j in range(n + 1):
            for i in range(n + 1 - j):
                ids[i, j] = len(pts)
                pts.append(a + (b - a) * i / n + (c - a) * j / n)
        idx = []
        for j in range(n):
            for i in range(n - j):
                idx.append((ids[i, j], ids[i + 1, j], ids[i, j + 1]))
                if i + j < n - 1:
                    idx.append((ids[i + 1, j], ids[i + 1, j + 1], ids[i, j + 1]))
        normal = np.cross(b - a, c - a)
        tan = norm(b - a)
        bit = norm(np.cross(normal, tan))
        p = np.array(pts)
        rep = REPEAT[layer] if layer < len(REPEAT) else 1.0
        uv = np.stack([(p - a) @ tan / rep, -((p - a) @ bit) / rep], -1)
        self.add(p, normal, tan, uv, colour, layer, idx)

    def box(self, size, at, layer, colour, bevel=0.0, rot=None, seg=0.0, skip=()):
        """Box centred on `at`; faces in `skip` ('-y', ...) are left open.
        A bevel chamfers the edges so that they catch the light."""
        sx, sy, sz = (s / 2 for s in size)
        b = min(bevel, sx * 0.9, sy * 0.9, sz * 0.9)
        half = np.array([sx, sy, sz])
        r = np.eye(3) if rot is None else (rot_y(rot) if np.isscalar(rot) else rot)
        at = np.asarray(at, float)
        m = Mesh()
        axes = {"+x": (0, 1), "-x": (0, -1), "+y": (1, 1), "-y": (1, -1), "+z": (2, 1), "-z": (2, -1)}
        u_axis = {0: 2, 1: 0, 2: 0}
        v_axis = {0: 1, 1: 2, 2: 1}
        uv_off = (abs(at[0] * 0.37 + at[2] * 0.61) % 1, abs(at[1] * 0.53 + at[0] * 0.29) % 1)
        if b > 0 and not seg:
            self._chamfered(half, b, at, r, layer, colour, uv_off, skip)
            return
        for name, (ax, sign) in axes.items():
            if name in skip:
                continue
            ua, va = u_axis[ax], v_axis[ax]
            n = np.zeros(3)
            n[ax] = sign
            # Keep u x v = n.
            us = 1.0
            if np.cross(np.eye(3)[ua], np.eye(3)[va])[ax] * sign < 0:
                us = -1.0

            def corner(i, j):
                p = np.zeros(3)
                p[ax] = sign * half[ax]
                p[ua] = i * us * (half[ua] - b)
                p[va] = j * (half[va] - b)
                return p

            m.quad(corner(-1, -1), corner(1, -1), corner(1, 1), corner(-1, 1), layer, colour, seg, uv_off=uv_off, normal=n)
        if b > 0:
            for ax in range(3):  # edges parallel to ax
                o1, o2 = [k for k in range(3) if k != ax]
                for s1 in (-1, 1):
                    for s2 in (-1, 1):
                        if "-+"[s1 > 0] + "xyz"[o1] in skip or "-+"[s2 > 0] + "xyz"[o2] in skip:
                            continue

                        def pt(t, first):
                            p = np.zeros(3)
                            p[ax] = t * (half[ax] - b)
                            p[o1] = s1 * (half[o1] if first else half[o1] - b)
                            p[o2] = s2 * (half[o2] - b if first else half[o2])
                            return p

                        n = np.zeros(3)
                        n[o1], n[o2] = s1, s2
                        m.quad(pt(-1, True), pt(1, True), pt(1, False), pt(-1, False), layer, colour, seg, uv_off=uv_off, normal=n)
            for s in np.array(np.meshgrid([-1, 1], [-1, 1], [-1, 1])).T.reshape(-1, 3):
                if any("-+"[int(s[k] > 0)] + "xyz"[k] in skip for k in range(3)):
                    continue
                pts = []
                for ax in range(3):
                    p = s * (half - b)
                    p[ax] = s[ax] * half[ax]
                    pts.append(p)
                m.add(pts, s, (1, 0, -1), [(0, 0), (0.05, 0), (0, 0.05)], colour, layer, [(0, 1, 2)])
        self.stamp(m, at, r)

    def _chamfered(self, half, b, at, r, layer, colour, uv_off, skip):
        """Bevelled box with 24 vertices: the chamfers borrow the vertices of
        the faces, so normals roll over the edge (four times lighter than
        separate strips, and softer)."""
        rep = REPEAT[layer] if layer < len(REPEAT) else 1.0
        pts, nrm, uvs, ids = [], [], [], {}
        for ax in range(3):
            for sign in (-1, 1):
                ua, va = (2, 1) if ax == 0 else (0, 2) if ax == 1 else (0, 1)
                for i in (-1, 1):
                    for j in (-1, 1):
                        s = [0, 0, 0]
                        s[ax], s[ua], s[va] = sign, i, j
                        q = [s[k] * (half[k] - b) for k in range(3)]
                        q[ax] = sign * half[ax]
                        ids[ax, tuple(s)] = len(pts)
                        pts.append(q)
                        nrm.append([sign if k == ax else 0 for k in range(3)])
                        uvs.append(((q[ua] + half[ua]) / rep + uv_off[0], (half[va] - q[va]) / rep + uv_off[1]))
        closed = {(("xyz".index(n[1])), 1 if n[0] == "+" else -1) for n in skip}
        idx = []
        for ax in range(3):  # faces
            for sign in (-1, 1):
                if (ax, sign) not in closed:
                    k = ids[ax, tuple(sign if a == ax else -1 for a in range(3))]
                    idx += [(k, k + 1, k + 3), (k, k + 3, k + 2)]
        for ax in range(3):  # edges parallel to ax
            o1, o2 = [k for k in range(3) if k != ax]
            for s1 in (-1, 1):
                for s2 in (-1, 1):
                    if (o1, s1) in closed or (o2, s2) in closed:
                        continue
                    a, c = [0, 0, 0], [0, 0, 0]
                    a[ax], a[o1], a[o2] = -1, s1, s2
                    c[ax], c[o1], c[o2] = 1, s1, s2
                    a, c = tuple(a), tuple(c)
                    idx += [(ids[o1, a], ids[o1, c], ids[o2, c]), (ids[o1, a], ids[o2, c], ids[o2, a])]
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    s = (sx, sy, sz)
                    if not any((k, s[k]) in closed for k in range(3)):
                        idx.append((ids[0, s], ids[1, s], ids[2, s]))
        pts, nrm = np.array(pts) @ r.T + at, np.array(nrm, float) @ r.T
        # only the vertices some triangle uses
        used, remap = np.unique(np.array(idx), return_inverse=True)
        self.add(pts[used], nrm[used], r @ [1.0, 0, 0], np.array(uvs)[used], colour, layer, remap.reshape(-1, 3))

    def lathe(self, profile, at, layer, colour, sides=10, rot=None, sway=0.0, uv_rect=None):
        """Revolve [(radius, height), ...] around Y."""
        prof = np.asarray(profile, float)
        sides = segments(sides, float(prof[:, 0].max()))
        # Profile normals: shared between two bands unless they meet at a real crease.
        seg = norm(np.stack([np.diff(prof[:, 1]), -np.diff(prof[:, 0])], 1) + 1e-12)
        ends = []
        for k in range(len(seg)):
            pair = []
            for other in (k - 1, k + 1):
                soft = sides >= 6 and 0 <= other < len(seg) and seg[k] @ seg[other] > 0.77  # 40 degrees
                pair.append(norm(seg[k] + seg[other]) if soft else seg[k])
            ends.append(pair)
        ang = np.linspace(0, math.tau, sides + 1)
        ca, sa = np.cos(ang), np.sin(ang)
        p, n, t, uv, idx = [], [], [], [], []
        rep = REPEAT[layer] if layer < len(REPEAT) else 1.0
        length = 0.0
        row = sides + 1
        # One band per profile segment keeps creases sharp.
        for k in range(len(prof) - 1):
            (r0, y0), (r1, y1) = prof[k], prof[k + 1]
            dr, dy = r1 - r0, y1 - y0
            step = math.hypot(dr, dy)
            base = len(p)
            for (r, y, v), e in zip(((r0, y0, length), (r1, y1, length + step)), ends[k]):
                for i in range(row):
                    p.append((r * ca[i], y, r * sa[i]))
                    n.append((e[0] * ca[i], e[1], e[0] * sa[i]))
                    t.append((-sa[i], 0, ca[i]))
                    uv.append((ang[i] * max(max(prof[:, 0]), 0.05) / rep, -v / rep))
            length += step
            for i in range(sides):
                a, b, c, d = base + i, base + i + 1, base + row + i + 1, base + row + i
                idx += [(a, b, c), (a, c, d)]
        r = np.eye(3) if rot is None else (rot_y(rot) if np.isscalar(rot) else rot)
        m = Mesh()
        if uv_rect:
            uv = [((uv_rect[0] + uv_rect[2]) / 2, (uv_rect[1] + uv_rect[3]) / 2)] * len(p)
        m.add(p, n, t, uv, colour, layer, idx, sway)
        self.stamp(m, at, r)

    def tube(self, points, radius, layer, colour, sides=6, sway=0.0):
        pts = np.asarray(points, float)
        radii = np.broadcast_to(np.asarray(radius, float), (len(pts),))
        if sides >= 5 and SMOOTH:
            pts, radii = rounded(pts, radii)
        sides = segments(sides, float(radii.max()))
        d = np.gradient(pts, axis=0)
        d = norm(d)
        up = np.where(np.abs(d[:, 1:2]) > 0.93, np.array([[1.0, 0, 0]]), np.array([[0, 1.0, 0]]))
        x = norm(np.cross(up, d))
        for i in range(1, len(x)):  # carried along the path: a bend never twists the tube
            carried = x[i - 1] - d[i] * (x[i - 1] @ d[i])
            if carried @ carried > 0.04:
                x[i] = carried / np.linalg.norm(carried)
        y = np.cross(d, x)
        ang = np.linspace(0, math.tau, sides + 1)
        nrm = x[:, None, :] * np.cos(ang)[None, :, None] + y[:, None, :] * np.sin(ang)[None, :, None]
        p = pts[:, None, :] + nrm * radii[:, None, None]
        length = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        rep = REPEAT[layer] if layer < len(REPEAT) else 1.0
        uv = np.stack([np.tile(ang * radii.max() / rep, (len(pts), 1)), np.tile(length[:, None] / rep, (1, sides + 1))], -1)
        base = np.arange(len(pts) * (sides + 1)).reshape(len(pts), sides + 1)
        a, b, c, e = base[:-1, :-1], base[:-1, 1:], base[1:, 1:], base[1:, :-1]
        idx = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, e], -1).reshape(-1, 3)])
        tan = np.repeat(d[:, None, :], sides + 1, axis=1)
        self.add(p.reshape(-1, 3), nrm.reshape(-1, 3), tan.reshape(-1, 3), uv.reshape(-1, 2), colour, layer, idx, sway)

    def ball(self, at, radii, layer, colour, rings=5, sides=8, sway=0.0, uv_rect=None):
        radii = np.broadcast_to(np.asarray(radii, float), (3,))
        if sides >= 6 and rings >= 3:
            wanted = segments(sides, float(radii.max()))
            rings = max(rings, round(rings * wanted / sides))
            sides = wanted
        th = np.linspace(-math.pi / 2, math.pi / 2, rings + 1)
        ph = np.linspace(0, math.tau, sides + 1)
        n = np.stack([np.cos(th)[:, None] * np.cos(ph)[None], np.sin(th)[:, None] * np.ones((1, sides + 1)),
                      np.cos(th)[:, None] * np.sin(ph)[None]], -1)
        p = n * radii + np.asarray(at, float)
        uv = np.stack([np.tile(ph / math.tau, (rings + 1, 1)), np.tile((th / math.pi)[:, None], (1, sides + 1))], -1)
        if uv_rect:
            uv = np.full(uv.shape, 0.0) + [(uv_rect[0] + uv_rect[2]) / 2, (uv_rect[1] + uv_rect[3]) / 2]
        base = np.arange((rings + 1) * (sides + 1)).reshape(rings + 1, sides + 1)
        a, b, c, d = base[:-1, :-1], base[:-1, 1:], base[1:, 1:], base[1:, :-1]
        idx = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
        self.add(p.reshape(-1, 3), (n / radii).reshape(-1, 3), np.cross([0, 1, 0.001], n).reshape(-1, 3),
                 uv.reshape(-1, 2), colour, layer, idx, sway)


# ---- baked light ------------------------------------------------------------

class Occlusion:
    """Coarse voxel copy of the opaque scene, for ambient occlusion per vertex."""

    CELL = 0.16
    floor = -0.02  # below this height everything counts as ground

    def __init__(self, meshes, half=28.0, height=12.0):
        self.origin = np.array([-half, -0.4, -half])
        self.dims = np.ceil(np.array([2 * half, height, 2 * half]) / self.CELL).astype(int)
        self.grid = np.zeros(self.dims, bool)
        rng = np.random.default_rng(1)
        for m in meshes:
            a = m.arrays()
            if a is None:
                continue
            p, idx = a[0], a[6]
            t0, t1, t2 = p[idx[:, 0]], p[idx[:, 1]], p[idx[:, 2]]
            area = np.linalg.norm(np.cross(t1 - t0, t2 - t0), axis=1) / 2
            count = np.minimum((area / (self.CELL * self.CELL) * 3).astype(int) + 1, 400)
            which = np.repeat(np.arange(len(idx)), count)
            r = rng.random((len(which), 2))
            flip = r.sum(1) > 1
            r[flip] = 1 - r[flip]
            s = t0[which] + (t1 - t0)[which] * r[:, :1] + (t2 - t0)[which] * r[:, 1:]
            self.mark(s)

    def mark(self, points):
        c = ((points - self.origin) / self.CELL).astype(int)
        ok = np.all((c >= 0) & (c < self.dims), axis=1)
        self.grid[tuple(c[ok].T)] = True

    def query(self, points):
        c = ((points - self.origin) / self.CELL).astype(int)
        ok = np.all((c >= 0) & (c < self.dims), axis=1)
        out = np.zeros(len(points), bool)
        out[ok] = self.grid[tuple(c[ok].T)]
        return out

    def ao(self, p, n):
        # every direction of 4096 vertices in one query: the weights are exact in
        # binary, so the sum does not depend on how it is grouped
        if len(p) > 4096:
            return np.concatenate([self.ao(p[i:i + 4096], n[i:i + 4096]) for i in range(0, len(p), 4096)])
        t = norm(np.cross(n, np.where(np.abs(n[:, 1:2]) > 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])))
        b = np.cross(n, t)
        dx, dy, dz, dist = AO_RAYS
        s = (p + n * 0.1)[None] + (t[None] * dx + b[None] * dy + n[None] * dz) * dist
        low = (self.query(s.reshape(-1, 3)) | (s[..., 1].reshape(-1) < self.floor)).reshape(len(AO_WEIGHTS), len(p))
        return np.clip(1.0 - AO_WEIGHTS @ low / AO_WEIGHTS.sum() * 1.25, 0.28, 1.0)


def _ao_rays():
    """dx, dy, dz, distance (each (21, 1, 1)) and weight of the occlusion probes."""
    dirs = [(0, 0, 1)] + [(math.cos(a) * 0.8, math.sin(a) * 0.8, 0.6) for a in np.arange(6) * math.tau / 6]
    rows = [(*d, dist, weight) for dist, weight in ((0.24, 1.0), (0.48, 0.75), (0.95, 0.5)) for d in dirs]
    columns = np.array(rows, float).T
    return tuple(c.reshape(-1, 1, 1) for c in columns[:4]), columns[4]


AO_RAYS, AO_WEIGHTS = _ao_rays()


def lamp_light(p, n, lamps):
    """Warm light received from lanterns and windows, baked into UV2.y."""
    out = np.zeros(len(p))
    for pos, radius, power in lamps:
        d = np.asarray(pos) - p
        dist = np.linalg.norm(d, axis=1)
        near = np.nonzero(dist < radius)[0]
        if not len(near):
            continue
        dn = dist[near]
        facing = np.clip((np.sum(d[near] * n[near], axis=1) / np.maximum(dn, 1e-6)) * 0.75 + 0.35, 0, 1)
        fall = (1 - dn / radius) ** 2
        out[near] += power * fall * facing
    return np.minimum(out, 1.6)


# ---- glTF -------------------------------------------------------------------

def unwrap(p, n, t, uv, c, uv2, idx):
    """Triangles whose texture is squeezed to a point (bevels, plain paint, end
    caps) get a planar projection along their main axis: every surface then
    shows the grain of its material. Adds vertices, never triangles."""
    v, q = p[idx], uv[idx]
    face = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
    area = np.linalg.norm(face, axis=1) / 2
    e1, e2 = q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]
    covered = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2
    bad = np.nonzero((uv2[idx[:, 0], 0] < GLOW) & (covered < 0.04 * area))[0]
    if not len(bad):
        return p, n, t, uv, c, uv2, idx
    corners = idx[bad].reshape(-1)
    axis = np.repeat(np.abs(face[bad]).argmax(1), 3)
    across = np.where(axis == 0, 2, 0)
    up = np.where(axis == 1, 2, 1)
    rows = np.arange(len(corners))
    rep = np.asarray(REPEAT)[uv2[corners, 0].astype(int)]
    new_uv = np.stack([p[corners][rows, across] / rep, -p[corners][rows, up] / rep], 1)
    new_t = t[corners].copy()
    new_t[:, :3] = 0
    new_t[rows, across] = 1
    idx = idx.copy()
    idx[bad] = len(p) + rows.reshape(-1, 3)
    p, n, c, uv2 = (np.concatenate([x, x[corners]]) for x in (p, n, c, uv2))
    return p, n, np.concatenate([t, new_t]), np.concatenate([uv, new_uv]), c, uv2, idx


def bake(mesh, occlusion, lamps, foliage=False):
    """Final arrays. Opaque: UV2 = (layer, lamp). Foliage: UV2 = (sway, lamp)."""
    a = mesh.arrays()
    if a is None:
        return None
    p, n, t, uv, c, uv2, idx = a
    # Make every triangle wind with its normals (counter clockwise from front).
    face = np.cross(p[idx[:, 1]] - p[idx[:, 0]], p[idx[:, 2]] - p[idx[:, 0]])
    wrong = np.sum(face * (n[idx[:, 0]] + n[idx[:, 1]] + n[idx[:, 2]]), axis=1) < 0
    idx = idx.copy()
    idx[wrong] = idx[wrong][:, [0, 2, 1]]
    if not foliage:
        p, n, t, uv, c, uv2, idx = unwrap(p, n, t, uv, c, uv2, idx)
    light = lamp_light(p, n, lamps)
    if not foliage:  # flat and self lit layers ignore uv: drop it so that seams weld
        uv = np.where(np.isin(uv2[:, 0], (GLOW, INTERIOR))[:, None], 0.0, uv)
    if occlusion is not None:
        if foliage:
            c[:, 3] = occlusion.ao(p, np.tile([0.0, 1.0, 0.0], (len(p), 1))) * 0.6 + 0.4
        else:
            c[:, 3] = occlusion.ao(p, n)
    # Opaque meshes have no sway: there it names the turning part (`Mesh.spin`),
    # carried above the layer.
    out2 = np.stack([uv2[:, 1] if foliage else uv2[:, 0] + SPIN * np.round(np.maximum(-uv2[:, 1], 0)), light], -1)
    # Weld identical vertices: smooth surfaces built from separate quads share them again.
    key = np.round(np.concatenate([p * 2000, n * 120, uv * 2000, c * 255, out2 * 100], 1)).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    order = np.argsort(first)
    rank = np.empty_like(order)
    rank[order] = np.arange(len(order))
    keep = first[order]
    idx = rank[inverse.reshape(-1)][idx]
    return p[keep], n[keep], t[keep], uv[keep], c[keep], out2[keep], idx


def write_glb(path, baked):
    p, n, t, uv, c, uv2, idx = baked
    tan = np.ones((len(p), 4))
    tan[:, :3] = t
    attributes = [
        ("POSITION", p.astype("<f4"), 5126, "VEC3", False),
        ("NORMAL", n.astype("<f4"), 5126, "VEC3", False),
        ("TANGENT", tan.astype("<f4"), 5126, "VEC4", False),
        ("TEXCOORD_0", uv.astype("<f4"), 5126, "VEC2", False),
        ("TEXCOORD_1", uv2.astype("<f4"), 5126, "VEC2", False),
        ("COLOR_0", (np.clip(c, 0, 1) * 65535 + 0.5).astype("<u2"), 5123, "VEC4", True),
    ]
    blob = bytearray()
    views, accessors, prim = [], [], {}

    def put(data, ctype, kind, normalized, target):
        raw = data.tobytes()
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(raw), "target": target})
        acc = {"bufferView": len(views) - 1, "componentType": ctype, "count": len(data), "type": kind}
        if normalized:
            acc["normalized"] = True
        blob.extend(raw)
        blob.extend(b"\0" * (-len(blob) % 4))
        accessors.append(acc)
        return len(accessors) - 1

    for name, data, ctype, kind, normalized in attributes:
        prim[name] = put(data, ctype, kind, normalized, 34962)
    accessors[prim["POSITION"]]["min"] = p.min(0).astype("<f4").tolist()
    accessors[prim["POSITION"]]["max"] = p.max(0).astype("<f4").tolist()
    flat = idx.astype("<u4").reshape(-1)
    index = put(flat, 5125, "SCALAR", False, 34963)
    doc = {
        "asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [{"mesh": 0, "name": path.stem}],
        "meshes": [{"primitives": [{"attributes": prim, "indices": index}]}],
        "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accessors,
    }
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 12 + 8 + len(text) + 8 + len(blob)))
        f.write(struct.pack("<I4s", len(text), b"JSON") + text)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)
    return len(idx), len(p), len(blob) + len(idx) * 0
