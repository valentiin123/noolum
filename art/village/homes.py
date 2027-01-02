"""The other rooms. Every piece of furniture is modelled with its back on z = 0
and faces +Z; `Fitter` sets it against a wall where it hides no window, leaves
the doorway free and overlaps nothing."""

import math

import numpy as np

import flora
import kit
from kit import Piece
from mesh import BARK, CLAY, FLAG, FLAT, GLOW, LINEN, METAL, PLANK, PLASTER, STONE, THATCH, linear, rot_x, rot_y, rot_z

FLOOR = 0.045
OAK, DARK, PALE = "#a8774f", "#6b4a36", "#d3a676"
CLOTHS = ["#c8574a", "#5d86a8", "#6f9a58", "#e0a043", "#8f6a9c", "#e8cfa0"]


def cyl(p, at, r, h, layer, colour, seg=14, top=None):
    top = r if top is None else top
    p.o.lathe([(0.001, 0), (r, 0), (top, h), (0.001, h)], at, layer, linear(colour), seg)


def jar(p, rng, at, s=1.0, colour=None):
    c = colour or rng.choice(["#c9704c", "#8fb0c0", "#e3cfae", "#9cbb5e", "#b9a2ec"])
    p.o.lathe([(0.001, 0), (0.035 * s, 0.002), (0.052 * s, 0.05 * s), (0.028 * s, 0.1 * s), (0.034 * s, 0.115 * s),
               (0.001, 0.118 * s)], at, CLAY, linear(c), 12)


def board(p, at, size, colour=OAK, bevel=0.008):
    p.o.box(size, at, PLANK, linear(colour), bevel)


# ---- furniture: f(piece, rng) -> None ------------------------------------

def bed(quilt="#c8574a"):
    def f(p, rng):
        for x in (-0.25, 0.25):
            for z, h in ((0.04, 0.55), (0.9, 0.34)):
                board(p, (x, FLOOR + h / 2, z), (0.055, h, 0.055), DARK)
                p.o.ball((x, FLOOR + h + 0.025, z), 0.033, PLANK, linear(DARK), 6, 10)
        board(p, (0, 0.4, 0.035), (0.46, 0.24, 0.03))
        board(p, (0, 0.24, 0.9), (0.46, 0.14, 0.03))
        for x in (-0.25, 0.25):
            board(p, (x, 0.18, 0.47), (0.04, 0.09, 0.82))
        p.o.box((0.47, 0.1, 0.84), (0, 0.24, 0.47), LINEN, linear("#f4ecd8"), 0.035)
        for i in range(3):  # patchwork quilt
            for k in range(4):
                c = quilt if (i + k) % 2 else rng.choice(["#e8cfa0", "#f4ecd8", "#d9a860"])
                p.o.box((0.162, 0.035, 0.145), ((i - 1) * 0.16, 0.305, 0.34 + k * 0.142), LINEN, linear(c), 0.012)
        p.o.ball((0, 0.335, 0.15), (0.17, 0.052, 0.085), LINEN, linear("#fbf6ea"), 8, 14)
    return f


def against_wall(mesh):
    """Keeps the last part of a piece on the room's side of its wall (z = 0):
    triangles wholly behind go, the others are flattened onto the wall."""
    p, *rest, idx = mesh.parts[-1]
    idx = idx.reshape(-1, 3)
    idx = idx[(p[idx][..., 2] > 1e-6).any(axis=1)]
    used, remap = np.unique(idx, return_inverse=True)
    p = p[used].copy()
    p[:, 2] = np.maximum(p[:, 2], 0.0)
    mesh.parts[-1] = (p, *(a[used] for a in rest), remap.reshape(-1, 3))


def hearth(height, pot=True):
    def f(p, rng):
        for s in (-1, 1):
            for k in range(4):
                p.o.box((0.15, 0.125, 0.27), (s * 0.27, 0.065 + k * 0.128, 0.135), STONE,
                        kit.tint(rng.choice(kit.STONES), rng), 0.022)
        p.o.box((0.44, 0.52, 0.03), (0, 0.26, 0.015), PLASTER, linear("#4a3830"))
        p.o.box((0.76, 0.04, 0.36), (0, FLOOR + 0.012, 0.18), FLAG, linear("#a89c8a"), 0.012)
        board(p, (0, 0.55, 0.15), (0.78, 0.07, 0.32), DARK, 0.016)
        p.o.lathe([(0.3, 0.585), (0.14, 0.95), (0.12, height - 0.03)], (0, 0, 0.02), PLASTER, linear("#e0c8a0"), 16)
        against_wall(p.o)  # the hood is round: its back half would pierce the wall
        for k in range(3):
            a = rng.uniform(-0.5, 0.5)
            c, d = np.array([(k - 1) * 0.07, 0.095, 0.13]), np.array([math.cos(a) * 0.11, 0, math.sin(a) * 0.05])
            p.o.tube([c - d, c + d], 0.027, BARK, linear("#6b4a36"), 8)
        for _ in range(6):
            x = rng.uniform(-0.12, 0.12)
            p.o.lathe([(0.001, 0), (0.028, 0.025), (0.017, 0.08), (0.001, rng.uniform(0.11, 0.18))], (x, 0.1, 0.13), GLOW,
                      linear(rng.choice(["#ff9a2e", "#ffd060", "#ff6a20"])), 8)
        if pot:
            p.o.tube([(-0.2, 0.45, 0.13), (0.2, 0.45, 0.13)], 0.008, METAL, linear(kit.IRON), 6)
            for x in (-0.2, 0.2):
                p.o.tube([(x, 0.45, 0.13), (x, 0.45, 0.02)], 0.008, METAL, linear(kit.IRON), 4)
            p.o.tube([(0, 0.45, 0.13), (0, 0.33, 0.13)], 0.005, METAL, linear(kit.IRON), 4)
            p.o.lathe([(0.001, 0.2), (0.075, 0.22), (0.1, 0.28), (0.08, 0.33), (0.09, 0.35)], (0, 0, 0.13), METAL,
                      linear("#4a4450"), 16)
        for k in range(3):
            jar(p, rng, (-0.24 + k * 0.24, 0.585, 0.23), 0.85)
        p.lamps.append((np.array([0, 0.3, 0.32]), 2.6, 1.8))
    return f


