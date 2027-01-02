"""The rooms one can walk into: walls with their thickness, floor, ceiling,
furniture and what each household leaves lying about.

Everything is built in the frame of its house (front = +Z, floor near y = 0).
A room returns its Piece and the boxes [x, z, half x, half z] that block feet.
"""

import math
import random

import numpy as np

import flora
import folk
import homes
import houses
import joinery
import kit
import realism
import support
import upstairs
from kit import Piece
from mesh import (BARK, BRICK, CLAY, FLAG, FLAT, GLOW, LINEN, METAL, PLANK, PLASTER, RUBBLE, SOIL, STONE, THATCH,
                  linear, rot_x, rot_y, rot_z)

WALL = 0.2          # thickness between the facade and the inner face
FLOOR = 0.045
NAMES = ("h_bakery", "h_inn", "h_mill") + tuple(homes.HOMES)

# The mill's gearing, in the frame of its house. The same pivots are written in
# `spin_part` (Scene.metal); scripts/test_mill.py holds the two together.
# The builder works beside the stair, then the room is moved SHIFT_Z along +Z
# (`build`): z here is before that move. build.py checks the value.
SHIFT_Z = 0.37
PIT = (0.19, 0.7, -0.92)          # water wheel axle and pit wheel, along +Z
WHEEL_Z = -2.37                   # the water wheel on that axle, over the stream
PIT_PITCH, PIT_TEETH, LANTERN_TEETH = 0.46, 22, 12
UPRIGHT = (PIT[0], PIT[2] + PIT_PITCH * LANTERN_TEETH / PIT_TEETH)   # x, z
STONES = (-0.32, -0.42)           # x, z of the spindle: the floor in the middle of the room stays free
SPUR_TEETH, NUT_TEETH = 28, 12


