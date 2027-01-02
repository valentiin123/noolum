"""What keeps a room from looking like a toy: scanned grain everywhere, quiet
colours, grime and wear in the vertex colour, and small things left about."""

import math

import numpy as np

import kit
from kit import Piece
from mesh import CLAY, FLAT, GLOW, LINEN, METAL, PLANK, THATCH, linear, rot_x, rot_y, rot_z

FLOOR = 0.045
EDGE = 0.24      # longest edge of a triangle, so that stains have somewhere to sit


def edges(a, b, n):
    """Undirected edges of vertices below `n` without repeats, and the edge of
    each input: unique(axis=0) on the sorted pairs, through one integer each."""
    keys, inverse = np.unique(np.minimum(a, b).astype(np.int64) * n + np.maximum(a, b), return_inverse=True)
    return np.stack([keys // n, keys % n], 1), inverse.reshape(-1)


def _split(part):
    """Longest-edge bisection until every edge is short."""
    attrs, idx = [np.asarray(a) for a in part[:6]], part[6]
    for _ in range(8):
        p = attrs[0]
        e = np.stack([np.linalg.norm(p[idx[:, (k + 1) % 3]] - p[idx[:, k]], axis=1) for k in range(3)], 1)
        long = e.max(1) > EDGE
        if not long.any():
            break
        k = e[long].argmax(1)
        tri = idx[long]
        rows = np.arange(len(tri))
        a, b, c = tri[rows, k], tri[rows, (k + 1) % 3], tri[rows, (k + 2) % 3]
        pairs, inverse = edges(a, b, len(p))
        m = len(p) + inverse
        attrs = [np.concatenate([x, (x[pairs[:, 0]] + x[pairs[:, 1]]) / 2]) for x in attrs]
        idx = np.concatenate([idx[~long], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
    return attrs, idx


def _noise(p, size, seed):
    """Value noise in [0, 1]."""
    q = p / size + seed * 17.13
    i = np.floor(q)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = 0
    sides = (1 - f).T, f.T
    for corner in range(8):
        o = [(corner >> a) & 1 for a in range(3)]
        h = np.modf(np.abs(np.sin((i + np.array(o)) @ [127.1, 311.7, 74.7]) * 43758.5453))[0]
        out = out + h * (sides[o[0]][0] * sides[o[1]][1] * sides[o[2]][2])
    return out


def age(piece, hx, hz, door, lamps):
    fires = [q for q, _, power in lamps if power >= 1.5]
    for mesh in (piece.o, piece.f):
        for i, part in enumerate(mesh.parts):
            (p, n, t, uv, c, uv2), idx = _split(part)
            layer = int(uv2[0, 0])
            c, uv, uv2 = c.copy(), uv.copy(), uv2.copy()
            if mesh is piece.o and layer == GLOW:
                mesh.parts[i] = (p, n, t, uv, c, uv2, idx)
                continue
            rgb = c[:, :3]
            if mesh is piece.o and layer == FLAT:  # plain paint becomes scanned grain
                uv2[:, 0] = CLAY
                axis = np.abs(n).argmax(1)
                uv = np.where((axis == 1)[:, None], p[:, [0, 2]], np.where((axis == 0)[:, None], p[:, [2, 1]],
                                                                          p[:, [0, 1]])) / 0.3
                rgb = rgb * 1.25
            lum = (rgb @ [0.3, 0.59, 0.11])[:, None]
            rgb = (rgb + (lum - rgb) * 0.34) * 0.94
            mottle = 0.78 + 0.3 * _noise(p, 0.34, 1) + 0.16 * _noise(p, 0.085, 2) + 0.08 * _noise(p, 0.022, 3) - 0.08
            # the finish of a wall is kept up: it must not read as a weathered facade
            wall = (np.abs(n[:, 1]) < 0.5) & ((np.abs(np.abs(p[:, 0]) - hx) < 0.06) | (np.abs(np.abs(p[:, 2]) - hz) < 0.06))
            mottle = np.where(wall, 1 + (mottle - 1) * 0.35, mottle)
            rgb = rgb * mottle[:, None]
            stain = np.clip((_noise(p, 0.17, 4) - 0.66) * 4.5, 0, 1)[:, None] * np.where(wall, 0.15, 1)[:, None]
            rgb = rgb * (1 - stain * [0.22, 0.3, 0.4])
            upright = np.abs(n[:, 1]) < 0.7
            damp = np.exp(-np.maximum(p[:, 1] - FLOOR, 0) / 0.16) * (0.55 + 0.9 * _noise(p, 0.12, 5))
            rgb = rgb * (1 - 0.3 * np.clip(damp, 0, 1) * upright)[:, None]
            corner = np.maximum(np.abs(p[:, 0]) - (hx - 0.22), 0) / 0.22 + np.maximum(np.abs(p[:, 2]) - (hz - 0.22), 0) / 0.22
            rgb = rgb * (1 - 0.14 * np.clip(corner, 0, 1.6))[:, None]
            floor = (n[:, 1] > 0.8) & (p[:, 1] < FLOOR + 0.02)
            path = np.exp(-((p[:, 0] - door[0] * 0.6) ** 2 / 0.16 + np.maximum(-p[:, 2], 0) ** 2 / 0.5))
            rgb = np.where(floor[:, None], rgb * (0.86 + 0.26 * path * _noise(p, 0.06, 6) * 2)[:, None], rgb)
            for q in fires:  # soot above and around a fire
                d = np.hypot(p[:, 0] - q[0], p[:, 2] - q[2] + 0.2)
                soot = np.exp(-d ** 2 / 0.09) * np.clip((p[:, 1] - q[1] - 0.1) / 0.3, 0, 1)
                rgb = rgb * (1 - 0.55 * soot * (0.5 + _noise(p, 0.07, 7)))[:, None]
            c[:, :3] = np.clip(rgb, 0, 1)
            mesh.parts[i] = (p, n, t, uv, c, uv2, idx)


# ---- things left about ---------------------------------------------------

def _cup(q, rng):
    col = linear(rng.choice(["#8a5a42", "#a89a86", "#6e6a62", "#b08a60"]))
    q.o.lathe([(0.001, 0), (0.019, 0), (0.023, 0.046), (0.0195, 0.046), (0.017, 0.008), (0.001, 0.008)], (0, 0, 0), CLAY,
              col, 14)
    q.o.tube([(0.021, 0.036, 0), (0.035, 0.025, 0), (0.021, 0.011, 0)], 0.004, CLAY, col, 6)


def _bottle(q, rng):
    col = linear(rng.choice(["#3f5a46", "#5a4330", "#46525a"]))
    q.o.lathe([(0.001, 0), (0.022, 0), (0.024, 0.065), (0.008, 0.09), (0.008, 0.11), (0.001, 0.11)], (0, 0, 0), METAL,
              col, 14)
    q.o.lathe([(0.001, 0.108), (0.007, 0.108), (0.009, 0.124), (0.001, 0.124)], (0, 0, 0), PLANK, linear("#a8845c"), 10)


def _bowl(q, rng):
    q.o.lathe([(0.001, 0), (0.022, 0.001), (0.043, 0.026), (0.038, 0.027), (0.02, 0.008), (0.001, 0.007)], (0, 0, 0), CLAY,
              linear(rng.choice(["#9a7a5a", "#b5a48c", "#7a5a48"])), 18)
    for _ in range(rng.randrange(5)):
        q.o.ball((rng.uniform(-0.014, 0.014), 0.014, rng.uniform(-0.014, 0.014)), 0.008, CLAY, linear("#8a6a35"), 4, 7)


def _spoon(q, rng):
    wood = rng.random() < 0.6
    col, layer = (linear("#8a6244"), PLANK) if wood else (linear("#77767a"), METAL)
    q.o.tube([(-0.045, 0.004, 0), (0.025, 0.004, 0)], 0.004, layer, col, 6)
    q.o.ball((0.037, 0.005, 0), (0.016, 0.005, 0.011), layer, col, 4, 10)


def _rag(q, rng):
    col = linear(rng.choice(["#a89c86", "#8c7a68", "#7d6a5c", "#9a8a6a"]))
    n, a, b = 6, rng.uniform(0, 6), rng.uniform(0, 6)
    pts = [[((i / n - 0.5) * 0.1 * (1 + 0.12 * math.sin(j * 2 + a)),
             0.004 + 0.008 * abs(math.sin(i * 1.7 + a) * math.sin(j * 1.3 + b)),
             (j / n - 0.5) * 0.075 * (1 + 0.15 * math.sin(i * 3 + b))) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            q.o.quad(pts[j][i], pts[j + 1][i], pts[j + 1][i + 1], pts[j][i + 1], LINEN, col)


def _papers(q, rng):
    for k in range(rng.randint(1, 3)):
        q.o.box((0.052, 0.0018, 0.07), (rng.uniform(-0.008, 0.008), 0.001 + k * 0.0018, rng.uniform(-0.008, 0.008)), LINEN,
                linear(rng.choice(["#c9bc9c", "#b9aa88", "#d2c7ac"])), rot=rng.uniform(-0.5, 0.5))


def _twine(q, rng):
    q.o.tube([(math.cos(a) * (0.024 - a * 0.0004), 0.005 + a * 0.0006, math.sin(a) * (0.024 - a * 0.0004))
              for a in np.linspace(0, 19, 60)], 0.0045, THATCH, linear("#9a8058"), 5)


THINGS = (_cup, _cup, _bottle, _bowl, _spoon, _spoon, _rag, _rag, _papers, _twine)


def _tops(piece):
    tris = []
    for part in piece.o.parts:
        if part[5][0, 1] < 0:  # turning (Mesh.spin): nothing is left lying on it
            continue
        v = part[0][part[6]]
        normal = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        flat = np.abs(normal[:, 1]) > 0.96 * np.maximum(np.linalg.norm(normal, axis=1), 1e-12)
        tris.append(v[flat & (v[..., 1].max(1) < 0.95) & (v[..., 1].min(1) > FLOOR + 0.1)])
    return np.concatenate(tris)


def _height_at(tris, x, z):
    a, b, c = tris[:, 0], tris[:, 1], tris[:, 2]
    den = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(den) > 1e-9
    den = np.where(ok, den, 1)
    u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / den
    v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / den
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1)
    return float(a[hit, 1].max()) if hit.any() else None


def clutter(room, rng):
    """Small objects on whatever is flat enough, and litter along the walls."""
    p, hx, hz = room.p, room.hx, room.hz
    tris = _tops(p)
    verts = np.concatenate([part[0] for m in (p.o, p.f) for part in m.parts])
    area = np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1)
    placed, want = [], int(10 + 5 * hx * hz)
    flat = tris[:, :, [0, 2]]
    low, high = flat.min(1), flat.max(1)
    for _ in range(want * 60):
        if len(placed) >= want:
            break
        tri = tris[rng.choices(range(len(tris)), weights=area)[0]]
        u, v = rng.random(), rng.random()
        if u + v > 1:
            u, v = 1 - u, 1 - v
        x, y, z = tri[0] + u * (tri[1] - tri[0]) + v * (tri[2] - tri[0])
        if abs(x) > hx - 0.05 or abs(z) > hz - 0.05 or any(math.hypot(x - a, z - b) < 0.095 for a, b in placed):
            continue
        r = 0.042
        # only the triangles whose box reaches the five probes (1 mm to spare)
        close = tris[(low[:, 0] <= x + r + 0.001) & (high[:, 0] >= x - r - 0.001)
                     & (low[:, 1] <= z + r + 0.001) & (high[:, 1] >= z - r - 0.001)]
        heights = [_height_at(close, x + dx, z + dz) for dx, dz in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r))]
        if any(h is None or abs(h - y) > 0.004 for h in heights):
            continue
        near = np.hypot(verts[:, 0] - x, verts[:, 2] - z) < r + 0.008
        if (near & (verts[:, 1] > y + 0.005) & (verts[:, 1] < y + 0.13)).any():
            continue
        q = Piece()
        rng.choice(THINGS)(q, rng)
        p.stamp(q, (float(x), float(y), float(z)), rng.uniform(0, math.tau))
        placed.append((x, z))
    # straw, chips, crumbs and pebbles that the broom missed, mostly by the walls
    for _ in range(int(60 + 40 * hx * hz)):
        x, z = rng.uniform(-hx + 0.03, hx - 0.03), rng.uniform(-hz + 0.03, hz - 0.03)
        if rng.random() < 0.75:
            if rng.random() < 0.5:
                x = math.copysign(hx - abs(rng.gauss(0.04, 0.07)), x)
            else:
                z = math.copysign(hz - abs(rng.gauss(0.04, 0.07)), z)
        kind, yaw = rng.random(), rng.uniform(0, math.tau)
        if kind < 0.5:
            d = np.array([math.cos(yaw), 0, math.sin(yaw)]) * rng.uniform(0.012, 0.035)
            at = np.array([x, FLOOR + 0.0025, z])
            p.o.tube([at - d, at + d * 0.2 + [0, 0.002, 0], at + d], 0.0022, THATCH, linear("#a58a52") * rng.uniform(0.6, 1.1), 4)
        elif kind < 0.8:
            p.o.box((rng.uniform(0.008, 0.028), 0.004, rng.uniform(0.005, 0.012)), (x, FLOOR + 0.002, z), PLANK,
                    linear("#8a6a48") * rng.uniform(0.6, 1.3), rot=yaw)
        else:
            s = rng.uniform(0.004, 0.009)
            p.o.ball((x, FLOOR + s * 0.4, z), (s, s * 0.6, s * 0.8), CLAY, linear("#7a6a58") * rng.uniform(0.6, 1.3), 3, 6)
