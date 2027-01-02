"""Stairs and upper floors (civilisation.md 3.7). Everything is in the house
frame; build.py turns it into world coordinates.

A rectangle is [x0, x1, z0, z1]. A stair runs along a wall given as `wall`
(back, left, right, front), in that wall's frame: u along it, v into the room."""
import math
import random

import numpy as np

import homes
import houses
import joinery
import kit
from kit import Piece
from mesh import THATCH, linear, rot_y, rot_z

PLANK = kit.PLANK
# stair widths, widest first: 0.90 m lets the hero (0.82 m) up, 0.86 where it
# leaves more furniture, 0.66 m is what the smallest houses can hold
WIDTHS = (0.90, 0.86, 0.66)
# 0.90 m fits nowhere in these; 0.86 to 0.88 m fits, but sends the hero through
# the floor above (h_potion), loses a bed (h_flower) or crowds the camera (h_tower)
NARROW = ("h_potion", "h_flower", "h_tower")
WIDE = WIDTHS[0]
CLEAR = WIDE + 0.03
TAN = math.tan(math.radians(39))
APPROACH, ARRIVAL = 0.45, 0.6
STRIP = 0.74                     # what a built room gives up to its stair

# name -> preferred (kind, walls); "L" turns in a corner, "I" runs along a wall
PLANS = {"h_bakery": "I", "h_inn": "I", "h_mill": "I", "h_potion": "L", "h_tea": "I", "h_flower": "L",
         "h_tall": "I", "h_narrow": "L", "h_long": "I", "h_stone": "L", "h_tower": "L", "h_barn": "loft"}
LOFT = 1.3


def widen(w):
    """The width of the stair of the house being built."""
    global WIDE, CLEAR
    WIDE, CLEAR = w, w + 0.03


def frame(wall, hx, hz):
    r = rot_y(homes.WALLS[wall])
    deep = hz if wall in ("back", "front") else hx
    along = hx if wall in ("back", "front") else hz
    return (lambda u, v: r @ [u, 0.0, v - deep]), along, 2 * deep


def rect(at, u0, u1, v0, v1):
    a, b = at(u0, v0), at(u1, v1)
    return [float(min(a[0], b[0])), float(max(a[0], b[0])), float(min(a[2], b[2])), float(max(a[2], b[2]))]


def overlap(a, b, m=0.01):
    return a[0] < b[1] - m and a[1] > b[0] + m and a[2] < b[3] - m and a[3] > b[2] + m


def door_zone(door, hx, hz):
    x, z, w, _, yaw = door
    nx, nz = math.sin(yaw), math.cos(yaw)
    if abs(nz) > 0.5:
        return [x - w / 2 - 0.1, x + w / 2 + 0.1, *sorted((nz * hz, nz * (hz - 0.65)))]
    return [*sorted((nx * hx, nx * (hx - 0.65))), z - w / 2 - 0.1, z + w / 2 + 0.1]


def corridor(x, z, half=0.45):
    """From a point to the middle of the room, kept free of furniture."""
    return [[min(x, 0) - half, max(x, 0) + half, z - half, z + half], [-half, half, min(z, 0) - half, max(z, 0) + half]]