class Room:
    def __init__(self, spec, built):
        """`built` is the house Piece, which recorded its ground floor openings."""
        x, z, w, d, _ = houses.footprints(spec)[0]
        self.hx, self.hz = w / 2 - WALL, d / 2 - WALL
        self.height = spec["volumes"][0].get("ground", houses.GROUND)
        self.door = built.door
        others = houses.footprints(spec)[1:]
        # openings that lead outside (not into another wing)
        self.holes = [h for h in built.holes
                      if not any(abs(h[0] - ox) < ow / 2 and abs(h[1] - oz) < od / 2 for ox, oz, ow, od, _ in others)]
        self.upper_holes = [h for h in getattr(built, "upper", [])
                            if not any(abs(h[0] - ox) < ow / 2 and abs(h[1] - oz) < od / 2 for ox, oz, ow, od, _ in others)]
        self.p = Piece()
        self.blocks = []
        self.stair = None
        self.full = None
        self.off = (0.0, 0.0, 0.0)  # where a builder's pieces are moved, beside the stair
        self.base = Piece()

    def block(self, x, z, hx, hz):
        self.blocks.append([x, z, hx, hz])

    def shell(self, rng, floor="plank", beam=kit.BEAM):
        p, top = self.base, self.height - 0.02
        hx, hz = self.full or (self.hx, self.hz)
        layer, col = joinery.wall_finish(self.who)
        self.walls = []
        lined = joinery.STYLES[self.who][0] in ("boards", "panels")
        # floor
        if floor == "plank":
            n = int(2 * hx / 0.19)
            for i in range(n):
                x = -hx + (i + 0.5) * 2 * hx / n
                z = -hz
                while z < hz - 0.01:
                    length = min(hz - z, rng.uniform(0.6, 1.3))
                    p.o.box((2 * hx / n - 0.008, 0.05, length - 0.008), (x, FLOOR - 0.025, z + length / 2), PLANK,
                            linear("#b0825c") * rng.uniform(0.82, 1.15), 0.006, skip=("-y",))
                    z += length
        else:
            z, row = -hz, 0
            while z < hz - 0.05:
                depth = min(hz - z, rng.uniform(0.3, 0.42))
                x = -hx
                while x < hx - 0.05:
                    w = min(hx - x, rng.uniform(0.3, 0.55))
                    p.o.box((w - 0.012, 0.05, depth - 0.012), (x + w / 2, FLOOR - 0.026 + rng.uniform(-0.002, 0.002),
                            z + depth / 2), FLAG, linear(rng.choice(["#b3a795", "#c4b7a2", "#9e968a"])), 0.012,
                            skip=("-y",))
                    x += w
                z += depth
                row += 1
        p.o.quad((-hx, FLOOR - 0.04, hz), (hx, FLOOR - 0.04, hz), (hx, FLOOR - 0.04, -hz), (-hx, FLOOR - 0.04, -hz),
                 SOIL, linear("#5a4536"), 0.5, normal=(0, 1, 0))
        # walls, pierced where the facade is
        for k, yaw in enumerate((0.0, math.pi / 2, math.pi, -math.pi / 2)):
            half, out = (hx, hz) if k % 2 == 0 else (hz, hx)
            holes = []
            for h in self.holes:
                if abs(math.remainder(h[5] - yaw, math.tau)) < 0.1:
                    local = rot_y(-yaw) @ [h[0], 0, h[1]]
                    holes.append((-float(local[0]), h[2], h[3], h[4]))
            dx, dz, dw, dh, face = self.door
            door = None
            if abs(math.remainder(face - yaw, math.tau)) < 0.1:
                door = (-float((rot_y(-yaw) @ [dx, 0, dz])[0]), 0.0, dw, dh)
                holes.append(door)
            self.walls.append(holes)
            q = Piece()
            houses.wall(q.o, -half, half, FLOOR - 0.04, top, holes, layer, col, 0, damp=False)
            # skirting and a chair rail, interrupted by the openings
            for y, hh, deep, c in ((FLOOR + 0.04, 0.08, 0.02, beam), (0.52, 0.035, 0.028, kit.WOOD))[:2 if lined else 1]:
                cuts = sorted((cx - w / 2 - 0.03, cx + w / 2 + 0.03) for cx, yy, w, h_ in holes if yy - 0.05 < y < yy + h_)
                a = -half
                for lo, hi in cuts + [(half, half)]:
                    if lo - a > 0.06:
                        q.o.box((lo - a, hh, deep), ((a + lo) / 2, y, deep / 2), PLANK, linear(c), 0.008, skip=("-z",))
                    a = max(a, hi)
            joinery.dress(q, rng, self.who, half, top, holes, door)
            p.stamp(q, rot_y(yaw) @ [0, 0, out], yaw + math.pi)
        # door jambs, lintel and threshold through the thickness of the wall
        dx, dz, w, h, yaw = self.door
        q = Piece()
        for s in (-1, 1):
            q.o.box((0.05, h, WALL + 0.02), (s * (w / 2 + 0.025), h / 2, -WALL / 2 - 0.01), PLANK, linear(beam), 0.008)
        q.o.box((w + 0.16, 0.09, WALL + 0.04), (0, h + 0.04, -WALL / 2 - 0.01), PLANK, linear(beam), 0.014)
        q.o.box((w, 0.05, WALL + 0.06), (0, FLOOR - 0.022, -WALL / 2), STONE, linear("#b9ad9b"), 0.012)
        for s in (-1, 1):  # the corners above the arched leaf
            arc = [(s * math.cos(a) * w / 2, h - w / 2 + math.sin(a) * w / 2, -0.012) for a in np.linspace(0, math.pi / 2, 7)]
            for a, b in zip(arc, arc[1:]):
                c = (s * w / 2, h, -0.012)
                q.o.tri(c, b, a, PLANK, linear(beam)) if s > 0 else q.o.tri(c, a, b, PLANK, linear(beam))
                q.o.tri(c, a, b, PLANK, linear(beam)) if s > 0 else q.o.tri(c, b, a, PLANK, linear(beam))
        p.stamp(q, (dx, 0, dz), yaw)
        # ceiling: boards on joists, open above the stair
        cuts = self.stair["holes"] if self.stair else []
        for a, b, c, d in upstairs.cut_cells(-hx, hx, -hz, hz, cuts):
            p.o.quad((a, top, c), (b, top, c), (b, top, d), (a, top, d), PLANK, linear("#a37c59"), 0.45,
                     normal=(0, -1, 0))
        n = max(3, int(2 * hx / 0.55))
        for i in range(n + 1):
            x = -hx + 0.05 + i * (2 * hx - 0.1) / n
            for _, _, c, d in upstairs.cut_cells(x - 0.043, x + 0.043, -hz, hz, cuts):
                p.o.box((0.085, 0.09, d - c), (x, top - 0.045, (c + d) / 2), PLANK,
                        linear(beam) * rng.uniform(0.85, 1.15), 0.012, skip=("+y",))
        # a tie beam across the joists
        for a, b, c, d in upstairs.cut_cells(-hx, hx, -0.05, 0.05, cuts):
            p.o.box((b - a, 0.075, d - c), ((a + b) / 2, top - 0.125, (c + d) / 2), PLANK, linear(beam), 0.012)
        # corner posts and their braces
        for sx in (-1, 1):
            for sz in (-1, 1):
                p.o.box((0.09, top, 0.09), (sx * (hx - 0.03), top / 2, sz * (hz - 0.03)), PLANK, linear(beam), 0.012)
                for at, turn in (((sx * (hx - 0.16), top - 0.2, sz * (hz - 0.03)), rot_z(sx * -math.pi / 4)),
                                 ((sx * (hx - 0.03), top - 0.2, sz * (hz - 0.16)), rot_x(sz * math.pi / 4))):
                    size = (0.32, 0.05, 0.05) if at[2] == sz * (hz - 0.03) else (0.05, 0.05, 0.32)
                    p.o.box(size, at, PLANK, linear(beam), 0.008, rot=turn)

    # ---- shared furniture ------------------------------------------------
    def lamp(self, x, z, drop=0.28, power=1.0):
        top = self.height - 0.11
        self.p.o.tube([(x, self.height - 0.02, z), (x, top - drop, z)], 0.005, METAL, linear(kit.IRON), 4)
        kit.lantern(self.p, (x, top - drop + 0.02, z), 0, light=False)
        self.p.lamps.append((np.array([x, top - drop - 0.16, z]), 3.0, power * 1.25))

    def rail(self, x0, x1, z):
        """A pole under the joists for what dries there, out of the stairwell:
        nothing there stops whoever climbs. Returns where it hangs."""
        x0, x1, z = self.clear_of_stair(x0, x1, z)
        y = self.height - 0.11
        self.p.o.tube([(x0, y, z), (x1, y, z)], 0.016, PLANK, linear(kit.BEAM), 7)
        return x0, x1, z

    @staticmethod
    def along(x0, x1, n, step, centre):
        """Where `n` things hang on the pole [x0, x1]: `step` apart around
        `centre`, drawn closer and slid as far as the pole asks."""
        step = min(step, (x1 - x0 - 0.1) / max(1, n - 1))
        half = (n - 1) * step / 2
        centre = max(x0 + 0.05 + half, min(x1 - 0.05 - half, centre))
        return [centre - half + k * step for k in range(n)]

    def clear_of_stair(self, x0, x1, z, margin=0.08):
        """The longest stretch of the line [x0, x1] that misses the hole over
        the stair, at `z` or, if a longer one is elsewhere, at the nearest z
        beside the hole."""
        stair = self.stair
        holes = (stair["holes"] or stair["taken"]) if stair else []
        ox, oz = self.off[0], self.off[2]  # the stair is told in the moved room's frame
        grown = [(a - ox - margin, b - ox + margin, c - oz - margin, d - oz + margin) for a, b, c, d in holes]
        sides = [v for h in grown for v in h[2:] if abs(v) <= self.hz - 0.12]
        best = None
        for at in [z, *sides]:
            start, free = x0, []
            for a, b in sorted(h[:2] for h in grown if h[2] < at < h[3]):
                free.append((start, min(a, x1)))
                start = max(start, b)
            a, b = max(free + [(start, x1)], key=lambda f: f[1] - f[0])
            score = (round(b - a, 3), -abs(at - z))
            if best is None or score > best[0]:
                best = (score, (a, b, at))
        return best[1]

    def table(self, rng, x, z, w, d, h=0.42, colour="#b98a62"):
        p, col = self.p, linear(colour)
        n = 3
        for i in range(n):
            p.o.box((w, 0.045, d / n - 0.008), (x, h, z - d / 2 + (i + 0.5) * d / n), PLANK, col * rng.uniform(0.9, 1.1),
                    0.012)
        for sx in (-1, 1):
            for sz in (-1, 1):
                p.o.lathe([(0.032, 0), (0.022, 0.06), (0.035, 0.14), (0.026, h - 0.08), (0.033, h - 0.02)],
                          (x + sx * (w / 2 - 0.07), FLOOR, z + sz * (d / 2 - 0.06)), PLANK, col * 0.75, 10)
        p.o.box((w - 0.1, 0.03, 0.035), (x, 0.14, z), PLANK, col * 0.7, 0.008)
        for sx in (-1, 1):  # end stretchers carry the long one
            p.o.box((0.035, 0.035, d - 0.08), (x + sx * (w / 2 - 0.07), 0.14, z), PLANK, col * 0.65, 0.008)
        self.block(x, z, w / 2, d / 2)
        return h + 0.023

    def stool(self, x, z, h=0.24):
        self.p.o.lathe([(0.001, h + 0.02), (0.1, h + 0.015), (0.105, h - 0.015), (0.03, h - 0.02)], (x, FLOOR, z), PLANK,
                       linear("#a87a55"), 14)
        for k in range(3):
            a = k * math.tau / 3
            self.p.o.tube([(x + math.cos(a) * 0.05, h + 0.02, z + math.sin(a) * 0.05),
                           (x + math.cos(a) * 0.09, FLOOR - 0.01, z + math.sin(a) * 0.09)], 0.017, PLANK,
                          linear("#8a6246"), 6)

    def shelf(self, x, y, z, w, yaw=0.0, depth=0.16):
        r = rot_y(yaw)
        self.p.o.box((w, 0.03, depth), (x, y, z), PLANK, linear(kit.WOOD), 0.008, rot=yaw)
        for s in (-1, 1):
            at = np.array([x, y - 0.06, z]) + r @ [s * (w / 2 - 0.08), 0, -depth * 0.15]
            self.p.o.box((0.03, 0.1, depth * 0.6), at, PLANK, linear(kit.BEAM), 0.008, rot=yaw)

    def rug(self, rng, x, z, rx, rz, colours):
        for k, col in enumerate(colours):
            f = 1 - k / len(colours)
            self.p.o.lathe([(1.0 * f, FLOOR + 0.004 + k * 0.0025), (0.001, FLOOR + 0.006 + k * 0.0025)], (0, 0, 0), LINEN,
                           linear(col), 28)
            part = self.p.o.parts[-1]
            pos = part[0] * [rx, 1, rz] + [x, 0, z]
            self.p.o.parts[-1] = (pos,) + part[1:]

    def fire(self, rng, at, w):
        """Logs, embers and flames on a hearth at `at`, seen towards +Z."""
        x, y, z = at
        for k in range(3):
            a = rng.uniform(-0.5, 0.5)
            c = np.array([x + (k - 1) * w * 0.18, y + 0.035 + (k == 1) * 0.04, z])
            d = np.array([math.cos(a) * w * 0.28, 0, math.sin(a) * 0.08])
            self.p.o.tube([c - d, c + d], 0.033, BARK, linear("#6b4a36"), 8)
        for _ in range(14):
            self.p.o.ball((x + rng.uniform(-w * 0.35, w * 0.35), y + 0.012, z + rng.uniform(-0.07, 0.07)),
                          (0.025, 0.014, 0.022), GLOW, linear(rng.choice(["#ff7a2a", "#ffb04a", "#d9481c"])), 3, 6)
        for _ in range(7):
            fx, hh = x + rng.uniform(-w * 0.28, w * 0.28), rng.uniform(0.09, 0.22)
            self.p.o.lathe([(0.001, 0), (0.035, 0.03), (0.022, hh * 0.55), (0.001, hh)], (fx, y + 0.04, z), GLOW,
                           linear(rng.choice(["#ff9a2e", "#ffd060", "#ff6a20"])), 7)
        self.p.lamps.append((np.array([x, y + 0.2, z + 0.2]), 3.0, 2.2))

    def loaf(self, rng, q, shape=None):
        shape = rng.randrange(4) if shape is None else shape
        col = kit.tint(rng.choice(["#b87434", "#c98a42", "#a9642c", "#d9a256"]), rng, 0.08)
        q = np.asarray(q, float)
        if shape == 0:
            self.p.o.ball(q + [0, 0.045, 0], (0.075, 0.052, 0.072), FLAT, col, 7, 12)
            for k in (-1, 1):
                self.p.o.box((0.07, 0.006, 0.008), q + [0, 0.096, k * 0.018], FLAT, linear("#ecc888"), rot=0.6)
        elif shape == 1:
            self.p.o.ball(q + [0, 0.03, 0], (0.036, 0.031, 0.13), FLAT, col, 7, 10)
            for k in (-1, 0, 1):
                self.p.o.box((0.05, 0.006, 0.012), q + [0, 0.058, k * 0.05], FLAT, linear("#ecc888"), rot=0.5)
        elif shape == 2:  # ring
            ring = [q + [math.cos(a) * 0.055, 0.022, math.sin(a) * 0.055] for a in np.linspace(0, math.tau, 12)]
            self.p.o.tube(ring, 0.022, FLAT, col, 7)
        else:
            for k in range(3):
                self.p.o.ball(q + [(k - 1) * 0.045, 0.028, 0], (0.032, 0.028, 0.034), FLAT, col * (1 + 0.1 * k), 5, 8)

    def pegs_and_tools(self, rng, x, y, z, yaw):
        r = rot_y(yaw)
        o = np.array([x, y, z])
        self.p.o.box((0.62, 0.05, 0.025), o, PLANK, linear(kit.BEAM), 0.008, rot=yaw)
        for k in range(4):
            a = o + r @ [-0.23 + k * 0.15, 0, 0.03]
            self.p.o.tube([a, a - [0, 0.2, 0]], 0.009, PLANK, linear(kit.WOOD), 6)
            if k % 2:
                self.p.o.ball(a - [0, 0.23, 0], (0.045, 0.045, 0.014), METAL, linear("#8d8f96"), 5, 10)
            else:
                self.p.o.box((0.07, 0.075, 0.008), a - [0, 0.23, 0], PLANK, linear("#c89a70"), 0.003, rot=yaw)


