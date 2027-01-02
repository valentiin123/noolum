"""Modelled vegetation: every leaf, blade and petal is real geometry (two to
four triangles), so nothing reads as a flat picture from close by. All of it goes
in the foliage mesh and samples the solid white cell of the atlas."""

import math
import random

import numpy as np

from mesh import BARK, FLAT, MOSS, STONE, linear, norm, rot_y

SOLID = (0.375, 0.625)  # centre of atlas cell 9
PETAL = (0.75, 0.25)  # from the leaf cell (8) to its copy (15), for petals: `village_flower` in Scene.metal
GREENS = ["#6f9d4c", "#85ad55", "#5c8a4e", "#9cbb5e", "#7aa46a"]
PETALS = ["#f29ab5", "#fff0dc", "#ffd45e", "#b9a2ec", "#ff9d7c"]


def _rng(rng):
    return np.random.default_rng(rng.randrange(1 << 30))


def leaves(m, base, axis, up, length, width, colours, sway=0.12, fold=0.18, shift=(0.0, 0.0)):
    """Many folded leaves at once. base/axis/up: (n,3); length/width: (n,)."""
    base, axis, up = (np.asarray(v, float) for v in (base, axis, up))
    n = len(base)
    if not n:
        return
    axis = norm(axis)
    side = norm(np.cross(axis, up))
    nrm = norm(np.cross(side, axis))
    nrm[nrm[:, 1] < 0] *= -1
    L, W = np.asarray(length, float)[:, None], np.asarray(width, float)[:, None]
    half = side * W * 0.62
    lift = nrm * W * fold * 1.5
    tip = base + axis * L
    pts = np.stack([base - half, base + half + lift, tip + half, tip - half + lift], 1)
    col = np.repeat(np.asarray(colours, float)[:, None, :], 4, 1) * np.array([0.74, 0.84, 1.18, 1.08])[None, :, None]
    offs = np.arange(n)[:, None, None] * 4
    idx = (np.array([(0, 1, 2), (0, 2, 3)])[None] + offs).reshape(-1, 3)
    normals = norm(np.repeat(nrm[:, None, :], 4, 1) + [0, 0.35, 0])
    uv = np.tile(np.array([(0.004, 0.746), (0.246, 0.746), (0.246, 0.504), (0.004, 0.504)]), (n, 1)) + shift
    m.add(pts.reshape(-1, 3), normals.reshape(-1, 3), np.repeat(side[:, None], 4, 1).reshape(-1, 3),
          uv, col.reshape(-1, 3), FLAT, idx, np.tile(np.array([0.3, 0.6, 1.0, 1.0]) * sway, n))


def palette(g, n, colours, jitter=0.14):
    base = np.array([linear(c) for c in colours])
    return base[g.integers(0, len(base), n)] * g.uniform(1 - jitter, 1 + jitter, (n, 1))


def blob(m, rng, centre, radii, count, size, colours=GREENS, sway=0.2, shade=True):
    """A leafy volume: leaves on a lumpy ellipsoid, darker underneath."""
    g = _rng(rng)
    d = norm(g.normal(size=(count, 3)))
    r = np.asarray(radii, float) * g.uniform(0.62, 1.0, (count, 1))
    pos = np.asarray(centre, float) + d * r
    axis = norm(np.cross(d, g.normal(size=(count, 3))) + d * 0.35 - [0, 0.45, 0])
    col = palette(g, count, colours)
    if shade:
        col = col * (0.62 + 0.55 * (d[:, 1:2] * 0.5 + 0.5))
    s = size * g.uniform(0.75, 1.25, count)
    leaves(m, pos - axis * s[:, None] * 0.5, axis, d, s, s * 0.62, col, sway)