def stair(kind, wall, flip, hx, hz, top):
    """Flights, landing, the hole above and the rails, or None if it does not fit."""
    at0, half, depth = frame(wall, hx, hz)
    s = -1.0 if flip else 1.0
    at = lambda u, v: at0(s * u, v)
    low, high = 0.045, top
    y_open = top - 0.99                       # above this the floor overhead is in the way
    if kind == "I":
        run = (high - low) / TAN
        u0 = half - ARRIVAL - run
        if u0 - APPROACH < -half - 0.001 or depth < CLEAR + 0.75:
            return None
        v = WIDE / 2 + 0.02
        a, b = at(u0, v), at(u0 + run, v)
        cut = u0 + run * max(0.0, (y_open - low) / (high - low))
        return {"wall": wall, "kind": kind, "width": WIDE,
                "flights": [((a[0], low, a[2]), (b[0], high, b[2]))], "landing": None,
                "taken": [rect(at, u0 - APPROACH, u0 + run + 0.25, 0, CLEAR)],
                "foot": at(u0 - 0.25, CLEAR / 2 + 0.05), "head": at(u0 + run + 0.3, CLEAR / 2 + 0.05),
                "arrive": rect(at, u0 + run, half, 0, CLEAR + 0.1),
                "holes": [rect(at, cut, u0 + run, 0, CLEAR)],
                "rails": [rect(at, cut - 0.05, u0 + run, CLEAR, CLEAR + 0.05),
                          rect(at, cut - 0.05, cut, 0, CLEAR)]}
    mid = (low + high) / 2
    run = (high - low) / 2 / TAN
    edge = -half + CLEAR
    v1 = CLEAR + run
    if edge + run + ARRIVAL > half + 0.001 or v1 + APPROACH > depth + 0.001:
        return None
    mu, v = -half + WIDE / 2 + 0.02, WIDE / 2 + 0.02
    a0, a1 = at(mu, v1), at(mu, CLEAR)
    b0, b1 = at(edge, v), at(edge + run, v)
    # how far down the first flight the floor above must stay open
    f = min(1.0, max(0.0, (mid - y_open) / (mid - low)))
    vcut = CLEAR + run * f
    holes = [rect(at, -half, edge + run, 0, CLEAR), rect(at, -half, edge, CLEAR, vcut)]
    return {"wall": wall, "kind": kind, "width": WIDE,
            "flights": [((a0[0], low, a0[2]), (a1[0], mid, a1[2])), ((b0[0], mid, b0[2]), (b1[0], high, b1[2]))],
            "landing": (rect(at, -half, edge, 0, CLEAR), mid),
            "taken": [rect(at, -half, edge + run + 0.25, 0, CLEAR), rect(at, -half, edge, 0, v1 + APPROACH)],
            "foot": at(mu, v1 + 0.22), "head": at(edge + run + 0.3, v),
            "arrive": rect(at, edge + run, half, 0, CLEAR + 0.1),
            "holes": holes,
            "rails": [rect(at, edge, edge + run, CLEAR, CLEAR + 0.05), rect(at, edge, edge + 0.05, CLEAR, vcut),
                      rect(at, -half, edge, vcut, vcut + 0.05)]}


def candidates(name, door, hx, hz, top):
    """Every stair that fits and leaves the way in free, preferred kind first.
    build.py keeps the first one the walk accepts."""
    if PLANS[name] == "loft":
        yield loft(door, hx, hz)
        return
    kind = PLANS[name]
    zone = door_zone(door, hx, hz)
    for k in (kind, "L" if kind == "I" else "I"):
        for wall in ("back", "left", "right", "front"):
            for flip in (False, True):
                got = stair(k, wall, flip, hx, hz, top)
                if got and not any(overlap(r, zone) for r in got["taken"]):
                    yield got


def loft(door, hx, hz):
    """The barn: a hay loft over the back half, a flight along a side up to it."""
    run = (LOFT - 0.045) / TAN
    edge = -hz + max(1.15, 2 * hz - run - APPROACH - 0.1)
    x = -hx + WIDE / 2 + 0.02
    return {"wall": "left", "kind": "loft", "width": WIDE,
            "flights": [((x, 0.045, edge + run), (x, LOFT, edge))], "landing": None,
            "taken": [[-hx, -hx + CLEAR, edge, edge + run + APPROACH]],
            "foot": np.array([x, 0.0, edge + run + 0.2]), "head": np.array([x, 0.0, edge - 0.3]),
            "arrive": [-hx, -hx + CLEAR, edge - 0.6, edge], "holes": [],
            "floor": [-hx, hx, -hz, edge],
            "rails": [[-hx + CLEAR, hx, edge - 0.05, edge]]}


def cut_cells(x0, x1, z0, z1, holes):
    """The rectangle minus the holes, as rectangles."""
    xs = sorted({x0, x1, *[v for h in holes for v in h[:2] if x0 < v < x1]})
    zs = sorted({z0, z1, *[v for h in holes for v in h[2:] if z0 < v < z1]})
    for a, b in zip(xs, xs[1:]):
        for c, d in zip(zs, zs[1:]):
            mx, mz = (a + b) / 2, (c + d) / 2
            if b - a > 1e-3 and d - c > 1e-3 and not any(h[0] < mx < h[1] and h[2] < mz < h[3] for h in holes):
                yield a, b, c, d


