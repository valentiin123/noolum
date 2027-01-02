"""Finds detached pieces: everything built must hang, by contact, from the
ground or the water.

    python3 art/village/check.py [--all]               (needs numpy and scipy)
    It also walks from the street into every room with the collision shapes.

    python3 art/village/check.py --modules [name...]   each module alone, fast

Reads out/. Near level of the village and the countryside. A piece is a set of
triangles sharing corners; two pieces touch when their surfaces fall in the same
small voxel. Leaves get a wider reach (their twigs are not modelled). Exit code
1 when something solid floats.
"""

import collections
import json
import math
import pathlib
import sys

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

import build
import coplanar
import floors
import surfaces
import lodcolour
from support import link, pieces, samples
from mesh import MOSS
from render import read_glb

OUT = pathlib.Path(__file__).resolve().parent / "out"
AIRBORNE = ("#butterflies",)
SOLID_REACH, LEAF_REACH = 0.05, 0.13
FAR_REACH = 0.35


def scene(place, far):
    """Vertices, triangles as indices into them (n,3), owner tag index and
    foliage flag."""
    verts, corners, owner, leaf, tags, count = [], [], [], [], [], 0

    def add(tag, info, inst, foliage):
        nonlocal count
        v, i = read_glb(OUT / info["file"])
        x, y, z, yaw, s = inst
        c, q = math.cos(yaw), math.sin(yaw)
        m = np.array([[c, 0, q], [0, 1, 0], [-q, 0, c]])
        verts.append((v[:, :3] * s) @ m.T + [x, y, z])
        t = i.reshape(-1, 3).astype(np.int64) + count
        corners.append(t)
        count += len(v)
        owner.append(np.full(len(t), len(tags)))
        leaf.append(np.full(len(t), foliage))
        tags.append((tag, [round(float(a), 2) for a in (x, y, z)]))

    for name, sector in place["sectors"].items():
        if (sector["kind"] == "horizon") == far:
            for kind, info in sector["lods"][0].items():
                add(name, info, (0, 0, 0, 0, 1), kind == "foliage")
    if not far:
        for room in place.get("interiors", []):
            for kind, info in room["mesh"].items():
                add("in_" + room["name"], info, room["transform"] + [1.0], kind == "foliage")
        for name, module in place["kit"].items():
            for inst in place["instances"].get(name, []):
                for kind, info in module["lods"][0].items():
                    add(name, info, inst, kind == "foliage")
    return np.concatenate(verts), np.concatenate(corners), np.concatenate(owner), np.concatenate(leaf), tags


def floating(place, far=False):
    verts, corner, owner, leaf, tags = scene(place, far)
    tris = verts[corner]
    comp = pieces(tris)
    ncomp = comp.max() + 1
    reach = FAR_REACH if far else SOLID_REACH

    # contact with the land or the water
    v = tris.reshape(-1, 3)
    # once per vertex, not per corner: most are shared
    if far:
        ground = np.array([build.land(x, z) for x, z in verts[:, [0, 2]]])
    else:
        ground = build.height(verts[:, 0], verts[:, 2])
    ground = ground[corner.reshape(-1)]
    wet = v[:, 1] < build.WATER_Y + 0.05
    wet[wet] = build.stream_distance(v[wet, 0], v[wet, 2]) < 0.2
    touching = (v[:, 1] - ground < (0.12 if far else 0.05)) | wet
    grounded = np.zeros(ncomp, bool)
    np.logical_or.at(grounded, np.repeat(comp, 3), touching)
    # what lies flat on the ground holds nothing that does not touch the ground itself
    lying = (np.abs(v[:, 1] - ground) < 0.03).reshape(-1, 3).all(1)
    keep = np.nonzero(~lying)[0]
    views = [(reach, ~leaf[keep])] + ([] if far else [(LEAF_REACH, None)])
    label, *wider = link(tris[keep], comp[keep], ncomp, reach * (0.9 if far else 1.1), views)
    held = np.zeros(label.max() + 1, bool)
    np.logical_or.at(held, label, grounded)
    supported = held[label]
    if not far:  # leaves: a wider reach, hanging from anything already held
        label, = wider
        held = np.zeros(label.max() + 1, bool)
        np.logical_or.at(held, label, supported | grounded)
        leafy = np.ones(ncomp, bool)
        np.logical_and.at(leafy, comp, leaf)
        supported = np.where(leafy, held[label], supported)

    lo, hi = np.full((ncomp, 3), 1e9), np.full((ncomp, 3), -1e9)
    np.minimum.at(lo, np.repeat(comp, 3), v)
    np.maximum.at(hi, np.repeat(comp, 3), v)
    first = np.zeros(ncomp, int)
    first[comp] = np.arange(len(comp))
    area = np.zeros(ncomp)
    np.add.at(area, comp, np.linalg.norm(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0]), axis=1) / 2)
    out = []
    for c in np.nonzero(~supported)[0]:
        t = first[c]
        tag, at = tags[owner[t]]
        if area[c] < (0.05 if far else 0.0004):
            continue
        centre = (lo[c] + hi[c]) / 2
        out.append({"module": tag, "at": at, "centre": [round(float(a), 2) for a in centre],
                    "size": [round(float(a), 2) for a in hi[c] - lo[c]], "leaf": bool(leaf[t]),
                    "height": round(float(lo[c, 1] - build.height(centre[0], centre[2])), 2), "area": float(area[c])})
    return out, ncomp