def shelves(goods, width=0.62, levels=(0.14, 0.45, 0.76, 1.07)):
    """An open rack; `goods` is one of jars, books, vials, cloth, pots, shoes, cheese, plates."""
    def f(p, rng):
        half = width / 2
        for s in (-1, 1):
            board(p, (s * half, 0.63, 0.1), (0.035, 1.26, 0.2), DARK)
        board(p, (0, 0.63, 0.008), (width, 1.26, 0.014), "#8a6246", 0)
        for y in levels:
            board(p, (0, y, 0.1), (width, 0.025, 0.2))
            top, x = y + 0.0125, -half + 0.07
            while x < half - 0.06:
                step = 0.11
                if goods == "books":
                    w, h = rng.uniform(0.025, 0.045), rng.uniform(0.13, 0.22)
                    p.o.box((w, h, 0.13), (x, top + h / 2, 0.1), LINEN, linear(rng.choice(CLOTHS)), 0.006)
                    p.o.box((w * 1.02, 0.01, 0.005), (x, top + h * 0.75, 0.167), FLAT, linear("#f2d58a"))
                    step = w + 0.004
                elif goods == "vials":
                    kit.vial(p, rng, (x, top, 0.11), rng.randrange(4), 0)
                elif goods == "cloth":
                    for k in range(rng.randint(2, 3)):
                        p.o.box((0.12, 0.045, 0.14), (x + 0.01, top + 0.024 + k * 0.045, 0.1), LINEN,
                                linear(rng.choice(CLOTHS)), 0.018)
                    step = 0.15
                elif goods == "shoes":
                    c = rng.choice(["#8a5a3c", "#c8574a", "#5d6f86", "#d3a676"])
                    for dz in (0.07, 0.14):
                        p.o.ball((x, top + 0.026, dz), (0.05, 0.028, 0.028), LINEN, linear(c), 7, 11)
                        cyl(p, (x - 0.025, top + 0.03, dz), 0.024, 0.04, LINEN, c, 10)
                    step = 0.13
                elif goods == "cheese":
                    cyl(p, (x + 0.01, top, 0.1), 0.065, rng.uniform(0.05, 0.085), FLAT, "#e8b85a", 18)
                    step = 0.15
                elif goods == "plates":
                    p.o.lathe([(0.001, 0), (0.065, 0.002), (0.001, 0.012)], (x + 0.01, top + 0.068, 0.045), CLAY,
                              linear(rng.choice(["#e3cfae", "#8fb0c0"])), 18, rot=rot_x(math.pi / 2 - 0.15))
                    step = 0.14
                    jar(p, rng, (x + 0.02, top, 0.14), 0.6)
                else:
                    jar(p, rng, (x, top, 0.1), rng.uniform(0.75, 1.15))
                x += step
    return f


def counter(goods):
    def f(p, rng):
        board(p, (0, 0.47, 0.16), (0.78, 0.045, 0.32), PALE, 0.014)
        for i in range(6):
            board(p, (-0.3 + i * 0.12, 0.25, 0.29), (0.112, 0.4, 0.022), OAK, 0.006)
        for s in (-1, 1):
            board(p, (s * 0.37, 0.25, 0.16), (0.032, 0.42, 0.28), DARK)
        top = 0.4925
        if goods == "vials":
            for k in range(5):
                kit.vial(p, rng, (-0.26 + k * 0.09, top, 0.16), k % 4, 0)
            cyl(p, (0.24, top, 0.16), 0.05, 0.035, STONE, "#b3aa9c")
            p.o.tube([(0.23, top + 0.03, 0.16), (0.3, top + 0.1, 0.18)], 0.012, STONE, linear("#d9cdb8"), 8)
        elif goods == "tea":
            p.o.ball((-0.18, top + 0.07, 0.16), (0.085, 0.07, 0.085), CLAY, linear("#5fb3a8"), 10, 16)
            p.o.tube([(-0.11, top + 0.06, 0.16), (-0.06, top + 0.09, 0.16), (-0.045, top + 0.125, 0.16)],
                     [0.018, 0.012, 0.008], CLAY, linear("#5fb3a8"), 8)
            p.o.tube([(-0.25, top + 0.11, 0.16), (-0.3, top + 0.08, 0.16), (-0.25, top + 0.035, 0.16)], 0.009, CLAY,
                     linear("#5fb3a8"), 7)
            cyl(p, (-0.18, top + 0.135, 0.16), 0.03, 0.02, CLAY, "#e3cfae")
            for k in range(3):
                x = 0.04 + k * 0.11
                cyl(p, (x, top, 0.16), 0.04, 0.008, CLAY, "#f4ecd8")
                p.o.lathe([(0.001, 0.008), (0.02, 0.01), (0.03, 0.055), (0.025, 0.055), (0.001, 0.045)], (x, top, 0.16), CLAY,
                          linear("#f4ecd8"), 14)
        else:  # flowers
            board(p, (-0.15, top + 0.012, 0.16), (0.3, 0.012, 0.24), "#e8cfa0", 0.004)
            for k in range(7):
                a = np.array([-0.26 + k * 0.02, top + 0.03, 0.09 + k * 0.022])
                b = a + [0.22, 0.012, 0]
                p.o.tube([a, b], 0.005, FLAT, linear("#6f9a58"), 6)
                p.o.ball(b, 0.022, FLAT, linear(rng.choice(flora.PETALS)), 6, 9)
            jar(p, rng, (0.24, top, 0.16), 1.2)
            p.o.ball((0.1, top + 0.03, 0.2), 0.032, LINEN, linear("#e9a79a"), 8, 12)
    return f