def steps(p, rng, got):
    wood = linear("#9a6d4a")
    for a, b in got["flights"]:
        a, b = np.array(a, float), np.array(b, float)
        d = b - a
        run = math.hypot(d[0], d[2])
        along = np.array([d[0] / run, 0.0, d[2] / run])
        side = np.array([-along[2], 0.0, along[0]])
        yaw = math.atan2(along[0], along[2])
        n = max(3, int(math.ceil(d[1] / 0.17)))
        for i in range(n):
            y = a[1] + d[1] * (i + 1) / n
            c = a + along * run * (i + 0.5) / n
            p.o.box((WIDE - 0.04, 0.04, run / n + 0.03), (c[0], y - 0.02, c[2]), PLANK,
                    wood * rng.uniform(0.88, 1.12), 0.008, rot=rot_y(yaw))
            p.o.box((WIDE - 0.08, d[1] / n - 0.04, 0.02), tuple(c * [1, 0, 1] + along * (-run / n / 2 + 0.02)
                    + [0, y - d[1] / n / 2 - 0.02, 0]), PLANK, wood * 0.72, rot=rot_y(yaw))
        for s in (-1, 1):  # stringers
            off = side * s * (WIDE / 2 - 0.036)  # inside the flight: nobody stands beside it
            p.o.tube([tuple(a + off + [0, -0.02, 0]), tuple(b + off + [0, -0.06, 0])], 0.035, PLANK, wood * 0.6, 6)
    if got["landing"]:
        (x0, x1, z0, z1), h = got["landing"]
        p.o.box((x1 - x0, 0.06, z1 - z0), ((x0 + x1) / 2, h - 0.03, (z0 + z1) / 2), PLANK, wood, 0.01)
        for x in (x0 + 0.06, x1 - 0.06):
            for z in (z0 + 0.06, z1 - 0.06):
                p.o.box((0.07, h - 0.1, 0.07), (x, (h - 0.1) / 2 + 0.04, z), PLANK, wood * 0.65, 0.01)


def railing(p, rails, y):
    iron, wood = linear(kit.IRON), linear("#7d5537")
    for x0, x1, z0, z1 in rails:
        along_x = x1 - x0 > z1 - z0
        a = np.array([x0, y, (z0 + z1) / 2] if along_x else [(x0 + x1) / 2, y, z0])
        b = np.array([x1, y, (z0 + z1) / 2] if along_x else [(x0 + x1) / 2, y, z1])
        n = max(1, int(np.linalg.norm(b - a) / 0.16))
        for i in range(n + 1):
            c = a + (b - a) * i / n
            p.o.tube([tuple(c), tuple(c + [0, 0.53, 0])], 0.011, kit.METAL, iron, 6)
        p.o.tube([tuple(a + [0, 0.55, 0]), tuple(b + [0, 0.55, 0])], 0.028, PLANK, wood, 9)


# what stands upstairs: (quilt, wall colour, pieces, pictures, rug)
def _beds(q):
    return (homes.bed(q), 0.56, 0.93, homes.L, False)


def _p(fn, width, depth, sides=homes.B, tall=False):
    return (fn, width, depth, sides, tall)