def alone(place, names):
    """Each module by itself on flat ground: the fast loop while modelling."""
    for name in names or sorted(place["kit"]):
        if name not in place["instances"] or name in AIRBORNE:
            continue
        one = {"sectors": {}, "kit": {name: place["kit"][name]}, "instances": {name: [[0, 0, 0, 0, 1]]}}
        flat, build.height = build.height, lambda x, z: np.zeros(np.shape(x))
        found, _ = floating(one)
        build.height = flat
        solid = [f for f in found if not f["leaf"]]
        if solid:
            worst = max(solid, key=lambda f: f["area"])
            print("  %-18s %4d solid  e.g. centre %s size %s" % (name, len(solid), worst["centre"], worst["size"]))


def walkable(place, radius=0.28, cell=0.05):
    """Flood fill from just outside each door to the middle of its room, with
    the engine's collision shapes. Returns the rooms that cannot be reached."""
    col, bad = place["collision"], []
    for room in place.get("interiors", []):
        door = room["portals"][0]
        x0, z0 = door["center"][0], door["center"][2]
        nx, nz = math.sin(door["yaw"]), math.cos(door["yaw"])
        swapped = set(room["collision"]["replaces_boxes"])
        boxes = [b for i, b in enumerate(col["boxes_x_z_hx_hz_yaw"]) if i not in swapped] + room["collision"]["boxes_x_z_hx_hz_yaw"]
        axis = np.arange(-4, 4, cell)
        gx, gz = np.meshgrid(x0 + axis, z0 + axis)
        free = np.ones(gx.shape, bool)
        for bx, bz, hx, hz, yaw in boxes:
            c, s = math.cos(yaw), math.sin(yaw)
            lx, lz = c * (gx - bx) - s * (gz - bz), s * (gx - bx) + c * (gz - bz)
            free &= np.hypot(np.maximum(np.abs(lx) - hx, 0), np.maximum(np.abs(lz) - hz, 0)) >= radius
        for bx, bz, r in col["circles_xz_r"]:
            free &= np.hypot(gx - bx, gz - bz) >= r + radius
        label, _ = ndimage.label(free)
        at = lambda x, z: label[int(round((z - z0 - axis[0]) / cell)), int(round((x - x0 - axis[0]) / cell))]
        start = at(x0 + nx * 0.75, z0 + nz * 0.75)
        cx, cz = room["room"]["center"][0], room["room"]["center"][2]
        inside = (np.hypot(gx - cx, gz - cz) < 0.7) & (label == start)
        if not start or not inside.any():
            bad.append(room["name"])
        else:
            print("walk: %s reached, %.1f m2 of floor" % (room["name"], (label == start)[
                (np.abs(gx - cx) < 3) & (np.abs(gz - cz) < 3) & (np.hypot(gx - x0, gz - z0) < 3)].sum() * cell * cell))
    return bad