def lumps(m, rng, centre, radii, colour, rings=4, sides=8, rough=0.22):
    """An irregular leafy mass, darker underneath (opaque)."""
    g = _rng(rng)
    th = np.linspace(-math.pi / 2, math.pi / 2, rings + 1)
    ph = np.linspace(0, math.tau, sides + 1)[:-1]
    n = np.stack([np.cos(th)[:, None] * np.cos(ph)[None], np.sin(th)[:, None] * np.ones((1, sides)),
                  np.cos(th)[:, None] * np.sin(ph)[None]], -1)
    k = 1.0 + g.uniform(-rough, rough, (rings + 1, sides, 1))
    k[0], k[-1] = 1.0, 1.0
    pos = np.asarray(centre, float) + n * np.asarray(radii, float) * k
    shade = (0.55 + 0.6 * (n[:, :, 1:2] * 0.5 + 0.5)) * g.uniform(0.85, 1.15, (rings + 1, sides, 1))
    col = linear(colour) * shade
    base = np.arange((rings + 1) * sides).reshape(rings + 1, sides)
    nxt = np.roll(base, -1, 1)
    a, b, c, d = base[:-1], nxt[:-1], nxt[1:], base[1:]
    idx = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
    m.add(pos.reshape(-1, 3), n.reshape(-1, 3), (1, 0, 0), np.zeros(((rings + 1) * sides, 2)), col.reshape(-1, 3),
          FLAT, idx)


def blades(m, rng, at, count, height, spread, colours=GREENS, sway=0.35, width=0.022):
    """Curved grass blades, three triangles each."""
    g = _rng(rng)
    a = g.uniform(0, math.tau, count)
    r = np.sqrt(g.uniform(0, 1, count)) * spread
    base = np.asarray(at, float) + np.stack([np.cos(a) * r, np.zeros(count) - 0.015, np.sin(a) * r], 1)
    out = np.stack([np.cos(a), np.zeros(count), np.sin(a)], 1)
    h = height * g.uniform(0.55, 1.2, count)
    lean = g.uniform(0.15, 0.65, count)
    side = norm(np.cross(out, [0, 1, 0])) * width * 0.5
    mid = base + out * (h * lean * 0.3)[:, None] + [0, 1, 0] * (h * 0.65)[:, None]
    tip = base + out * (h * lean)[:, None] + [0, 1, 0] * (h * (1.0 - lean * 0.35))[:, None]
    pts = np.stack([base - side, base + side, mid + side * 0.7, mid - side * 0.7, tip], 1)
    col = palette(g, count, colours)[:, None, :] * np.array([0.55, 0.55, 1.0, 1.0, 1.35])[None, :, None]
    idx = (np.array([(0, 1, 2), (0, 2, 3), (3, 2, 4)])[None] + np.arange(count)[:, None, None] * 5).reshape(-1, 3)
    nrm = norm(out * 0.35 + [0, 1, 0])
    m.add(pts.reshape(-1, 3), np.repeat(nrm[:, None], 5, 1).reshape(-1, 3), np.repeat(norm(side)[:, None], 5, 1).reshape(-1, 3),
          np.tile(SOLID, (5 * count, 1)), col.reshape(-1, 3), FLAT, idx, np.tile(np.array([0, 0, 0.6, 0.6, 1]) * sway, count))


def flower(m, rng, at, radius, colour=None, petals=5, stem=True, sway=0.3):
    """A modelled flower head on a stem."""
    at = np.asarray(at, float)
    col = linear(colour or rng.choice(PETALS))
    a = rng.uniform(0, math.tau) + np.arange(petals) * math.tau / petals
    axis = np.stack([np.cos(a), np.full(petals, 0.25), np.sin(a)], 1)
    leaves(m, np.tile(at, (petals, 1)), axis, np.tile([0, 1, 0], (petals, 1)), np.full(petals, radius),
           np.full(petals, radius * 0.85), np.tile(col, (petals, 1)), sway, 0.1, PETAL)
    heart = linear("#e8922e" if col[1] > 0.5 else "#ffd05a")
    a2 = np.arange(3) * math.tau / 3
    leaves(m, np.tile(at + [0, radius * 0.22, 0], (3, 1)), np.stack([np.cos(a2), np.zeros(3), np.sin(a2)], 1),
           np.tile([0, 1, 0], (3, 1)), np.full(3, radius * 0.38), np.full(3, radius * 0.34), np.tile(heart, (3, 1)), sway, shift=PETAL)
    if stem:
        blades(m, rng, (at[0], 0 if at[1] < 0.6 else at[1] - 0.2, at[2]), 1, max(0.05, min(at[1], 0.2)), 0.001,
               ["#5f8a44"], sway, 0.012)