def upstairs_list(name, k):
    shelf = lambda what: _p(homes.shelves(what), 0.66, 0.21, homes.R, True)
    chest, plant = _p(homes.chest, 0.48, 0.3, homes.L), _p(homes.plant, 0.28, 0.28, homes.F)
    table = _p(homes.dining(True, "cake"), 0.82, 0.46, homes.R)
    sets = {
        "h_bakery": ("#c2704a", "#cbb89a", [_beds("#c2704a"), _p(homes.cradle, 0.45, 0.55, homes.R), chest, plant], 2),
        "h_inn": ("#5d86a8", "#b7a78c", [_beds("#5d86a8"), _beds("#c8574a"), _beds("#6f9a58"), _beds("#d9a860"),
                                         chest, shelf("cloth")], 3),
        "h_mill": ("#d9776a", "#bfb6a2", [_beds("#d9776a"), _p(homes.wheel, 0.55, 0.4), _p(homes.barrel, 0.38, 0.38),
                                          _p(homes.basket("wool"), 0.32, 0.32), chest], 1),
        "h_potion": ("#4f5a8f", "#8f9488", [_beds("#4f5a8f"), shelf("books"), shelf("vials"), plant], 1),
        "h_tea": ("#5fb3a8", "#c9b49a", [table, _beds("#5fb3a8"), shelf("plates"), chest, plant], 3),
        "h_flower": ("#8a78b8", "#c8bd9a", [_beds("#8a78b8"), _p(homes.easel, 0.44, 0.34, homes.B, True), plant,
                                            plant, chest], 2),
        "h_tall": ("#e0a043", "#a9b0ac", [shelf("books"), _p(homes.clock, 0.28, 0.2, homes.B, True), table,
                                          _beds("#8f4f5a"), chest], 4),
        "h_narrow": ("#8f4f5a", "#c2ad90", [_beds("#8f4f5a"), shelf("books"), chest], 2),
        "h_long": ("#d9a860", "#d0bb98", [_beds("#c8574a"), _beds("#5d86a8"), _beds("#e8cfa0"),
                                          _p(homes.loom, 0.74, 0.44), _p(homes.cradle, 0.45, 0.55, homes.L), chest], 2),
        "h_stone": ("#6f8f86", "#a89d8a", [_beds("#6f8f86"), _p(homes.loom, 0.74, 0.44), chest,
                                           _p(homes.basket("wool"), 0.32, 0.32)], 1),
        "h_tower": ("#3f7f78", "#b5ab98", [_p(homes.clock, 0.28, 0.2, homes.B, True), shelf("books"), table, chest], 2),
    }
    quilt, wall, pieces, pictures = sets[name]
    if k:  # the second household of a model arranges its own
        pieces = pieces[::-1]
        wall = "#b9ae9c"
    return quilt, wall, pieces, pictures


def storey(volume):
    return volume.get("upper", houses.UPPER)


def vault(p, volume, top, hx, hz, colour, under=0.08):
    """The attic left open: plank lining under the two roof slopes, up to `cap`
    metres above the walls (collar beams there), and the gable walls that close
    it. `hx`, `hz`: inner half sizes of the room; `top`: height of its walls."""
    cap, rise = volume["cap"], volume.get("rise")
    across_x = abs(math.sin(volume.get("yaw", 0.0))) < 0.5      # the ridge runs along Z
    half, long = (hx, hz) if across_x else (hz, hx)
    roof = volume["w"] / 2 + (volume.get("jetty", 0.14) if volume.get("floors", 2) > 1 else 0)
    height = lambda u: min(cap, max(0.0, rise * (1 - abs(u) / roof) - under))
    knees = [roof * (1 - (cap + under) / rise), roof * (1 - under / rise)]
    us = sorted({-half, half, *[s * u for u in knees for s in (-1, 1) if 0 < u < half]})
    q = Piece()
    board, beam = linear("#a37c59"), linear(kit.BEAM)

    def face(a, b, c, d, material, col, normal):
        if np.dot(np.cross(np.subtract(b, a), np.subtract(d, a)) + np.cross(np.subtract(c, a), np.subtract(d, a)),
                  normal) < 0:
            a, b, c, d = b, a, d, c
        q.o.quad(a, b, c, d, material, col, 0.45, normal=None)

    for u0, u1 in zip(us, us[1:]):
        y0, y1 = top + height(u0), top + height(u1)
        normal = np.array([y1 - y0, -(u1 - u0), 0.0])
        face((u0, y0, -long), (u1, y1, -long), (u1, y1, long), (u0, y0, long), PLANK, board,
             normal / np.linalg.norm(normal))
        for s in (-1, 1):  # the gable above the wall
            if max(y0, y1) - top > 1e-3:
                face((u0, top, s * long), (u1, top, s * long), (u1, y1, s * long), (u0, y0, s * long),
                     kit.PLASTER, colour, (0, 0, -s))
    for s in (-1, 1):  # the little of the side wall under the slope
        if height(half) > 1e-3:
            face((s * half, top, -long), (s * half, top, long), (s * half, top + height(half), long),
                 (s * half, top + height(half), -long), kit.PLASTER, colour, (-s, 0, 0))
        q.o.box((0.09, 0.09, 2 * long), (s * (half - 0.04), top + height(half) - 0.05, 0), PLANK, beam, 0.012)
    n = max(2, int(2 * long / 0.85))
    for i in range(n + 1):
        v = -long + 0.05 + i * (2 * long - 0.1) / n
        for u0, u1 in zip(us, us[1:]):  # rafters, then the collar across
            y0, y1 = top + height(u0), top + height(u1)
            flat = abs(y1 - y0) < 1e-4
            q.o.box((math.hypot(u1 - u0, y1 - y0), 0.07, 0.08), ((u0 + u1) / 2, (y0 + y1) / 2 - 0.035, v), PLANK,
                    beam, 0 if flat else 0.01, rot=rot_z(math.atan2(y1 - y0, u1 - u0)))
    p.stamp(q, (0, 0, 0), 0.0 if across_x else math.pi / 2)
    return lambda x, z: top + height(x if across_x else z)     # the lining above a place