MOSS_REACH = 0.07


def lifted_moss():
    """Moss has to lie on what carries it: every mossy corner of a house is
    close to a surface that is not moss. Returns {house: corners too far}."""
    bad = {}
    for name, spec in build.SPECS.items():
        mossy, bare = [], []
        for part in build.houses.build(spec, 0).o.parts:
            (mossy if part[5][0, 0] == MOSS else bare).append(part[0][part[6]])
        if not mossy:
            continue
        points = cKDTree(samples(np.concatenate(bare), 0.025)[0])
        far = int((points.query(np.concatenate(mossy).reshape(-1, 3))[0] > MOSS_REACH).sum())
        if far:
            bad[name] = far
    return bad


COLOUR_TOLERANCE = 0.06  # relative gap of any linear channel between two levels


def colour_levels(place):
    """Same mean colour from near to far: every module and ground sector with two
    levels, and every cluster against the far levels it replaces.
    Returns [(name, gap)] above the tolerance."""
    layers = lodcolour.layer_colours(OUT / "textures" / "albedo.png")
    bad, gaps, cache = [], [], {}

    def mean(entry, level):
        key = (entry, level)
        if key not in cache:
            item = place["kit"].get(entry) or place["sectors"][entry]
            cache[key] = lodcolour.mean(OUT, item["lods"][min(level, len(item["lods"]) - 1)], layers)
        return cache[key]

    def compare(name, a, b):
        gap = float(np.max(np.abs(b - a) / np.maximum(a, 0.02)))
        gaps.append(gap)
        if gap > COLOUR_TOLERANCE:
            bad.append((name, round(gap, 3)))

    for name, item in [*place["kit"].items(), *place["sectors"].items()]:
        if len(item["lods"]) > 1 and item["lods"][1]:
            compare(name, mean(name, 0)[0], mean(name, 1)[0])
    for cluster in place["clusters"]:
        total, area = 0, 0
        for name, members in cluster["members"].items():
            if name.startswith("backs_"):
                continue
            colour, a = mean(name, 1)
            for i in members:
                s = place["instances"][name][i][4] ** 2
                total, area = total + colour * a * s, area + a * s
        compare(cluster["name"], total / area, lodcolour.mean(OUT, cluster["mesh"], layers)[0])
    print("colour: %d pairs, median gap %.2f %%, worst %.2f %%, over %.0f %%: %s" % (
        len(gaps), np.median(gaps) * 100, max(gaps) * 100, COLOUR_TOLERANCE * 100, bad or "none"))
    return bad


def fights(place):
    """Meshes where surfaces of one plane and facing overlap and look different
    (they would flicker): {file: pairs of triangles}."""
    files = set()

    def walk(x):
        if isinstance(x, dict):
            if str(x.get("file", "")).endswith(".glb") and "shadow" not in x["file"]:
                files.add(x["file"])
            x = list(x.values())
        if isinstance(x, list):
            for v in x:
                walk(v)

    walk(place)
    bad = {}
    for f in sorted(files):
        n = len(coplanar.pairs(coplanar.read(OUT / f)))
        if n:
            bad[f] = n
    print("coplanar: %d meshes, fighting: %s" % (len(files), bad or "none"))
    return bad


def blind_windows(place):
    """Windows of the facade that the room behind walls up: {building: how many}."""
    bad = {}
    for room in place.get("interiors", []):
        v, i = read_glb(OUT / room["mesh"]["opaque"]["file"])
        x, y, z, yaw = room["transform"]
        c, q = math.cos(yaw), math.sin(yaw)
        tri = (v[:, :3] @ np.array([[c, 0, q], [0, 1, 0], [-q, 0, c]]).T + [x, y, z])[i.reshape(-1, 3)]
        e1, e2 = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
        for p in room["portals"][1:]:
            n = np.array([math.sin(p["yaw"]), 0.0, math.cos(p["yaw"])])
            side = np.array([n[2], 0.0, -n[0]])
            start = np.array(p["center"]) + side * p["width"] * 0.17 + [0, p["height"] * 0.13, 0] - n * 0.235
            h = np.cross(n, e2)
            det = (e1 * h).sum(1)
            flat = np.abs(det) < 1e-12  # parallel to the ray: never a hit
            det[flat] = 1.0
            s = start - tri[:, 0]
            u = (s * h).sum(1) / det
            k = np.cross(s, e1)
            w = k @ n / det
            t = (e2 * k).sum(1) / det
            if np.any(~flat & (u >= 0) & (w >= 0) & (u + w <= 1) & (t >= 0) & (t <= 0.07)):
                bad[room["name"]] = bad.get(room["name"], 0) + 1
    print("windows: walled up from inside:", bad or "none")
    return bad