def stalk(m, a, b, width=0.011, colour="#5f8a44"):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    leaves(m, [a], [d], [[0.0, 0.0, 1.0]], [np.linalg.norm(d)], [width], [linear(colour)], 0.0, 0.0)


def flower_patch(m, rng, at, spread, count, height, colour=None):
    at = np.asarray(at, float)
    blades(m, rng, at, int(count * 2.2), height * 0.75, spread)
    colour = colour or rng.choice(PETALS)
    for _ in range(count):
        q = at + [rng.uniform(-spread, spread), height * rng.uniform(0.6, 1.1), rng.uniform(-spread, spread)]
        flower(m, rng, q, rng.uniform(0.032, 0.05), colour, stem=False)
        stalk(m, (q[0], at[1] - 0.02, q[2]), q)


def fern(m, rng, at, size, fronds=7):
    g = _rng(rng)
    at = np.asarray(at, float)
    base, axis, length = [], [], []
    for k in range(fronds):
        a = k * math.tau / fronds + rng.uniform(-0.3, 0.3)
        out = np.array([math.cos(a), 0, math.sin(a)])
        side = np.array([-out[2], 0, out[0]])
        last = at - [0, 0.02, 0]
        for i in range(1, 8):
            t = i / 8
            p = at + out * size * t + [0, size * (1.6 * t - 1.35 * t * t), 0]
            if i % 2:
                stalk(m, last, at + out * size * min(1.0, t + 0.125) + [0, size * (1.6 * min(1.0, t + 0.125) - 1.35 * min(1.0, t + 0.125) ** 2), 0], 0.012, "#5a8243")
                last = at + out * size * min(1.0, t + 0.125) + [0, size * (1.6 * min(1.0, t + 0.125) - 1.35 * min(1.0, t + 0.125) ** 2), 0]
            for s in (-1, 1):
                base.append(p)
                axis.append(side * s + out * 0.7 + [0, 0.15, 0])
                length.append(size * 0.3 * (1 - t * 0.7))
    n = len(base)
    leaves(m, base, axis, np.tile([0, 1, 0], (n, 1)), length, np.array(length) * 0.42,
           palette(g, n, ["#6a9b4d", "#83b05a"]), 0.25)


def broad_leaves(m, rng, at, size, count=7, colours=GREENS):
    """Plantain, hosta, cabbage leaves: a low rosette."""
    g = _rng(rng)
    a = np.arange(count) * 2.4
    axis = np.stack([np.cos(a), g.uniform(0.15, 0.7, count), np.sin(a)], 1)
    s = size * g.uniform(0.7, 1.15, count)
    leaves(m, np.tile(at, (count, 1)), axis, np.tile([0, 1, 0], (count, 1)), s, s * 0.7,
           palette(g, count, colours), 0.08, 0.14)