def room_upstairs(room, got, name, k, volume, holes, jetty):
    """The storey above: returns its data; its mesh is added to room.p."""
    rng = random.Random(len(name) * 977 + k * 31 + sum(map(ord, name)))
    g = room.height
    hx, hz = room.hx + jetty, room.hz + jetty
    y = g + 0.03
    head = storey(volume) - 0.045     # above the upper floor
    up = type(room).__new__(type(room))
    up.__dict__.update(p=Piece(), hx=hx, hz=hz, height=head + 0.045 + 0.02, holes=holes, blocks=[],
                       door=(0.0, 99.0, 0.1, 0.1, 0.0), rng=rng, hung=[], high=[], missed=[])
    quilt, _, pieces, pictures = upstairs_list(name, k)
    who = joinery.household(name, k)
    layer, col = joinery.wall_finish(who)
    shown = []
    p = up.p
    wood = linear("#a87c58")
    for a, b, c, d in cut_cells(-hx, hx, -hz, hz, got["holes"]):
        x = a
        while x < b - 1e-3:
            w = min(0.19, b - x)
            p.o.box((w - 0.006, 0.04, d - c - 0.004), (x + w / 2, 0.025, (c + d) / 2), PLANK,
                    wood * rng.uniform(0.84, 1.14), 0.004, skip=("-y",))
            x += w
        # the boards seen from the storey below
        p.o.quad((a, 0.002, c), (b, 0.002, c), (b, 0.002, d), (a, 0.002, d), PLANK, wood * 0.7, 0.45,
                 normal=(0, -1, 0))
    top = up.height - 0.02
    for i, yaw in enumerate((0.0, math.pi / 2, math.pi, -math.pi / 2)):
        half, out = (hx, hz) if i % 2 == 0 else (hz, hx)
        cuts = []
        for h in holes:
            if abs(math.remainder(h[5] - yaw, math.tau)) < 0.1:
                local = rot_y(-yaw) @ [h[0], 0, h[1]]
                cuts.append((-float(local[0]), h[2] - (y - 0.045), h[3], h[4]))  # the wall starts at the storey
        shown.append(cuts)
        q = Piece()
        houses.wall(q.o, -half, half, 0.0, top, cuts, layer, col, 0, damp=False)
        joinery.dress(q, rng, who, half, top, cuts)
        q.o.box((2 * half, 0.07, 0.018), (0, 0.08, 0.009), PLANK, linear(kit.BEAM), 0.006, skip=("-z",))
        p.stamp(q, rot_y(yaw) @ [0, 0, out], yaw + math.pi)
    if volume.get("cap"):
        lining = vault(p, volume, top, hx, hz, col)
    else:
        p.o.quad((-hx, top, -hz), (hx, top, -hz), (hx, top, hz), (-hx, top, hz), PLANK, linear("#a37c59"), 0.45,
                 normal=(0, -1, 0))
        for i in range(max(2, int(2 * hx / 0.7)) + 1):
            x = -hx + 0.05 + i * (2 * hx - 0.1) / max(2, int(2 * hx / 0.7))
            p.o.box((0.085, 0.08, 2 * hz), (x, top - 0.04, 0), PLANK, linear(kit.BEAM), 0.012, skip=("+y",))
    shell = len(p.o.parts), len(p.f.parts)
    railing(p, got["rails"], 0.045)
    fit = homes.Fitter(up)
    fit.taken = [list(r) for r in got["holes"] + got["rails"] + [got["arrive"]]]
    fit.tight = fit.taken + corridor(got["head"][0], got["head"][2], 0.25)
    fit.taken += corridor(got["head"][0], got["head"][2])
    up.high = [list(r) for r in got["holes"]]
    left = []
    for piece in pieces:
        fn, width, depth, sides, tall = piece
        if not fit.put(fn, width, depth, sides, tall):
            left.append(piece)
        elif tall:
            up.high.append(fit.taken[-1])
    fit.again(left)
    if up.missed:
        print("upstairs: no room for %s" % ", ".join(up.missed))
    for i in range(pictures):
        fit.hang(lambda q, r, at: homes.painting(q, r, at), 0.34, 0.92)
    # furniture only: the floor and the walls would fill every spot
    things = Piece()
    things.o.parts, things.f.parts = p.o.parts[shell[0]:], p.f.parts[shell[1]:]
    del p.o.parts[shell[0]:], p.f.parts[shell[1]:]
    joinery.decorate(things, random.Random(k + 41), who, hx, hz, top, shown, got["holes"] + got["rails"], lamps=False)
    p.o.parts += things.o.parts
    p.f.parts += things.f.parts
    up.rug(rng, 0.1, 0.1, min(0.5, hx * 0.45), min(0.34, hz * 0.35), [quilt, "#e8cfa0", quilt])
    if volume.get("cap"):
        up.height = lining(0.2, 0.15) + 0.02      # the cord goes up to the lining
    up.lamp(0.2, 0.15, 0.12 if volume.get("cap") else 0.04, 0.9)
    base = y - 0.045
    room.p.stamp(p, (0, base, 0))
    # walls of the storey: the four faces, then the furniture
    t = 0.2
    walls = [[-hx - t, hx + t, -hz - t, -hz], [-hx - t, hx + t, hz, hz + t], [-hx - t, -hx, -hz, hz],
             [hx, hx + t, -hz, hz]]
    walls += [[bx - ex, bx + ex, bz - ez, bz + ez] for bx, bz, ex, ez in up.blocks]
    return {"floor": y, "eave": base + top, "ceiling": base + top + volume.get("cap", 0.0), "floors": [[-hx, hx, -hz, hz]], "holes": got["holes"],
            "walls": walls, "rails": got["rails"], "name": "bedroom", "missed": up.missed,
            "reach": y + houses.UPPER - 0.09}   # collisions stop where the flat ceiling was