def bare_walls(place):
    """{house: triangles of its facade that leave when the room takes over}."""
    bad = {}
    for name in place["kit"]:
        house = name[len("backs_"):]
        if not name.startswith("backs_"):
            continue
        taken = 0
        for info in place["kit"][name]["lods"][0].values():
            v, i = read_glb(OUT / info["file"])
            taken += build.outside_taken(house, v[:, :3][i.reshape(-1, 3)])
        if taken:
            bad[house] = taken
    return bad


def main():
    sys.stdout.reconfigure(line_buffering=True)
    place = json.loads((OUT / "placement.json").read_text())
    place["instances"] = {k: v for k, v in place["instances"].items() if k not in AIRBORNE}
    bare = bare_walls(place)
    print("walls: facade lost with the fake rooms:", bare or "none")
    if "--walls" in sys.argv:
        return 1 if bare else 0
    if "--windows" in sys.argv:
        return 1 if blind_windows(json.loads((OUT / "placement.json").read_text())) else 0
    if "--coplanar" in sys.argv:
        return 1 if fights(json.loads((OUT / "placement.json").read_text())) else 0
    if "--floors" in sys.argv or "--colour" not in sys.argv:
        floors.self_test()
        place_ = json.loads((OUT / "placement.json").read_text())
        stuck = floors.check(place_)
        print("floors: %d buildings, %d with levels above the ground, faults: %s" % (
            len(place_["interiors"]), sum(len(e.get("levels", ())) > 1 for e in place_["interiors"]), stuck or "none"))
        if "--floors" in sys.argv:
            return 1 if stuck else 0
    if "--surfaces" in sys.argv or ("--colour" not in sys.argv and "--floors" not in sys.argv):
        plain = surfaces.check(json.loads((OUT / "placement.json").read_text()))
        print("surfaces: plain or unmapped:", plain or "none")
        if "--surfaces" in sys.argv:
            return 1 if plain else 0
    colours = colour_levels(json.loads((OUT / "placement.json").read_text()))
    if "--colour" in sys.argv:
        return 1 if colours else 0
    if "--modules" in sys.argv:
        return alone(place, [a for a in sys.argv[1:] if not a.startswith("-")])
    lifted = lifted_moss()
    print("moss: lifted corners", lifted or "none")
    blocked = walkable(place)
    if blocked:
        print("walk: blocked", blocked)
    bad = len(blocked) + len(lifted) + len(colours) + len(stuck) + len(plain) + len(bare)
    bad += len(blind_windows(json.loads((OUT / "placement.json").read_text())))
    bad += len(fights(json.loads((OUT / "placement.json").read_text())))
    for far in (False, True):
        found, total = floating(place, far)
        solid = [f for f in found if not f["leaf"]]
        bad += len(solid)
        print("%s: %d pieces, %d solid and %d leaf pieces float" % (
            "countryside" if far else "village", total, len(solid), len(found) - len(solid)))
        count = collections.Counter((f["module"], f["leaf"]) for f in found)
        for (module, leaf), n in count.most_common(None if "--all" in sys.argv else 14):
            worst = max((f for f in found if f["module"] == module and f["leaf"] == leaf), key=lambda f: f["area"])
            print("  %-18s %5d %s  e.g. centre %s size %s" % (module, n, "leaf " if leaf else "solid", worst["centre"],
                                                           worst["size"]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