def ivy(p, rng, at, yaw, width, height, lod=0, bloom=None):
    """Climbing plant on a wall whose outward side is +Z after `yaw`: woody stems
    that branch from the ground, dense small leaves, a few flowers."""
    r = rot_y(yaw)
    foot = np.asarray(at, float)
    g = _rng(rng)
    stems = []
    for k in range(5):
        x0 = rng.uniform(-0.12, 0.12) * width
        x1 = (k / 4 - 0.5) * width * 1.1 + rng.uniform(-0.12, 0.12)
        top = height * rng.uniform(0.55, 1.0) * (1 - 0.25 * abs(k - 2) / 2)
        pts = [foot + r @ [x0 + (x1 - x0) * t ** 1.5 + math.sin(t * 8 + k) * 0.07 * t, t * top, 0.02]
               for t in np.linspace(0, 1, 10)]
        stems.append(np.array(pts))
        if lod == 0:
            p.o.tube(pts, list(np.linspace(0.02, 0.004, 10)), BARK, linear("#8d7a5c"), 4)
    n = int(width * height * (105 if lod == 0 else 22))
    s = np.array(stems)[g.integers(0, 5, n)]
    t = g.uniform(0, 1, n) ** 0.85 * 9
    i = np.minimum(t.astype(int), 8)
    q = s[np.arange(n), i] + (s[np.arange(n), i + 1] - s[np.arange(n), i]) * (t - i)[:, None]
    q = q + np.stack([g.normal(0, 0.085, n), g.normal(0, 0.075, n), np.abs(g.normal(0.012, 0.012, n))], 1) @ r.T
    q[:, 1] = np.maximum(q[:, 1], 0.03)
    axis = np.stack([g.normal(0, 0.7, n), g.normal(-0.6, 0.5, n), g.uniform(0.0, 0.22, n)], 1) @ r.T
    size = g.uniform(0.07, 0.125, n) * (1 if lod == 0 else 2.3) * (1.1 - 0.35 * t / 9)
    col = palette(g, n, ["#57874a", "#6c9a50", "#86ad57", "#4d7a48"])
    if lod == 0:  # a twig from every few leaves back to its stem
        for k in range(0, n, 5):
            p.o.tube([s[k, i[k]], q[k]], 0.004, BARK, linear("#7d7450"), 3)
    leaves(p.f, q, axis, np.tile(r @ [0, 0.3, 1], (n, 1)), size, size * 0.85, col, 0.08, 0.12)
    if bloom and lod == 0:
        for k in g.integers(0, n, int(width * height * 7)):
            flower(p.f, rng, q[k] + r @ [0, 0, 0.04], 0.035, bloom, stem=False, sway=0.08)


def hanging(m, rng, at, length, strands=3):
    g = _rng(rng)
    at = np.asarray(at, float)
    base, axis, col = [], [], []
    for k in range(strands):
        x, z, L = rng.uniform(-0.1, 0.1), rng.uniform(-0.03, 0.04), length * rng.uniform(0.5, 1.1)
        last = None
        for i in range(int(L / 0.04)):
            y = i * 0.04
            if i % 3 == 0:
                q = at + [x + math.sin(y * 14 + k) * 0.02, -y, z]
                if last is not None:
                    stalk(m, last, q, 0.012, "#5f7d42")
                last = q
            base.append(at + [x + math.sin(y * 14 + k) * 0.02, -y, z])
            axis.append([rng.uniform(-1, 1), -0.6, rng.uniform(0, 0.8)])
    n = len(base)
    if n:
        leaves(m, base, axis, np.tile([0, 0.2, 1], (n, 1)), np.full(n, 0.07), np.full(n, 0.055),
               palette(g, n, ["#6c9a50", "#8fb35c"]), 0.2)


def moss_cushion(m, rng, at, rx, rz, height, segments=9, colour=None):
    """A soft irregular pad that fades to the ground at its rim (opaque mesh)."""
    at = np.asarray(at, float)
    col = linear(colour or rng.choice(["#7f9c45", "#8fab4c", "#6d8c43", "#98a955"]))
    pts, nrm, cols = [at + [0, height, 0]], [(0, 1, 0)], [col * 1.15]
    turn = rng.uniform(0, 6)
    wob = [rng.uniform(0.65, 1.3) for _ in range(segments)]
    for scale, up, lean, shade in ((0.6, 0.8, 0.45, 1.0), (1.0, 0.03, 0.9, 0.72)):
        for i in range(segments):
            a = turn + i * math.tau / segments
            pts.append(at + [math.cos(a) * rx * scale * wob[i], height * up, math.sin(a) * rz * scale * wob[i]])
            nrm.append((math.cos(a) * lean, 1, math.sin(a) * lean))
            cols.append(col * shade)
    idx = []
    for i in range(segments):
        j = (i + 1) % segments
        a, b, c, d = 1 + i, 1 + j, 1 + segments + i, 1 + segments + j
        idx += [(0, a, b), (a, c, d), (a, d, b)]
    uv = [(p[0] / 0.7, p[2] / 0.7) for p in pts]
    m.add(pts, nrm, (1, 0, 0), uv, np.array(cols), MOSS, idx)