def barn_loft(room, got):
    rng = random.Random(5)
    x0, x1, z0, z1 = got["floor"]
    p = room.p
    wood = linear("#8a6446")
    x = x0
    while x < x1 - 1e-3:
        w = min(0.2, x1 - x)
        p.o.box((w - 0.008, 0.05, z1 - z0), (x + w / 2, LOFT - 0.025, (z0 + z1) / 2), PLANK,
                wood * rng.uniform(0.82, 1.15), 0.006)
        x += w
    p.o.box((x1 - x0, 0.1, 0.1), ((x0 + x1) / 2, LOFT - 0.1, z1 - 0.06), PLANK, linear(kit.BEAM), 0.012)
    for x in (-0.3, x1 - 0.12):
        p.o.box((0.1, LOFT - 0.15, 0.1), (x, (LOFT - 0.15) / 2 + 0.04, z1 - 0.06), PLANK, linear(kit.BEAM), 0.012)
    railing(p, got["rails"], LOFT)
    hay = linear("#c9a455")
    blocks = []
    for x, z, s in ((x1 - 0.4, z0 + 0.34, 1.0), (x1 - 1.1, z0 + 0.3, 0.85), (x0 + 0.45, z0 + 0.3, 0.9)):
        p.o.box((0.6 * s, 0.36 * s, 0.42 * s), (x, LOFT + 0.18 * s, z), THATCH,
                hay * rng.uniform(0.85, 1.1), 0.09)
        blocks.append([x - 0.3 * s, x + 0.3 * s, z - 0.21 * s, z + 0.21 * s])
    ceil = room.height - 0.02
    return {"floor": LOFT, "ceiling": ceil, "floors": [got["floor"]], "holes": [],
            "walls": [[x0 - 0.2, x1 + 0.2, z0 - 0.2, z0], [x0 - 0.2, x0, z0, z1], [x1, x1 + 0.2, z0, z1]] + blocks,
            "rails": got["rails"], "name": "loft", "missed": []}