def workbench(kind):
    def f(p, rng):
        board(p, (0, 0.44, 0.17), (0.8, 0.055, 0.34), PALE, 0.014)
        for x in (-0.36, 0.36):
            for z in (0.04, 0.29):
                board(p, (x, 0.23, z), (0.055, 0.4, 0.055), DARK)
        board(p, (0, 0.16, 0.17), (0.74, 0.025, 0.28), OAK)
        board(p, (0, 0.82, 0.015), (0.74, 0.045, 0.025), DARK)
        for k in range(5):  # tools on their pegs
            x = -0.3 + k * 0.15
            p.o.tube([(x, 0.82, 0.035), (x, 0.64, 0.035)], 0.01, PLANK, linear(kit.WOOD), 7)
            if k % 2:
                p.o.box((0.08, 0.035, 0.028), (x, 0.635, 0.035), METAL, linear("#8d8f96"), 0.008)
            else:
                p.o.box((0.045, 0.09, 0.008), (x, 0.61, 0.035), METAL, linear("#aab4bc"), 0.002)
        top = 0.468
        if kind == "clock":
            for k in range(5):
                c = np.array([-0.27 + k * 0.13, top + 0.008, 0.17 + (k % 2) * 0.07])
                r = rng.uniform(0.025, 0.045)
                cyl(p, c - [0, 0.008, 0], r, 0.012, METAL, "#d9b25a", 18)
                for i in range(10):
                    a = i * math.tau / 10
                    p.o.box((0.012, 0.012, 0.009), c + [math.cos(a) * r, -0.002, math.sin(a) * r], METAL,
                            linear("#d9b25a"), rot=-a)
                cyl(p, c, 0.008, 0.012, METAL, "#6b6470", 8)
        elif kind == "wood":
            board(p, (-0.1, top + 0.025, 0.2), (0.46, 0.045, 0.09), "#e8c192")
            board(p, (0.22, top + 0.045, 0.12), (0.13, 0.085, 0.07), OAK, 0.02)
            for _ in range(14):  # shavings
                c = np.array([rng.uniform(-0.3, 0.3), FLOOR + 0.012, rng.uniform(0.34, 0.46)])
                p.o.tube([c + [math.cos(a) * 0.018, math.sin(a) * 0.012, a * 0.003] for a in np.linspace(0, 5.5, 9)], 0.004,
                         PLANK, linear("#f0d3a0"), 4)
        else:  # leather
            p.o.box((0.3, 0.012, 0.22), (-0.14, top + 0.005, 0.17), LINEN, linear("#a86a44"), 0.004, rot=0.2)
            cyl(p, (0.12, top, 0.2), 0.04, 0.05, PLANK, DARK)
            p.o.ball((0.25, top + 0.03, 0.15), (0.07, 0.032, 0.04), LINEN, linear("#c8574a"), 8, 12)
    return f


def table(p, rng, z=0.24, round_=False):
    top = 0.4
    if round_:
        cyl(p, (0, top - 0.02, z), 0.21, 0.04, PLANK, PALE, 28)
        p.o.lathe([(0.11, 0), (0.035, 0.05), (0.028, top - FLOOR - 0.02)], (0, FLOOR, z), PLANK, linear(DARK), 14)
    else:
        board(p, (0, top, z), (0.62, 0.04, 0.36), PALE, 0.012)
        for x in (-0.26, 0.26):
            for dz in (-0.13, 0.13):
                board(p, (x, 0.21, z + dz), (0.045, 0.36, 0.045), DARK)
    return top + 0.02


def stool(p, x, z, seat="#c8574a"):
    cyl(p, (x, 0.23, z), 0.095, 0.035, PLANK, OAK, 18)
    p.o.ball((x, 0.272, z), (0.082, 0.02, 0.082), LINEN, linear(seat), 6, 16)
    for k in range(3):
        a = k * math.tau / 3 + 0.3
        p.o.tube([(x + math.cos(a) * 0.045, 0.245, z + math.sin(a) * 0.045),
                  (x + math.cos(a) * 0.085, FLOOR - 0.01, z + math.sin(a) * 0.085)], 0.016, PLANK, linear(DARK), 7)