def rock(m, rng, at, size, colour=None, moss=0.0):
    """Irregular boulder, optionally with a mossy top."""
    g = _rng(rng)
    at = np.asarray(at, float)
    rings, sides = 4, 8
    th = np.linspace(-0.5, math.pi / 2, rings + 1)
    ph = np.linspace(0, math.tau, sides + 1)
    lump = g.uniform(0.75, 1.2, (rings + 1, sides + 1))
    lump[:, -1] = lump[:, 0]
    lump[-1] = lump[-1, 0]
    n = np.stack([np.cos(th)[:, None] * np.cos(ph)[None], np.sin(th)[:, None] * np.ones((1, sides + 1)),
                  np.cos(th)[:, None] * np.sin(ph)[None]], -1)
    pos = at + n * lump[:, :, None] * np.asarray(size, float)
    col = linear(colour or rng.choice(["#b9b0a4", "#a7a19e", "#cabfac", "#9d9a92"]))
    green = np.clip((n[:, :, 1] - (1.0 - moss)) * 3, 0, 1)[:, :, None]
    cols = col * (1 - green) + linear("#86a24a") * green
    base = np.arange((rings + 1) * (sides + 1)).reshape(rings + 1, sides + 1)
    a, b, c, d = base[:-1, :-1], base[:-1, 1:], base[1:, 1:], base[1:, :-1]
    idx = np.concatenate([np.stack([a, b, c], -1).reshape(-1, 3), np.stack([a, c, d], -1).reshape(-1, 3)])
    uv = pos[:, :, [0, 2]] / 1.4
    m.add(pos.reshape(-1, 3), n.reshape(-1, 3), np.cross([0, 1, 0.001], n).reshape(-1, 3), uv.reshape(-1, 2),
          cols.reshape(-1, 3), STONE, idx)


def lily(m, rng, at, r):
    g = _rng(rng)
    a = np.arange(9) * math.tau / 10 + rng.uniform(0, 6)
    axis = np.stack([np.cos(a), np.zeros(9), np.sin(a)], 1)
    leaves(m, np.tile(at, (9, 1)), axis, np.tile([0, 1, 0], (9, 1)), np.full(9, r), np.full(9, r * 0.75),
           palette(g, 9, ["#5f9457"], 0.06), 0.0, 0.0)
    if rng.random() < 0.45:
        flower(m, rng, np.asarray(at) + [0, 0.035, 0], 0.06, rng.choice(["#ffc3d6", "#fff0dc"]), 6, False, 0.0)


def reeds(m, rng, at, spread=0.16):
    at = np.asarray(at, float)
    blades(m, rng, at, 14, 0.62, spread, ["#8aa653", "#a7b563", "#6e9250"], 0.4, 0.028)
    for _ in range(3):
        q = at + [rng.uniform(-spread, spread), 0, rng.uniform(-spread, spread)]
        h = rng.uniform(0.45, 0.75)
        blades(m, rng, q, 1, h, 0.001, ["#8a9a50"], 0.2, 0.012)
        a = np.arange(3) * math.tau / 3
        leaves(m, np.tile(q + [0, h * 0.82, 0], (3, 1)), np.tile([0, 1, 0], (3, 1)),
               np.stack([np.cos(a), np.zeros(3), np.sin(a)], 1), np.full(3, 0.13), np.full(3, 0.04),
               np.tile(linear("#8d5f3c"), (3, 1)), 0.2, 0.3)