# ---- the three first rooms ------------------------------------------------

def bakery(room, rng):
    p, hx, hz = room.p, room.hx, room.hz
    room.shell(rng, "flag")
    back = -hz
    # the bread oven: brick base, domed vault, arched mouth and hood
    ox = -hx + 0.55
    p.o.box((0.96, 0.4, 0.55), (ox, 0.2, back + 0.275), BRICK, linear("#d99a7a"), 0.02)
    p.o.box((1.02, 0.05, 0.62), (ox, 0.425, back + 0.31), STONE, linear("#cdbfa8"), 0.015)
    for s in (-1, 1):
        p.o.box((0.24, 0.36, 0.5), (ox + s * 0.35, 0.63, back + 0.25), BRICK, linear("#d99a7a"), 0.015)
    p.o.box((0.48, 0.36, 0.06), (ox, 0.63, back + 0.04), RUBBLE, linear("#4a3830"))
    for i in range(9):
        a0, a1 = math.pi * i / 9, math.pi * (i + 1) / 9
        am = (a0 + a1) / 2
        p.o.box((0.082, 0.1, 0.5), (ox - math.cos(am) * 0.27, 0.66 + math.sin(am) * 0.19, back + 0.25), BRICK,
                kit.tint("#c9775c", rng, 0.12), 0.012, rot=rot_z(math.pi / 2 - am))
    p.o.box((0.96, 0.12, 0.5), (ox, 0.95, back + 0.25), PLASTER, linear("#ead2ac"), 0.02)
    p.o.lathe([(0.34, 1.0), (0.17, 1.3), (0.15, room.height - 0.03)], (ox, 0, back + 0.2), PLASTER, linear("#e6cca4"), 16)
    p.o.box((1.06, 0.045, 0.08), (ox, 0.895, back + 0.53), PLANK, linear(kit.BEAM), 0.012)
    room.fire(rng, (ox, 0.45, back + 0.22), 0.42)
    for k, dx in enumerate((-0.38, -0.24, 0.3)):
        kit.pot(p, rng, (ox + dx, 1.01, back + 0.3), 0.34, 0, bloom=False) if k == 0 else p.o.lathe(
            [(0.001, 0), (0.04, 0), (0.05, 0.08), (0.03, 0.1)], (ox + dx, 1.01, back + 0.34), CLAY, linear("#c9704c"), 12)
    room.block(ox, back + 0.3, 0.52, 0.31)
    # logs under the oven mouth, peel and rake beside it
    for i in range(7):
        x = ox - 0.3 + (i % 4) * 0.13 + (i // 4) * 0.06
        y = FLOOR + 0.05 + (i // 4) * 0.095
        p.o.tube([(x, y, back + 0.52), (x, y, back + 0.66)], 0.047, BARK, linear("#8d684c"), 9)
        p.o.ball((x, y, back + 0.66), (0.043, 0.043, 0.008), PLANK, linear("#e8c192"), 4, 9)
    a, b = np.array([ox + 0.62, FLOOR, back + 0.34]), np.array([ox + 0.56, 1.22, back + 0.06])
    p.o.tube([a, b], 0.016, PLANK, linear(kit.WOOD), 8)
    p.o.box((0.2, 0.25, 0.018), a + [0, 0.13, -0.01], PLANK, linear("#d3a676"), 0.008, rot=rot_x(-0.2))
    # bread racks on the right half of the back wall; a turning stair takes that
    # wall too, and the racks then stand on the front one, between window and door
    rx, wall, into = hx - 0.55, back, 1.0
    foot = (rx - 0.5, rx + 0.5, back, back + 0.3)
    if room.stair["kind"] == "L" and any(upstairs.overlap(foot, (x0 - room.off[0], x1 - room.off[0], z0 - room.off[2], z1 - room.off[2]))
           for x0, x1, z0, z1 in room.stair["taken"]):
        rx, wall, into = 0.25, hz, -1.0
    for s in (-1, 1):
        p.o.box((0.045, 1.2, 0.26), (rx + s * 0.47, 0.6, wall + into * 0.14), PLANK, linear(kit.BEAM), 0.01)
    for y in (0.3, 0.57, 0.84, 1.1):
        p.o.box((0.94, 0.025, 0.27), (rx, y, wall + into * 0.14), PLANK, linear(kit.WOOD), 0.006)
        if y < 1.0:
            x = rx - 0.36
            while x < rx + 0.38:
                room.loaf(rng, (x, y + 0.012, wall + into * 0.15))
                x += rng.uniform(0.15, 0.19)
        else:
            for k in range(4):
                kit.pot(p, rng, (rx - 0.33 + k * 0.22, y + 0.012, wall + into * 0.14), 0.36, 0, bloom=False)
    room.block(rx, wall + into * 0.15, 0.5, 0.15)
    # kneading table with dough, flour, rolling pin and bowls
    tx, tz = -hx + 0.62, 0.22
    top = room.table(rng, tx, tz, 0.78, 0.46)
    p.o.lathe([(0.17, top), (0.001, top + 0.006)], (tx - 0.14, 0, tz), LINEN, linear("#f4ecd8"), 18)
    p.o.ball((tx - 0.16, top + 0.045, tz - 0.03), (0.085, 0.05, 0.075), FLAT, linear("#efd9a8"), 7, 13)
    p.o.ball((tx - 0.04, top + 0.028, tz + 0.09), (0.05, 0.03, 0.045), FLAT, linear("#ead09a"), 6, 10)
    p.o.tube([(tx + 0.06, top + 0.028, tz - 0.14), (tx + 0.3, top + 0.028, tz - 0.02)], 0.026, PLANK, linear("#d9ae7c"), 12)
    for k, (dx, dz, r) in enumerate(((0.24, 0.1, 0.085), (0.3, -0.14, 0.055))):
        p.o.lathe([(0.001, 0), (r * 0.5, 0.004), (r, r * 0.7), (r * 0.9, r * 0.7), (r * 0.5, 0.02)], (tx + dx, top, tz + dz),
                  CLAY, linear(["#8fb0c0", "#e3cfae"][k]), 16)
    for k in range(3):
        p.o.ball((tx + 0.22 + k * 0.025, top + 0.06, tz + 0.1 - k * 0.02), (0.022, 0.028, 0.022), FLAT, linear("#f2e2c4"), 6, 9)
    # counter before the shop window, with baskets and a till box
    wins = [h for h in room.holes if h[1] > hz - 0.05]
    # the window is measured in the whole room, narrower here by the stair: stay inside
    cx = min(max(wins[0][0] if wins else hx - 0.6, 0.45 - hx), hx - 0.45)
    cz = hz - 0.42
    p.o.box((0.86, 0.05, 0.34), (cx, 0.5, cz), PLANK, linear("#c89a6c"), 0.014)
    for i in range(6):
        p.o.box((0.13, 0.43, 0.025), (cx - 0.36 + i * 0.144, 0.26, cz - 0.14), PLANK, linear("#a8774f") * rng.uniform(0.85, 1.1),
                0.006)
    for s in (-1, 1):
        p.o.box((0.035, 0.48, 0.3), (cx + s * 0.41, 0.25, cz), PLANK, linear("#8d6246"), 0.008)
    for k in (-1, 0):
        bx = cx + k * 0.27 + 0.02
        p.o.lathe([(0.001, 0), (0.085, 0.004), (0.12, 0.075), (0.108, 0.075), (0.08, 0.02)], (bx, 0.525, cz), LINEN,
                  linear("#b98a55"), 16)
        for i in range(5):
            room.loaf(rng, (bx + rng.uniform(-0.05, 0.05), 0.545 + i * 0.012, cz + rng.uniform(-0.04, 0.04)), 3 if k else 2)
    p.o.box((0.14, 0.09, 0.12), (cx + 0.3, 0.57, cz), PLANK, linear("#7d5640"), 0.016)
    for k in range(4):
        p.o.lathe([(0.001, 0), (0.018, 0.002), (0.001, 0.007)], (cx + 0.17 + k * 0.016, 0.527 + k * 0.004, cz + 0.08), METAL,
                  linear("#e8c068"), 10)
    room.block(cx, cz, 0.45, 0.19)
    # flour sacks in the corner, wheat drying, apron on its peg
    for x, z, s in ((hx - 0.2, 0.0, 1.0), (hx - 0.22, -0.34, 0.9), (hx - 0.42, -0.14, 0.8)):
        kit.open_sack(p, rng, (x, FLOOR, z), "flour", 0)
    room.block(hx - 0.3, -0.15, 0.3, 0.34)
    p.o.tube([(hx - 0.3, FLOOR + 0.27, 0.02), (hx - 0.2, FLOOR + 0.42, 0.08)], 0.012, PLANK, linear(kit.WOOD), 8)
    # the pole stops where the stair begins, or it would bar the flight
    left, right = -hx, hx
    for x0, x1, z0, z1 in room.stair["taken"]:
        x0, x1 = x0 - room.off[0], x1 - room.off[0]
        if z0 - room.off[2] < -0.1 < z1 - room.off[2]:
            left, right = (left, min(right, x0)) if x0 + x1 > 0 else (max(left, x1), right)
    x0, x1, z = room.rail(left, right, -0.1)
    for k, x in enumerate(room.along(x0, x1, 5, 0.19, 0.03)):
        kit.bunch(p, rng, (x, room.height - 0.14, z), "herbs" if k % 2 else "garlic")
    room.pegs_and_tools(rng, -hx + 0.02, 0.98, -0.1, math.pi / 2)
    room.shelf(hx - 0.09, 0.95, 0.45, 0.6, -math.pi / 2)
    for k in range(3):
        room.loaf(rng, (hx - 0.09, 0.965, 0.27 + k * 0.18), k)
    room.rug(rng, 0.15, 0.25, 0.42, 0.3, ["#b9654f", "#e8cfa0", "#6f8f86", "#e8cfa0"])
    room.lamp(0.7, 0.32, 0.14)
    kit.cat(p, rng, (ox + 0.66, FLOOR, back + 0.78), 0.9, "#e89a52")


def inn(room, rng):
    p, hx, hz = room.p, room.hx, room.hz
    room.shell(rng, "plank")
    back = -hz
    # the great hearth at the far left, stone jambs, oak mantel, hood
    ox = -hx + 1.15
    for s in (-1, 1):
        for k in range(5):
            p.o.box((0.22 + (k % 2) * 0.04, 0.138, 0.4), (ox + s * 0.55, 0.07 + k * 0.142, back + 0.2), STONE,
                    kit.tint(rng.choice(kit.STONES), rng), 0.025)
    p.o.box((0.9, 0.75, 0.05), (ox, 0.375, back + 0.03), BRICK, linear("#7a564a"))
    p.o.box((1.42, 0.07, 0.62), (ox, FLOOR + 0.02, back + 0.31), FLAG, linear("#a89c8a"), 0.018)
    p.o.box((1.46, 0.11, 0.5), (ox, 0.79, back + 0.25), PLANK, linear(kit.BEAM), 0.022)
    p.o.lathe([(0.62, 0.84), (0.3, 1.35), (0.26, room.height - 0.03)], (ox, 0, back + 0.05), PLASTER, linear("#dcc29a"), 18)
    room.fire(rng, (ox, FLOOR + 0.06, back + 0.22), 0.7)
    p.o.tube([(ox - 0.47, 0.7, back + 0.22), (ox + 0.47, 0.7, back + 0.22)], 0.01, METAL, linear(kit.IRON), 6)
    p.o.tube([(ox, 0.7, back + 0.22), (ox, 0.45, back + 0.22)], 0.005, METAL, linear(kit.IRON), 4)
    p.o.lathe([(0.001, 0.27), (0.1, 0.29), (0.14, 0.38), (0.11, 0.45), (0.12, 0.47)], (ox, 0, back + 0.22), METAL,
              linear("#4a4450"), 18)
    for k, col in enumerate(("#c9704c", "#8fb0c0", "#e3cfae", "#c9704c")):
        p.o.lathe([(0.001, 0), (0.045, 0), (0.06, 0.07), (0.03, 0.13), (0.038, 0.14)], (ox - 0.54 + k * 0.36, 0.845,
                  back + 0.36), CLAY, linear(col), 14)
    room.block(ox, back + 0.3, 0.73, 0.32)
    for s in (-1, 1):
        room.stool(ox + s * 0.62, back + 0.88)
    room.rug(rng, ox, back + 0.92, 0.55, 0.36, ["#8f4f5a", "#d9a860", "#8f4f5a", "#e8cfa0"])
    kit.cat(p, rng, (ox - 0.2, FLOOR + 0.012, back + 0.9), -0.7, "#8d8794")
    # two long tables with benches, set and half cleared
    for tx, tz in ((-hx + 1.0, 0.55), (0.45, -0.35)):
        top = room.table(rng, tx, tz, 1.15, 0.46, 0.4, "#a87850")
        for s in (-1, 1):
            z = tz + s * 0.38
            p.o.box((1.1, 0.045, 0.16), (tx, 0.24, z), PLANK, linear("#b98a62"), 0.012)
            for ex in (-0.45, 0.45):
                p.o.box((0.05, 0.22, 0.13), (tx + ex, 0.11, z), PLANK, linear("#8a6246"), 0.01)
        for k in range(4):
            x = tx - 0.42 + k * 0.28 + rng.uniform(-0.04, 0.04)
            z = tz + rng.choice([-1, 1]) * rng.uniform(0.07, 0.14)
            p.o.lathe([(0.001, 0), (0.036, 0), (0.033, 0.085), (0.027, 0.085), (0.024, 0.02)], (x, top, z), PLANK,
                      linear("#c89a6c"), 14)
            p.o.ball((x, top + 0.082, z), (0.029, 0.01, 0.029), FLAT, linear("#f6ead0"), 4, 10)
            p.o.tube([(x + 0.033, top + 0.065, z), (x + 0.064, top + 0.045, z), (x + 0.033, top + 0.022, z)], 0.007, PLANK,
                     linear("#a87850"), 6)
            if k % 2 == 0:
                p.o.lathe([(0.001, 0), (0.04, 0.002), (0.068, 0.035), (0.058, 0.035), (0.035, 0.012)], (x + 0.11, top, tz),
                          CLAY, linear("#e3cfae"), 16)
                p.o.ball((x + 0.11, top + 0.02, tz), (0.045, 0.012, 0.045), FLAT, linear("#c9823c"), 4, 10)
        room.loaf(rng, (tx + 0.02, top, tz + 0.02), 0)
        p.o.lathe([(0.001, 0), (0.028, 0), (0.012, 0.02), (0.012, 0.09), (0.02, 0.095)], (tx - 0.14, top, tz - 0.02), METAL,
                  linear("#c9a45a"), 12)
        p.o.lathe([(0.009, 0.095), (0.008, 0.16), (0.001, 0.165)], (tx - 0.14, top, tz - 0.02), FLAT, linear("#f2e2c4"), 8)
        p.o.lathe([(0.001, 0.165), (0.011, 0.182), (0.001, 0.215)], (tx - 0.14, top, tz - 0.02), GLOW, linear("#ffc25a"), 7)
        p.lamps.append((np.array([tx - 0.14, top + 0.24, tz - 0.02]), 1.4, 0.6))
    # the bar at the far right, casks on their rack, bottles and mugs
    bx = hx - 0.92
    p.o.box((0.36, 0.055, 1.5), (bx, 0.56, -0.3), PLANK, linear("#8d5f3c"), 0.018)
    for i in range(9):
        z = -0.98 + i * 0.17
        p.o.box((0.05, 0.5, 0.155), (bx - 0.1, 0.29, z), PLANK, linear("#a8774f") * rng.uniform(0.82, 1.12), 0.01)
    p.o.tube([(bx - 0.17, 0.1, -1.02), (bx - 0.17, 0.1, 0.42)], 0.016, METAL, linear("#c9a45a"), 8)
    room.block(bx, -0.3, 0.2, 0.76)
    for k, (z, y) in enumerate(((-0.82, 0.3), (-0.36, 0.3), (0.1, 0.3), (-0.6, 0.68), (-0.12, 0.68))):
        prof = [(0.001, 0), (0.15, 0.0), (0.19, 0.11), (0.2, 0.2), (0.19, 0.29), (0.15, 0.4), (0.001, 0.4)]
        p.o.lathe(prof, (hx - 0.02, y, z), PLANK, kit.tint("#b9855c", rng), 18, rot=rot_z(math.pi / 2))
        for t in (0.06, 0.34):
            p.o.lathe([(0.176, t - 0.016), (0.186, t), (0.176, t + 0.016)], (hx - 0.02, y, z), METAL, linear(kit.IRON), 18,
                      rot=rot_z(math.pi / 2))
        p.o.tube([(hx - 0.42, y - 0.06, z), (hx - 0.48, y - 0.06, z), (hx - 0.48, y - 0.1, z)], 0.012, METAL,
                 linear("#c9a45a"), 6)
    for z in (-1.04, -0.59, -0.13, 0.33):
        p.o.box((0.36, 0.05, 0.05), (hx - 0.22, 0.09, z), PLANK, linear(kit.BEAM), 0.01)
        p.o.box((0.05, 0.95, 0.05), (hx - 0.05, 0.5, z), PLANK, linear(kit.BEAM), 0.01)
    room.block(hx - 0.22, -0.35, 0.23, 0.72)
    room.shelf(hx - 0.09, 1.2, -0.35, 1.3, -math.pi / 2)
    for i in range(8):
        kit.vial(p, rng, (hx - 0.09, 1.215, -0.9 + i * 0.16), rng.randrange(4), 0)
    for k in range(5):
        p.o.lathe([(0.001, 0), (0.033, 0), (0.03, 0.075), (0.025, 0.075)], (bx + 0.03, 0.59, -0.9 + k * 0.1), PLANK,
                  linear("#c89a6c"), 12)
    for k in range(3):
        room.stool(bx - 0.34, -0.8 + k * 0.45, 0.3)
    # stairs to the rooms above (roped off), a painted moon, coats, lamps
    for i in range(6):
        p.o.box((0.5, 0.045, 0.19), (hx - 0.12 - i * 0.17, 0.14 + i * 0.2, hz - 0.3), PLANK, linear(kit.WOOD), 0.01,
                rot=math.pi / 2)
        p.o.box((0.17, 0.14 + i * 0.2, 0.04), (hx - 0.12 - i * 0.17, (0.14 + i * 0.2) / 2, hz - 0.07), PLANK,
                linear("#8a6246"), 0.006)
    room.block(hx - 0.55, hz - 0.3, 0.55, 0.27)
    p.o.box((0.56, 0.4, 0.03), (0.75, 1.12, back + 0.02), PLANK, linear(kit.BEAM), 0.012)
    p.o.box((0.48, 0.32, 0.012), (0.75, 1.12, back + 0.038), LINEN, linear("#3f4f7a"))
    arc = [(0.75 + math.cos(a) * 0.09, 1.12 + math.sin(a) * 0.09, back + 0.052) for a in np.linspace(1.2, 5.1, 12)]
    p.o.tube(arc, [0.004, 0.02, 0.028, 0.033, 0.035, 0.035, 0.035, 0.035, 0.033, 0.028, 0.02, 0.004], FLAT, linear("#f4d35e"), 7)
    for x, z in ((-hx + 1.0, 0.55), (0.45, -0.35), (hx - 0.85, -0.3)):
        room.lamp(x, z, 0.22, 0.95)
    x0, x1, z = room.rail(-hx, hx, back + 0.3)
    for k, x in enumerate(room.along(x0, x1, 6, 0.17, -0.125)):
        kit.bunch(p, rng, (x, room.height - 0.14, z), ["herbs", "onion", "garlic"][k % 3])
    kit.barrel(p, rng, (-hx + 0.3, FLOOR, hz - 0.3), 0.9, 0)
    room.block(-hx + 0.3, hz - 0.3, 0.22, 0.22)
    kit.pot(p, rng, (-hx + 0.3, FLOOR + 0.47, hz - 0.3), 0.7, 0)


def mill(room, rng):
    p, hx, hz = room.p, room.hx, room.hz
    room.shell(rng, "plank", "#6b4a36")
    back = -hz
    # stones on their timber stage, casing, hopper and chute
    sx, sz = STONES
    for x in (-0.36, 0.36):
        for z in (-0.36, 0.36):
            p.o.box((0.09, 0.32, 0.09), (sx + x, 0.16, sz + z), PLANK, linear("#7d5640"), 0.014)
    p.o.box((0.9, 0.08, 0.9), (sx, 0.36, sz), PLANK, linear("#a87850"), 0.016)
    p.o.lathe([(0.001, 0.4), (0.37, 0.4), (0.37, 0.5), (0.001, 0.5)], (sx, 0, sz), STONE, linear("#b3aa9c"), 28)
    runner = len(p.o.parts)  # turns with the spindle
    p.o.lathe([(0.34, 0.508), (0.36, 0.52), (0.36, 0.62), (0.34, 0.63), (0.07, 0.63), (0.07, 0.6)], (sx, 0, sz), STONE,
              linear("#c4bba9"), 28)
    for i in range(10):  # furrows dressed into the runner stone
        a = i * math.tau / 10
        p.o.box((0.24, 0.006, 0.014), (sx + math.cos(a) * 0.2, 0.633, sz + math.sin(a) * 0.2), STONE, linear("#8d857a"),
                rot=-a - 0.35)
    for y in (0.53, 0.6):
        ring = [(sx + math.cos(a) * 0.368, y, sz + math.sin(a) * 0.368) for a in np.linspace(0, math.tau, 29)]
        p.o.tube(ring, 0.009, METAL, linear(kit.IRON), 5)
    p.o.spin(4, runner)
    for s in (-1, 1):
        p.o.box((0.05, 0.42, 0.05), (sx + s * 0.3, 0.84, sz), PLANK, linear(kit.BEAM), 0.01)
    p.o.lathe([(0.07, 0.83), (0.27, 1.16), (0.25, 1.17), (0.06, 0.86)], (sx, 0, sz), PLANK, linear("#c89a6c"), 4,
              rot=math.pi / 4)
    p.o.lathe([(0.24, 1.14), (0.001, 1.18)], (sx, 0, sz), FLAT, linear("#e3c265"), 4, rot=math.pi / 4)
    p.o.box((0.13, 0.02, 0.42), (sx + 0.05, 0.36, sz + 0.56), PLANK, linear("#b98a62"), 0.005, rot=rot_x(0.5))
    kit.open_sack(p, rng, (sx + 0.06, FLOOR, sz + 0.82), "flour", 0)
    room.block(sx, sz, 0.47, 0.47)
    # gearing: water wheel axle -> pit wheel -> lantern on the upright shaft ->
    # great spur wheel -> stone nut on the spindle. Pitch circles touch.
    gx, gy, gz = PIT
    ux, uz = UPRIGHT

    def gear(centre, pitch, axis, teeth, phase, depth):
        """`phase`: angle of the first tooth, from +X towards +Y (axis z) or +Z (axis y)."""
        c = np.asarray(centre, float)
        u, v = (np.array([1.0, 0, 0]), np.array([0, 1.0, 0])) if axis == "z" else (np.array([1.0, 0, 0]), np.array([0, 0, 1.0]))
        radius = pitch - depth / 2
        for r_, rad in ((radius, 0.032), (radius * 0.22, 0.03)):
            p.o.tube([c + (u * math.cos(a) + v * math.sin(a)) * r_ for a in np.linspace(0, math.tau, 25)], rad, PLANK,
                     linear("#a87850"), 8)
        for k in range(4):
            a = k * math.pi / 2 + 0.4
            p.o.tube([c, c + (u * math.cos(a) + v * math.sin(a)) * radius], 0.028, PLANK, linear("#8a6246"), 6)
        for k in range(teeth):
            a = phase + k * math.tau / teeth
            d = u * math.cos(a) + v * math.sin(a)
            p.o.tube([c + d * radius, c + d * (radius + depth)], [0.022, 0.015], PLANK, linear("#c89a6c"), 6)

    start = len(p.o.parts)
    p.o.tube([(gx, gy, -room.full[1] - room.off[2] - 0.12), (gx, gy, gz + 0.14)], 0.075, PLANK, linear("#7d5640"), 14)
    gear((gx, gy, gz), PIT_PITCH, "z", PIT_TEETH, math.pi / 2, 0.085)
    p.o.spin(2, start)
    p.o.tube([(gx, 0.0, gz - 0.12), (gx, gy - 0.08, gz - 0.12)], 0.04, PLANK, linear(kit.BEAM), 8)  # bearing post

    lantern = PIT_PITCH * LANTERN_TEETH / PIT_TEETH
    spur = math.hypot(sx - ux, sz - uz) / (1 + NUT_TEETH / SPUR_TEETH)
    to_nut = math.atan2(sz - uz, sx - ux)
    start = len(p.o.parts)
    p.o.tube([(ux, 0.0, uz), (ux, room.height - 0.03, uz)], 0.055, PLANK, linear("#8a6246"), 12)
    # a gap of the lantern over the tooth on top of the pit wheel
    gear((ux, gy + PIT_PITCH, uz), lantern, "y", LANTERN_TEETH, -math.pi / 2 + math.pi / LANTERN_TEETH, 0.085)
    gear((ux, 1.48, uz), spur, "y", SPUR_TEETH, to_nut, 0.07)
    p.o.spin(3, start)
    start = len(p.o.parts)
    gear((sx, 1.48, sz), spur * NUT_TEETH / SPUR_TEETH, "y", NUT_TEETH, to_nut + math.pi + math.pi / NUT_TEETH, 0.07)
    p.o.tube([(sx, 1.56, sz), (sx, 0.62, sz)], 0.028, METAL, linear(kit.IRON), 8)
    p.o.spin(4, start)
    # the bearing beam over the spindle and the upright shaft
    p.o.box((math.hypot(ux - sx, uz - sz) + 0.25, 0.07, 0.07), ((sx + ux) / 2, 1.6, (sz + uz) / 2), PLANK,
            linear(kit.BEAM), 0.012, rot=math.atan2(-(uz - sz), ux - sx))
    room.block(gx, gz + 0.1, 0.55, 0.36)
    # stacked sacks, the beam scale, scoop, ladder to the loft, broom, mice
    for i, (x, z, y) in enumerate(((hx - 0.2, -0.6, 0), (hx - 0.2, -0.27, 0), (hx - 0.21, 0.05, 0), (hx - 0.21, -0.43, 0.3),
                                   (hx - 0.22, -0.11, 0.3), (hx - 0.23, -0.26, 0.58))):
        p.o.ball((x, FLOOR + 0.16 + y, z), (0.19, 0.17, 0.15), LINEN, kit.tint("#cdb88c", rng), 9, 14)
        p.o.lathe([(0.05, 0), (0.025, 0.035), (0.045, 0.075), (0.001, 0.07)], (x - 0.13, FLOOR + 0.27 + y, z), LINEN,
                  linear("#c4ac7e"), 10, rot=rot_z(0.7))
    room.block(hx - 0.22, -0.27, 0.23, 0.5)
    px = hx - 0.6
    p.o.tube([(px, FLOOR, -0.55), (px, 0.95, -0.55)], 0.025, PLANK, linear(kit.BEAM), 10)
    p.o.tube([(px - 0.28, 0.94, -0.55), (px + 0.28, 0.9, -0.55)], 0.014, METAL, linear(kit.IRON), 8)
    for s, y in ((-1, 0.62), (1, 0.58)):
        x = px + s * 0.28
        for dx in (-0.08, 0.08):
            p.o.tube([(x, 0.92 - 0.02 * (s + 1), -0.55), (x + dx, y, -0.55)], 0.003, METAL, linear(kit.IRON), 4)
        p.o.lathe([(0.001, y - 0.02), (0.07, y - 0.01), (0.11, y + 0.01)], (x, 0, -0.55), METAL, linear("#c9a45a"), 16)
    p.o.lathe([(0.04, 0.0), (0.055, 0.09), (0.001, 0.1)], (px - 0.28, 0.625, -0.55), METAL, linear(kit.IRON), 12)
    room.block(px, -0.55, 0.1, 0.1)
    lx = -hx + 0.14
    for s in (-1, 1):
        p.o.tube([(lx + 0.22, FLOOR, 0.55 + s * 0.15), (lx, room.height - 0.06, 0.55 + s * 0.15)], 0.022, PLANK,
                 linear(kit.WOOD), 8)
    for k in range(8):
        t = (k + 0.6) / 8.6
        p.o.tube([(lx + 0.22 - 0.22 * t, FLOOR + (room.height - 0.1) * t, 0.4), (lx + 0.22 - 0.22 * t,
                 FLOOR + (room.height - 0.1) * t, 0.7)], 0.013, PLANK, linear("#b98a62"), 6)
    room.block(lx + 0.1, 0.55, 0.15, 0.2)
    top = room.table(rng, -0.55, hz - 0.3, 0.6, 0.34, 0.38)
    p.o.lathe([(0.001, 0), (0.05, 0), (0.06, 0.07), (0.05, 0.075)], (-0.68, top, hz - 0.3), METAL, linear("#aab4bc"), 14)
    p.o.box((0.17, 0.03, 0.22), (-0.45, top + 0.015, hz - 0.32), LINEN, linear("#8f4f5a"), 0.006, rot=0.3)
    p.o.box((0.15, 0.012, 0.2), (-0.45, top + 0.036, hz - 0.32), FLAT, linear("#f2e3c6"), 0.003, rot=0.3)
    room.stool(-0.1, hz - 0.45)
    p.o.lathe([(0.001, FLOOR + 0.004), (0.3, FLOOR + 0.002)], (sx + 0.2, 0, sz + 0.9), FLAT, linear("#efe8d8"), 20)
    a, b = np.array([hx - 0.06, FLOOR, -0.85]), np.array([hx - 0.02, 1.05, -0.9])
    p.o.tube([a + (b - a) * 0.2, b], 0.015, PLANK, linear(kit.WOOD), 8)
    p.o.tube([a, a + (b - a) * 0.25], [0.085, 0.025], THATCH, linear("#e3b95e"), 12)
    for x, z, yaw in ((sx + 0.42, sz + 0.86, 2.0), (hx - 0.55, 0.75, -1.0)):
        r = rot_y(yaw)
        at = np.array([x, FLOOR, z])
        p.o.ball(at + [0, 0.028, 0], (0.028, 0.026, 0.045), FLAT, linear("#9a8f88"), 6, 10)
        p.o.ball(at + r @ [0, 0.035, 0.045], 0.019, FLAT, linear("#a89c94"), 5, 8)
        for s in (-1, 1):
            p.o.ball(at + r @ [s * 0.016, 0.056, 0.04], (0.011, 0.012, 0.005), FLAT, linear("#e8a8a8"), 4, 7)
        p.o.tube([at + r @ v for v in ((0, 0.015, -0.04), (0.02, 0.008, -0.08), (0.0, 0.008, -0.11))], 0.004, FLAT,
                 linear("#e8a8a8"), 4)
    room.pegs_and_tools(rng, hx - 0.02, 1.05, -0.75, -math.pi / 2)
    room.lamp(0.55, 0.45, 0.14, 1.1)
    room.lamp(-0.95, 0.15, 0.12, 0.8)


BUILDERS = {"h_bakery": bakery, "h_inn": inn, "h_mill": mill}


def build(name, spec, house, k=0):
    """The room of the k-th house of this model: same shell, its own household."""
    rng = random.Random(spec["seed"] * 101 + k * 7919)
    room = Room(spec, house)
    got = room.stair = spec.get("flight")
    room.who = joinery.household(name, k)
    if name in BUILDERS:
        # the builder furnishes what the stair leaves, then is moved beside it
        full = room.full = (room.hx, room.hz)
        dx, dz = {"back": (0, 1), "front": (0, -1), "left": (1, 0), "right": (-1, 0)}[got["wall"]]
        room.hx, room.hz = room.hx - abs(dx) * upstairs.STRIP / 2, room.hz - abs(dz) * upstairs.STRIP / 2
        off = room.off = np.array([dx, 0, dz]) * upstairs.STRIP / 2
        BUILDERS[name](room, rng)
        moved = Piece()
        moved.stamp(room.p, tuple(off))
        room.p, room.blocks = moved, [[x + off[0], z + off[2], a, b] for x, z, a, b in room.blocks]
        room.hx, room.hz = full
    else:
        homes.furnish(room, rng, name, k)
        if room.missed:
            print("interior %s %d: no room for %s" % (name, k, ", ".join(room.missed)))
    # on what is left free of the walls: curtains, candles, the trade
    joinery.decorate(room.p, random.Random(spec["seed"] * 7 + k), room.who, room.hx, room.hz, room.height - 0.02,
                     room.walls, got["taken"] if got else ())
    room.p.stamp(room.base, (0, 0, 0))
    keep = len(room.blocks)
    for x0, x1, z0, z1 in (got["taken"] if got else ()):
        room.block((x0 + x1) / 2, (z0 + z1) / 2, (x1 - x0) / 2, (z1 - z0) / 2)
    realism.clutter(room, rng)
    del room.blocks[keep:]  # nothing may wall the stair off
    realism.age(room.p, room.hx, room.hz, room.door, room.p.lamps)
    room.upper = None
    if got and got["kind"] == "loft":
        room.upper = upstairs.barn_loft(room, got)
        upstairs.steps(room.p, rng, got)
    elif got:
        upstairs.steps(room.p, rng, got)
        jetty = spec["volumes"][0].get("jetty", 0.14)
        room.upper = upstairs.room_upstairs(room, got, name, k, spec["volumes"][0], room.upper_holes, jetty)
    gone = support.drop_unsupported(room.p.o, FLOOR)
    if gone:
        print("interior %s %d: %d unsupported triangles left out" % (name, k, gone))
    return room