def dining(round_=False, spread="meal"):
    """A table against its wall with a stool at each end."""
    def f(p, rng):
        z = 0.24
        top = table(p, rng, z, round_)
        reach = 0.3 if round_ else 0.41
        for s in (-1, 1):
            stool(p, s * reach, z, rng.choice(CLOTHS))
        for s in (-1, 1):
            x = s * (0.1 if round_ else 0.17)
            p.o.lathe([(0.001, 0), (0.035, 0.002), (0.062, 0.028), (0.052, 0.028), (0.03, 0.01)], (x, top, z), CLAY,
                      linear("#e3cfae"), 18)
            p.o.ball((x, top + 0.016, z), (0.04, 0.012, 0.04), FLAT,
                     linear("#c9823c" if spread == "meal" else "#e9a79a"), 5, 12)
            p.o.lathe([(0.001, 0), (0.022, 0.002), (0.026, 0.055), (0.02, 0.055), (0.001, 0.04)],
                      (x + s * 0.03, top, z + 0.1), CLAY, linear("#8fb0c0"), 14)
        jar(p, rng, (0, top, z - 0.06), 0.95, "#8fb0c0")
        for k in range(5):
            tip = np.array([rng.uniform(-0.05, 0.05), top + rng.uniform(0.17, 0.23), z - 0.06 + rng.uniform(-0.04, 0.04)])
            p.o.tube([(0, top + 0.1, z - 0.06), tip], 0.004, FLAT, linear("#6f9a58"), 5)
            p.o.ball(tip, 0.022, FLAT, linear(rng.choice(flora.PETALS)), 6, 9)
    return f


def chest(p, rng):
    board(p, (0, FLOOR + 0.11, 0.14), (0.44, 0.22, 0.25), OAK, 0.016)
    p.o.lathe([(0.001, -0.225), (0.125, -0.225), (0.125, 0.225), (0.001, 0.225)], (0, FLOOR + 0.21, 0.14), PLANK,
              linear(DARK), 18, rot=rot_z(math.pi / 2))
    for x in (-0.14, 0.14):
        board(p, (x, FLOOR + 0.11, 0.269), (0.03, 0.22, 0.01), "#4a4450", 0.002)
    p.o.box((0.04, 0.05, 0.015), (0, FLOOR + 0.18, 0.272), METAL, linear("#d9b25a"), 0.004)


def basket(contents):
    def f(p, rng):
        p.o.lathe([(0.001, 0), (0.11, 0.004), (0.15, 0.17), (0.135, 0.17), (0.1, 0.03)], (0, FLOOR, 0.16), THATCH,
                  linear("#d9a860"), 20)
        for y, r in ((0.05, 0.122), (0.1, 0.136), (0.172, 0.15)):
            p.o.tube([(math.cos(a) * r, FLOOR + y, 0.16 + math.sin(a) * r) for a in np.linspace(0, math.tau, 25)], 0.008,
                     THATCH, linear("#b98a55"), 6)
        p.o.lathe([(0.12, 0.09), (0.001, 0.13)], (0, FLOOR, 0.16), LINEN, linear("#c4ac7e"), 16)
        for k in range(11):
            a, r = k * 2.4, 0.085 * math.sqrt((k + 0.5) / 11)
            at = (math.cos(a) * r, FLOOR + 0.165 + rng.uniform(0, 0.025), 0.16 + math.sin(a) * r)
            c = {"yarn": rng.choice(CLOTHS), "wool": "#efe8da", "apples": rng.choice(["#c8473c", "#d9a02f"])}[contents]
            p.o.ball(at, 0.042, LINEN if contents != "apples" else FLAT, linear(c), 8, 12)
    return f


def barrel(p, rng):
    kit.barrel(p, rng, (0, FLOOR, 0.19), 0.8, 0)


def plant(p, rng):
    kit.pot(p, rng, (0, FLOOR, 0.14), 1.15, 0)


def cradle(p, rng):
    for z in (0.09, 0.45):
        p.o.tube([(x, FLOOR + 0.012 + x * x * 0.9, z) for x in np.linspace(-0.2, 0.2, 9)], 0.016, PLANK, linear(DARK), 7)
        board(p, (0, FLOOR + 0.07, z), (0.05, 0.11, 0.03), DARK)
    board(p, (0, 0.2, 0.27), (0.27, 0.11, 0.44), PALE, 0.03)
    p.o.ball((0, 0.26, 0.29), (0.11, 0.045, 0.17), LINEN, linear("#e9a79a"), 8, 14)
    p.o.ball((0, 0.285, 0.13), (0.06, 0.05, 0.055), FLAT, linear("#f2d37e"), 8, 12)
    for s in (-1, 1):
        p.o.ball((s * 0.035, 0.34, 0.12), (0.016, 0.042, 0.012), FLAT, linear("#f2d37e"), 6, 8)