def tree(p, rng, at, height, radius, lod=0, colours=GREENS, blossom=None, fruit=None):
    """Trunk, roots, branches and a crown made of leaf clumps."""
    at = np.asarray(at, float)
    base = radius * 0.15
    lean = np.array([rng.uniform(-0.2, 0.2), 0, rng.uniform(-0.2, 0.2)])
    trunk = [at + [0, -0.15, 0], at + lean * 0.2 + [0, height * 0.22, 0], at + lean * 0.7 + [0, height * 0.42, 0],
             at + lean * 0.5 + [0, height * 0.62, 0]]
    p.o.tube(trunk, [base * 1.5, base, base * 0.82, base * 0.55], BARK, linear("#b59a86"), 11 if lod == 0 else 5)
    for k in range(6 if lod == 0 else 0):
        a = k * math.tau / 6 + rng.uniform(-0.4, 0.4)
        d = np.array([math.cos(a), 0, math.sin(a)])
        p.o.tube([at + [0, base * 2.2, 0] + d * base * 0.4, at + d * base * 1.7 + [0, base * 0.45, 0],
                  at + d * base * rng.uniform(2.2, 3.2) - [0, 0.09, 0]], [base * 0.62, base * 0.26, 0.01], BARK,
                 linear("#a98f7c"), 6)
        if k % 2:
            moss_cushion(p.o, rng, at + d * base * 2.0 + [0, 0.02, 0], 0.2, 0.2, 0.06)
    crown = at + lean + [0, height * 0.77, 0]
    clumps = [(crown + [0, radius * 0.2, 0], radius * 0.62)]
    for k in range(7):
        a = k * math.tau / 7 + rng.uniform(-0.35, 0.35)
        end = crown + [math.cos(a) * radius * 0.68, rng.uniform(-0.28, 0.25) * radius, math.sin(a) * radius * 0.68]
        clumps.append((end, radius * rng.uniform(0.36, 0.52)))
        if lod == 0:
            mid = (trunk[2] + end) / 2 + [0, radius * 0.2, 0]
            p.o.tube([trunk[2], mid, end], [base * 0.45, base * 0.28, 0.015], BARK, linear("#a98f7c"), 6)
            for side in (-1, 1):  # twigs that carry the outer leaves
                tip = end + [math.cos(a + side) * radius * 0.34, radius * rng.uniform(0.05, 0.3),
                             math.sin(a + side) * radius * 0.34]
                p.o.tube([mid, (mid + tip) / 2 + [0, radius * 0.1, 0], tip], [base * 0.16, base * 0.09, 0.006], BARK,
                         linear("#a98f7c"), 5)
    # the leader that carries the middle of the crown
    p.o.tube([trunk[-1], clumps[0][0]], [base * 0.55, base * 0.12], BARK, linear("#a98f7c"), 6)
    for centre, r in clumps:
        count = int(r * r * (540 if lod == 0 else 80))
        if colours:
            shade = blossom if blossom else colours[0]
            lumps(p.o, rng, centre, (r * 0.46, r * 0.34, r * 0.46) if lod == 0 else (r * 0.62, r * 0.46, r * 0.62), linear(shade) * (0.7 if blossom else 0.8),
                  4 if lod == 0 else 3, 9 if lod == 0 else 6)
            blob(p.f, rng, centre, (r, r * 0.74, r), count, (0.125 if lod == 0 else 0.3) * min(1.2, 0.55 + radius * 0.3),
                 [shade, colours[0]] if blossom and lod else colours, 0.28)
        if blossom and lod == 0:
            for _ in range(int(r * r * 45)):
                d = norm(np.array([rng.gauss(0, 1), rng.gauss(0.4, 1), rng.gauss(0, 1)]))
                flower(p.f, rng, centre + d * [r, r * 0.74, r], 0.06, blossom, stem=False, sway=0.3)
        if fruit and lod == 0:
            for _ in range(5):
                d = norm(np.array([rng.gauss(0, 1), rng.gauss(-0.2, 0.6), rng.gauss(0, 1)]))
                q = centre + d * [r * 0.92, r * 0.68, r * 0.92]
                p.o.ball(q, 0.055, FLAT, linear(fruit), 4, 7)
                p.o.tube([q, centre + d * [r * 0.2, r * 0.15, r * 0.2]], 0.006, BARK, linear("#6b5a3c"), 3)
    return crown