def loom(p, rng):
    for x in (-0.33, 0.33):
        for z in (0.06, 0.38):
            board(p, (x, 0.5 if z < 0.2 else 0.27, z), (0.045, 0.94 if z < 0.2 else 0.48, 0.045), DARK)
        board(p, (x, 0.45, 0.22), (0.035, 0.04, 0.33), OAK)
    for y, z in ((0.93, 0.06), (0.46, 0.38), (0.16, 0.06)):
        p.o.tube([(-0.35, y, z), (0.35, y, z)], 0.024, PLANK, linear(OAK), 10)
    for i in range(25):
        x = -0.27 + i * 0.0225
        p.o.tube([(x, 0.93, 0.075), (x, 0.47, 0.37)], 0.0028, FLAT, linear("#f4ecd8"), 4)
    for k in range(7):  # the cloth so far
        t = 0.62 + k * 0.055
        p.o.box((0.56, 0.008, 0.028), (0, 0.93 - 0.46 * t, 0.075 + 0.295 * t), LINEN, linear(CLOTHS[k % 5]), 0.002,
                rot=rot_x(1.0))


def wheel(p, rng):
    cyl(p, (0, FLOOR, 0.22), 0.16, 0.05, PLANK, DARK, 22)
    cyl(p, (0, FLOOR + 0.05, 0.22), 0.035, 0.2, PLANK, OAK)
    cyl(p, (0, 0.29, 0.22), 0.14, 0.03, STONE, "#b3aa9c", 24)
    p.o.lathe([(0.001, 0), (0.05, 0.005), (0.075, 0.06), (0.04, 0.12), (0.052, 0.15), (0.043, 0.15), (0.03, 0.12)],
              (0, 0.32, 0.22), CLAY, linear("#b9785a"), 20)
    p.o.ball((0.22, FLOOR + 0.05, 0.2), (0.075, 0.055, 0.07), CLAY, linear("#a86a52"), 8, 12)


def easel(p, rng):
    for x in (-0.17, 0.17):
        p.o.tube([(x, FLOOR - 0.01, 0.3), (x * 0.2, 1.05, 0.12)], 0.016, PLANK, linear(OAK), 8)
    p.o.tube([(0, FLOOR - 0.01, 0.02), (0, 1.0, 0.12)], 0.016, PLANK, linear(OAK), 8)
    board(p, (0, 0.47, 0.245), (0.36, 0.03, 0.05), DARK)
    painting(p, rng, (0, 0.66, 0.225), 0.36, 0.34)


def clock(p, rng):
    board(p, (0, 0.6, 0.09), (0.21, 1.1, 0.16), DARK, 0.02)
    board(p, (0, 0.09, 0.09), (0.27, 0.1, 0.2), OAK, 0.016)
    board(p, (0, 1.16, 0.09), (0.27, 0.06, 0.2), OAK, 0.016)
    dial(p, (0, 0.97, 0.175), 0.075)
    p.o.box((0.11, 0.42, 0.008), (0, 0.5, 0.172), PLASTER, linear("#3a2c28"))
    p.o.tube([(0, 0.7, 0.18), (0.025, 0.42, 0.18)], 0.005, METAL, linear("#d9b25a"), 5)
    cyl_at = (0.025, 0.42, 0.172)
    p.o.lathe([(0.001, 0), (0.038, 0.004), (0.001, 0.016)], cyl_at, METAL, linear("#d9b25a"), 18, rot=rot_x(math.pi / 2))


# ---- on the walls --------------------------------------------------------

def dial(p, at, r):
    x, y, z = at
    q = rot_x(math.pi / 2)
    p.o.lathe([(0.001, 0), (r * 1.2, 0), (r * 1.15, 0.022), (0.001, 0.022)], (x, y, z - 0.02), PLANK, linear(OAK), 24, rot=q)
    p.o.lathe([(0.001, 0), (r, 0), (0.001, 0.006)], (x, y, z), FLAT, linear("#f4ecd8"), 24, rot=q)
    for i in range(12):
        a = i * math.tau / 12
        p.o.box((0.007, 0.007, 0.005), (x + math.cos(a) * r * 0.82, y + math.sin(a) * r * 0.82, z + 0.006), FLAT,
                linear("#3a2c28"))
    for a, n in ((2.1, 0.55), (0.5, 0.75)):
        p.o.tube([(x, y, z + 0.01), (x + math.cos(a) * r * n, y + math.sin(a) * r * n, z + 0.01)], 0.0045, FLAT,
                 linear("#3a2c28"), 5)


def painting(p, rng, at, w=0.3, h=0.24):
    x, y, z = at
    board(p, (x, y, z), (w + 0.045, h + 0.045, 0.022), DARK, 0.008)
    p.o.box((w, h, 0.008), (x, y, z + 0.012), LINEN, linear("#a8cfe0"))
    for dx, r, c in ((-0.25, 0.42, "#7fae68"), (0.22, 0.34, "#5f9058")):
        p.o.ball((x + dx * w, y - h * 0.3, z + 0.016), (w * r, h * 0.2, 0.004), FLAT, linear(c), 6, 14)
    p.o.ball((x + w * 0.24, y + h * 0.24, z + 0.016), (h * 0.11, h * 0.11, 0.005), FLAT, linear("#ffd45e"), 6, 12)


WALLS = {"back": 0.0, "left": math.pi / 2, "right": -math.pi / 2, "front": math.pi}


class Fitter:
    def __init__(self, room):
        self.room, self.hx, self.hz = room, room.hx, room.hz
        dx, _, dw, _, _ = room.door
        # [x0, x1, z0, z1] already taken; the first is the way in
        self.taken = [[dx - dw / 2 - 0.2, dx + dw / 2 + 0.2, room.hz - 0.85, room.hz],
                      [min(dx, 0) - 0.24, max(dx, 0) + 0.24, -0.12, room.hz - 0.8]]  # and on to the middle
        # the same with slimmer ways, only for what finds no place otherwise
        self.tight = [[dx - dw / 2 - 0.1, dx + dw / 2 + 0.1, room.hz - 0.85, room.hz], list(self.taken[1])]

    def windows(self, wall):
        """Spans along the wall (in its own left-right axis) that hold a window."""
        yaw = WALLS[wall]
        out = []
        for h in self.room.holes:
            if abs(math.remainder(h[5] - yaw - math.pi, math.tau)) < 0.1:
                local = rot_y(-yaw) @ [h[0], 0, h[1]]
                out.append((float(local[0]) - h[3] / 2 - 0.03, float(local[0]) + h[3] / 2 + 0.03, h[2], h[2] + h[4]))
        return out

    def rect(self, wall, u, width, depth):
        r, half = rot_y(WALLS[wall]), self.hz if wall in ("back", "front") else self.hx
        base = r @ [0, 0, -half]
        pts = np.array([base + r @ [u + s * width / 2, 0, d] for s in (-1, 1) for d in (0, depth)])
        return [pts[:, 0].min(), pts[:, 0].max(), pts[:, 2].min(), pts[:, 2].max()]

    def put(self, fn, width, depth, walls=("back", "left", "right"), tall=False, block=True, taken=None):
        """Sets a piece against the first wall that has room for it."""
        for wall in walls:
            half = self.hx if wall in ("back", "front") else self.hz
            span = half - width / 2 - 0.04
            if span < -0.001:
                continue
            steps = np.arange(-span, span + 0.001, 0.05)
            for u in sorted(steps, key=lambda v: (-abs(round(v, 2)), v)):
                if tall and any(u - width / 2 < b and u + width / 2 > a for a, b, _, _ in self.windows(wall)):
                    continue
                x0, x1, z0, z1 = self.rect(wall, u, width, depth)
                if any(x0 < t[1] - 0.01 and x1 > t[0] + 0.01 and z0 < t[3] - 0.01 and z1 > t[2] + 0.01 for t in (self.taken if taken is None else taken)):
                    continue
                q = Piece()
                fn(q, self.room.rng)
                r = rot_y(WALLS[wall])
                origin = r @ [u, 0, -(self.hz if wall in ("back", "front") else self.hx)]
                self.room.p.stamp(q, (origin[0], 0, origin[2]), WALLS[wall])
                self.taken.append([x0, x1, z0, z1])
                self.tight.append([x0, x1, z0, z1])
                if block:
                    self.room.block((x0 + x1) / 2, (z0 + z1) / 2, (x1 - x0) / 2, (z1 - z0) / 2)
                return True
        return False

    def again(self, left):
        """What found no place: the front wall too, then past the slimmer ways."""
        for fn, width, depth, sides, tall in left:
            if not any(self.put(fn, width, depth, (*sides, "front"), tall, taken=t) for t in (self.taken, self.tight)):
                self.room.missed.append(getattr(fn, "__qualname__", "?").split(".")[0])
            elif tall:
                self.room.high.append(self.taken[-1])

    def hang(self, fn, width, y=1.02, walls=("back", "left", "right")):
        """Something flat on a free stretch of wall, above the furniture."""
        for wall in walls:
            half = self.hx if wall in ("back", "front") else self.hz
            for u in sorted(np.arange(-half + width / 2 + 0.05, half - width / 2 - 0.04, 0.05), key=abs):
                if any(u - width / 2 < b and u + width / 2 > a for a, b, _, _ in self.windows(wall)):
                    continue
                key = (wall, u - width / 2, u + width / 2)
                if any(k[0] == wall and key[1] < k[2] and key[2] > k[1] for k in self.room.hung):
                    continue
                depth_half = self.hz if wall in ("back", "front") else self.hx
                rect = self.rect(wall, u, width, 0.12)
                if any(rect[0] < t[1] and rect[1] > t[0] and rect[2] < t[3] and rect[3] > t[2] for t in self.room.high):
                    continue
                q = Piece()
                fn(q, self.room.rng, (0, y, 0.015))
                r = rot_y(WALLS[wall])
                origin = r @ [u, 0, -depth_half]
                self.room.p.stamp(q, (origin[0], 0, origin[2]), WALLS[wall])
                self.room.hung.append(key)
                return True
        return False


# ---- the households ------------------------------------------------------

def pictures(n):
    def go(fit):
        for _ in range(n):
            fit.hang(lambda p, rng, at: painting(p, rng, at, rng.uniform(0.22, 0.32), 0.22), 0.34)
    return go


def clocks(n):
    def go(fit):
        for k in range(n):
            fit.hang(lambda p, rng, at: dial(p, (at[0], at[1] + rng.uniform(-0.1, 0.15), at[2] + 0.02),
                                             rng.uniform(0.07, 0.11)), 0.28)
    return go


def drying(room, kinds, z=None):
    z = -room.hz + 0.45 if z is None else z
    x0, x1, z = room.rail(-room.hx, room.hx, z)
    n = int(1.3 * room.hx / 0.17)
    for k, x in enumerate(room.along(x0, x1, n, 0.17, (x0 + x1) / 2)):  # as many on a shorter pole
        kit.bunch(room.p, room.rng, (x, room.height - 0.14, z), kinds[k % len(kinds)])


# (floor, household (its walls: joinery.STYLES), [(piece, width, depth, walls, tall)], [wall decorations], drying, rug colours)
B, L, R, F = (("back", "left", "right", "front"), ("left", "back", "right", "front"), ("right", "back", "left", "front"),
              ("front", "left", "right"))
HOMES = {
    "h_potion": [("flag", "potion", [
        (hearth(1.75), 0.8, 0.36, B, True), (shelves("vials"), 0.66, 0.21, L, True), (shelves("jars"), 0.66, 0.21, R, True),
        (counter("vials"), 0.8, 0.33, R, False), (basket("apples"), 0.32, 0.32, L, False), (plant, 0.28, 0.28, F, False)],
        [pictures(2)], ("herbs", "herbs", "garlic"), ["#4f5a8f", "#e8cfa0", "#4f5a8f"])],
    "h_tea": [("plank", "tea", [
        (hearth(1.55), 0.8, 0.36, B, True), (shelves("jars"), 0.66, 0.21, B, True), (counter("tea"), 0.8, 0.33, R, False),
        (dining(True, "cake"), 0.82, 0.46, L, False), (dining(True, "cake"), 0.82, 0.46, ("right", "front", "back"), False),
        (shelves("plates"), 0.66, 0.21, L, True), (plant, 0.28, 0.28, F, False)],
        [pictures(3)], ("herbs",), ["#5fb3a8", "#fbf0dc", "#e8705f", "#fbf0dc"])],
    "h_flower": [
        ("flag", "florist", [
            (counter("flowers"), 0.8, 0.33, B, False), (plant, 0.28, 0.28, L, False), (plant, 0.28, 0.28, L, False),
            (shelves("pots"), 0.66, 0.21, B, True), (plant, 0.28, 0.28, R, False), (plant, 0.28, 0.28, R, False),
            (barrel, 0.38, 0.38, B, False), (basket("yarn"), 0.32, 0.32, F, False)],
            [pictures(1)], ("herbs",), ["#6f9a58", "#f2d58a", "#e9a79a"]),
        ("plank", "painter", [
            (bed("#5d86a8"), 0.56, 0.93, L, False), (easel, 0.44, 0.34, B, True), (workbench("leather"), 0.82, 0.36, B, False),
            (shelves("pots"), 0.66, 0.21, R, True), (chest, 0.48, 0.3, R, False), (plant, 0.28, 0.28, F, False)],
            [pictures(4)], (), ["#e0a043", "#8f6a9c", "#e8cfa0"])],
    "h_narrow": [
        ("plank", "cobbler", [
            (workbench("leather"), 0.82, 0.36, B, False), (shelves("shoes"), 0.66, 0.21, L, True),
            (chest, 0.48, 0.3, R, False), (basket("yarn"), 0.32, 0.32, R, False), (barrel, 0.38, 0.38, L, False)],
            [pictures(1), clocks(1)], (), ["#8a5a3c", "#d9a860", "#8a5a3c"]),
        ("plank", "reader", [
            (shelves("books"), 0.66, 0.21, B, True), (shelves("books"), 0.66, 0.21, B, True),
            (shelves("books"), 0.66, 0.21, L, True), (dining(True, "cake"), 0.82, 0.46, R, False),
            (chest, 0.48, 0.3, L, False), (plant, 0.28, 0.28, F, False)],
            [pictures(2)], (), ["#8f4f5a", "#d9a860", "#e8cfa0"])],
    "h_thatch_a": [
        ("plank", "granny", [
            (hearth(1.55), 0.8, 0.36, B, True), (bed(), 0.56, 0.93, L, False), (shelves("plates"), 0.66, 0.21, R, True),
            (dining(), 1.02, 0.45, R, False), (chest, 0.48, 0.3, B, False), (basket("apples"), 0.32, 0.32, F, False)],
            [pictures(2)], ("onion", "garlic"), ["#b9654f", "#e8cfa0", "#6f8f86"]),
        ("flag", "potter", [
            (hearth(1.55, False), 0.8, 0.36, B, True), (wheel, 0.55, 0.4, L, False), (shelves("pots"), 0.66, 0.21, R, True),
            (shelves("pots"), 0.66, 0.21, B, True), (workbench("leather"), 0.82, 0.36, R, False),
            (barrel, 0.38, 0.38, L, False), (basket("apples"), 0.32, 0.32, F, False)],
            [pictures(1)], (), ["#8a6a5a", "#d9c0a0"])],
    "h_thatch_b": [
        ("plank", "weaver", [
            (loom, 0.74, 0.44, B, True), (shelves("cloth"), 0.66, 0.21, L, True), (bed("#8f6a9c"), 0.56, 0.93, R, False),
            (basket("yarn"), 0.32, 0.32, B, False), (basket("yarn"), 0.32, 0.32, L, False), (chest, 0.48, 0.3, F, False),
            (dining(), 1.02, 0.45, B, False)],
            [pictures(2)], ("herbs",), ["#8f6a9c", "#e8cfa0", "#6f9a58"]),
        ("plank", "joiner", [
            (workbench("wood"), 0.82, 0.48, B, False), (workbench("wood"), 0.82, 0.48, L, False),
            (shelves("jars"), 0.66, 0.21, R, True), (barrel, 0.38, 0.38, B, False), (chest, 0.48, 0.3, R, False),
            (cradle, 0.45, 0.55, F, False)],
            [clocks(1), pictures(1)], (), [])],
    "h_tall": [("plank", "clock", [
        (clock, 0.28, 0.2, B, True), (workbench("clock"), 0.82, 0.36, B, False), (bed("#e0a043"), 0.56, 0.93, L, False),
        (shelves("books"), 0.66, 0.21, R, True), (clock, 0.28, 0.2, R, True), (chest, 0.48, 0.3, F, False)],
        [clocks(6)], (), ["#8f4f5a", "#d9a860", "#4f5a8f"])],
    "h_long": [("plank", "nanny", [
        (bed("#c8574a"), 0.56, 0.93, ("back",), False), (bed("#5d86a8"), 0.56, 0.93, ("back",), False),
        (bed("#6f9a58"), 0.56, 0.93, ("back",), False), (hearth(1.55), 0.8, 0.36, L, True),
        (shelves("books"), 0.66, 0.21, R, True), (cradle, 0.45, 0.55, R, False), (chest, 0.48, 0.3, F, False),
        (dining(False, "cake"), 1.02, 0.45, F, False)],
        [pictures(3)], (), ["#e0a043", "#fbf0dc", "#5d86a8", "#fbf0dc"])],
    "h_ell": [("flag", "cook", [
        (hearth(1.55), 0.8, 0.36, B, True), (shelves("plates"), 0.66, 0.21, B, True), (dining(), 1.02, 0.45, L, False),
        (shelves("cheese"), 0.66, 0.21, R, True), (barrel, 0.38, 0.38, R, False), (basket("apples"), 0.32, 0.32, F, False),
        (bed("#6f9a58"), 0.56, 0.93, R, False), (chest, 0.48, 0.3, B, False)],
        [pictures(2)], ("onion", "garlic", "herbs"), ["#b9654f", "#e8cfa0", "#b9654f"])],
    "h_tower": [("flag", "clock", [
        (workbench("clock"), 0.82, 0.36, B, False), (shelves("books"), 0.66, 0.21, L, True),
        (chest, 0.48, 0.3, R, False), (barrel, 0.38, 0.38, B, False)],
        [clocks(3)], (), ["#4f5a8f", "#d9a860", "#4f5a8f"])],
    "h_barn": [("flag", "shepherd", [
        (barrel, 0.38, 0.38, R, False), (barrel, 0.38, 0.38, R, False), (barrel, 0.38, 0.38, B, False),
        (workbench("wood"), 0.82, 0.48, R, False), (basket("apples"), 0.32, 0.32, B, False),
        (basket("wool"), 0.32, 0.32, B, False), (chest, 0.48, 0.3, F, False)],
        [], ("onion", "garlic"), [])],
    "h_stone": [("flag", "shepherd", [
        (hearth(1.55), 0.8, 0.36, B, True), (bed("#e8cfa0"), 0.56, 0.93, L, False), (shelves("cheese"), 0.66, 0.21, R, True),
        (basket("wool"), 0.32, 0.32, B, False), (basket("wool"), 0.32, 0.32, R, False), (dining(), 1.02, 0.45, R, False),
        (barrel, 0.38, 0.38, F, False), (chest, 0.48, 0.3, F, False)],
        [pictures(1), clocks(1)], ("garlic", "herbs"), ["#d9cdb8", "#8a7a6a", "#d9cdb8"])],
}


def furnish(room, rng, name, k):
    import upstairs  # upstairs imports this module

    floor, _, pieces, walls, herbs, rug = HOMES[name][k]
    room.rng, room.hung, room.high, room.missed = rng, [], [], []
    room.shell(rng, floor)
    fit = Fitter(room)
    if room.stair:
        foot = room.stair["foot"]
        fit.taken += [list(r) for r in room.stair["taken"]]
        fit.taken += upstairs.corridor(foot[0], foot[2])
        fit.tight += [list(r) for r in room.stair["taken"]]
        fit.tight += upstairs.corridor(foot[0], foot[2], 0.25)
        room.high += [list(r) for r in room.stair["taken"]]
    left = []
    for piece in pieces:
        fn, width, depth, sides, tall = piece
        if not fit.put(fn, width, depth, sides, tall):
            left.append(piece)
        elif tall:
            room.high.append(fit.taken[-1])
    fit.again(left)
    for decorate in walls:
        decorate(fit)
    if herbs:
        drying(room, herbs, min(0.0, -room.hz + 0.55))
    if rug:
        room.rug(rng, 0.1, 0.1, min(0.5, room.hx * 0.5), min(0.34, room.hz * 0.35), rug)
    room.lamp(min(room.hx - 0.3, 0.45), 0.25, 0.14)
    if room.hx > 1.2 or room.hz > 1.2:
        room.lamp(-room.hx * 0.45, -room.hz * 0.2, 0.14, 0.9)
