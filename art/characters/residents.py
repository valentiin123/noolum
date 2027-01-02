#!/usr/bin/env python3
"""The inhabitants of noolum: nine original creatures, each with its trade, built from code.

    xvfb-run -a python3 art/characters/residents.py [name ...]   -> build/res_<name>.glb and its levels res_<name>_lod1..5.glb

One biped skeleton; legs and arms are solved by two-bone IK from targets given per clip.
The walk moves the planted foot backwards at exactly `walk_speed_mps`, so that a cadence of
speed / walk_speed_mps does not slide.
"""
import multiprocessing
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

import gltf
import lod
import preview
from animals import Body
from outfit import Kit, grain, grip_offset, hand, leaf, occlusion, skin
from common import BUILD, blades, ellipsoid, keys, lin, mat_q, mesh_sdf, qaxis, qmat, qmul, ramp, spaced, unit

TAU = 2 * np.pi
DUTY = 0.6


def v3(*a):
    return np.array(a, float)


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


def qconj(q):
    return q * np.array((-1, -1, -1, 1.0))


def rot(q, p):
    return qmat(q) @ p


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# who -------------------------------------------------------------------------
# hip: height of the hips. leg: (thigh, shin). torso: (belly radius, chest radius, chest height over hips).
# neck: head centre from chest. head: radius. arm: (upper, lower), radius. walk: (stride, period, lift).
SPECS = {
    "brioche": dict(hip=0.17, leg=(0.085, 0.085), legr=0.040, torso=(0.155, 0.125, 0.14), neck=(0, 0.14, 0.035),
                    head=0.115, snout=(0.085, 0.040), arm=(0.11, 0.105), armr=0.034, hand=0.050, foot=0.085,
                    coat="4E3A36", belly="8D6A5A", skin="E89A9A", eye=0.011, fur=(2300, 0.019, 0.0028, 0.22),
                    walk=(0.17, 0.62, 0.035), knee=1),
    "sillage": dict(hip=0.52, leg=(0.28, 0.27), legr=0.016, torso=(0.115, 0.095, 0.13), neck=(0, 0.36, 0.09),
                    head=0.062, snout=(0.19, 0.008), arm=(0.17, 0.17), armr=0.022, hand=0.036, foot=0.10,
                    coat="7E93A8", belly="E6E2D8", skin="D9A13A", eye=0.010, fur=(2300, 0.040, 0.0070, 0.10),
                    walk=(0.38, 1.05, 0.10), knee=-1),
    "falot": dict(hip=0.36, leg=(0.19, 0.18), legr=0.018, torso=(0.085, 0.085, 0.17), neck=(0, 0.17, 0.02),
                  head=0.095, snout=(0.0, 0.03), arm=(0.15, 0.14), armr=0.018, hand=0.034, foot=0.055,
                  coat="B9A7CF", belly="F0E4D0", skin="4A3A55", eye=0.026, fur=(2200, 0.026, 0.0032, 0.45),
                  walk=(0.28, 0.85, 0.06), knee=1),
    "mousse": dict(hip=0.15, leg=(0.075, 0.075), legr=0.050, torso=(0.15, 0.13, 0.12), neck=(0, 0.11, 0.17),
                   head=0.085, snout=(0.03, 0.05), arm=(0.12, 0.11), armr=0.034, hand=0.042, foot=0.085,
                   coat="8DAA5E", belly="D8C985", skin="8DAA5E", eye=0.014, fur=None, walk=(0.16, 0.90, 0.045), knee=1),
    "pli": dict(hip=0.32, leg=(0.17, 0.17), legr=0.030, torso=(0.095, 0.085, 0.16), neck=(0, 0.15, 0.025),
                head=0.090, snout=(0.04, 0.042), arm=(0.135, 0.125), armr=0.022, hand=0.034, foot=0.12,
                coat="C28F5C", belly="F1E3CB", skin="D98C86", eye=0.016, fur=(2300, 0.020, 0.0028, 0.22),
                walk=(0.34, 0.66, 0.11), knee=-1),
    "brosse": dict(hip=0.15, leg=(0.075, 0.075), legr=0.030, torso=(0.14, 0.11, 0.13), neck=(0, 0.11, 0.06),
                   head=0.088, snout=(0.09, 0.018), arm=(0.105, 0.10), armr=0.026, hand=0.036, foot=0.075,
                   coat="6B4A33", belly="E3C9A2", skin="3A2A22", eye=0.012, fur=(1600, 0.016, 0.0028, 0.3),
                   walk=(0.14, 0.52, 0.03), knee=1),
    "clapotis": dict(hip=0.18, leg=(0.13, 0.12), legr=0.032, torso=(0.14, 0.11, 0.10), neck=(0, 0.11, 0.035),
                     head=0.11, snout=(0.0, 0.07), arm=(0.13, 0.12), armr=0.028, hand=0.038, foot=0.13,
                     coat="4FAE8C", belly="EAE3A0", skin="4FAE8C", eye=0.030, fur=None,
                     walk=(0.22, 0.72, 0.07), knee=1),
    "farine": dict(hip=0.19, leg=(0.095, 0.095), legr=0.052, torso=(0.17, 0.145, 0.16), neck=(0, 0.16, 0.035),
                   head=0.105, snout=(0.055, 0.060), arm=(0.125, 0.12), armr=0.040, hand=0.046, foot=0.11,
                   coat="8A5530", belly="C79A6A", skin="3B2A22", eye=0.012, fur=(2400, 0.022, 0.0030, 0.22),
                   walk=(0.20, 0.72, 0.04), knee=1),
    "tictac": dict(hip=0.14, leg=(0.072, 0.072), legr=0.022, torso=(0.14, 0.13, 0.11), neck=(0, 0.15, 0.015),
                   head=0.125, snout=(0.0, 0.03), arm=(0.12, 0.115), armr=0.032, hand=0.038, foot=0.07,
                   coat="A9764A", belly="EFDDB8", skin="E2A93B", eye=0.028, fur=(2200, 0.034, 0.0085, 0.12),
                   walk=(0.14, 0.62, 0.05), knee=1),
}


def skeleton(name, s):
    b = Body()
    hip, (th, sh), (rb, rc, up), r = s["hip"], s["leg"], s["torso"], s["head"]
    b.bone("root", None, (0, 0, 0))
    hips = v3(0, hip, 0)
    b.bone("hips", "root", tuple(hips))
    chest = hips + v3(0, up, 0)
    b.bone("chest", "hips", tuple(chest))
    head = chest + v3(*s["neck"])
    b.bone("head", "chest", tuple(head))
    b.cap("hips", hips + v3(0, rb * 0.25, -0.01), hips + v3(0, rb * 0.55, 0), rb, rb * 0.97, 0.05)
    b.cap("chest", chest - v3(0, up * 0.35, 0), chest + v3(0, rc * 0.2, 0.005), rc * 1.05, rc, 0.06)
    b.cap("head", chest + v3(0, rc * 0.3, 0.01), head, min(rc, r) * 0.62, min(rc, r) * 0.55, 0.03)   # neck
    b.cap("head", head, head + v3(0, 0.006, 0.012), r, r * 0.96, 0.03)
    length, tip = s["snout"]
    if length and name != "sillage":
        b.cap("head", head + v3(0, -r * 0.22, r * 0.55), head + v3(0, -r * 0.26, r * 0.9 + length),
              r * 0.52, tip * 0.6, 0.02)
    footy = 0.022
    ankle_z = 0.0
    knee_y = footy + (hip - footy) * 0.5
    bend = s["knee"] * np.sqrt(max((min(th, sh) * 1.0) ** 2 - ((hip - footy) / 2) ** 2, 1e-4))
    for side, S in ((1, "L"), (-1, "R")):
        x = side * rb * 0.55
        p0, p1, p2 = v3(x, hip, 0), v3(x, knee_y, bend), v3(x, footy, ankle_z)
        b.bone("leg_u." + S, "hips", tuple(p0))
        b.bone("leg_l." + S, "leg_u." + S, tuple(p1))
        b.bone("foot." + S, "leg_l." + S, tuple(p2))
        thick = max(s["legr"], 0.04) if name in ("sillage", "falot") else s["legr"]
        b.cap("leg_u." + S, p0, p1, thick * 1.5, s["legr"] * 1.05, 0.025)
        b.cap("leg_l." + S, p1, p2, s["legr"], s["legr"] * 0.85, 0.008)
        fl = s["foot"]
        for toe in (-1, 0, 1) if name in ("sillage", "clapotis", "tictac") else (0,):
            w = min(fl * 0.28, 0.026) if toe or name in ("sillage", "clapotis", "tictac") else s["legr"] * 1.1
            b.cap("foot." + S, p2 - v3(0, 0.004, 0.01), v3(x + toe * fl * 0.38, w * 0.62, fl * 0.75), w * 0.8,
                  w * 0.66, 0.012)
        shoulder = chest + v3(side * rc * 0.86, rc * 0.18, 0)
        a, c = s["arm"]
        elbow = shoulder + unit(v3(side * 0.45, -0.89, -0.08)) * a
        wrist = elbow + unit(v3(side * 0.12, -0.96, 0.22)) * c
        b.bone("arm_u." + S, "chest", tuple(shoulder))
        b.bone("arm_l." + S, "arm_u." + S, tuple(elbow))
        b.bone("hand." + S, "arm_l." + S, tuple(wrist))
        ar = s["armr"]
        b.cap("arm_u." + S, shoulder, elbow, ar * 1.25, ar, 0.022)
        b.cap("arm_l." + S, elbow, wrist, ar, ar * 0.85, 0.008)
        h = s["hand"]
        b.cap("hand." + S, wrist, wrist + v3(0, -h * 0.2, 0), ar * 0.8, ar * 0.7, 0.006)
    # what only this species has
    for side, S in ((1, "L"), (-1, "R")):
        if name == "pli":
            a = head + v3(side * r * 0.42, r * 0.75, -0.01)
            b.bone("ear." + S, "head", tuple(a))
            b.cap("ear." + S, a, a + v3(side * 0.04, 0.12, -0.02), 0.030, 0.038, 0.012)
            b.cap("ear." + S, a + v3(side * 0.04, 0.12, -0.02), a + v3(side * 0.075, 0.25, -0.055), 0.038, 0.014, 0.01)
        if name == "tictac":
            a = head + v3(side * r * 0.62, r * 0.68, 0)
            b.bone("ear." + S, "head", tuple(a))
            b.cap("ear." + S, a - v3(side * 0.02, 0.01, 0), a + v3(side * 0.045, 0.065, -0.01), 0.030, 0.004, 0.012)
        if name in ("brioche", "farine", "brosse"):
            a = head + v3(side * r * 0.74, r * 0.62, -r * 0.15)
            b.cap("head", a - v3(side * 0.01, 0.01, 0), a, r * 0.2, r * 0.2, 0.012)
        if name == "clapotis":
            a = head + v3(side * r * 0.55, r * 0.72, r * 0.2)
            b.cap("head", a, a + v3(0, 0.012, 0.005), 0.040, 0.038, 0.012)
        if name == "falot":
            a = chest + v3(side * 0.045, 0.02, -rc * 0.8)
            b.bone("wing." + S, "chest", tuple(a))
    tail = hips + v3(0, rb * 0.25, -rb * 0.85)
    if name == "farine":
        b.bone("tail", "hips", tuple(tail))
    if name in ("pli", "brioche"):
        b.cap("hips", tail, tail + v3(0, 0.02, -0.02), rb * 0.30, rb * 0.33, 0.015)
    if name in ("sillage", "tictac"):
        b.bone("tail", "hips", tuple(tail))
        b.cap("tail", tail + v3(0, 0.03, 0.02), tail + v3(0, -0.05, -0.12), rb * 0.45, 0.012, 0.035)
    wrist = {S: np.array(b.heads[b.names.index("hand." + S)]) for S in "LR"}
    grip = {S: wrist[S] + grip_offset(s["hand"]) for S in "LR"}
    if name == "sillage":
        b.bone("line", "hand.R", tuple(grip["R"] + v3(0, 0.66, 0)))
    if name == "falot":
        b.bone("lamp", "hand.L", tuple(grip["L"]))
    for i in range({"mousse": 4, "farine": 3, "brosse": 4, "clapotis": 5}.get(name, 0)):
        b.bone(f"bit{i}", "root", (0, hip, 0))
    info = dict(hips=hips, chest=chest, head=head, r=r, rb=rb, rc=rc, muzzle=head + v3(0, -r * 0.26, r * 0.9 + length))
    return b, info


# looks -----------------------------------------------------------------------
def coat(name, s, info):
    base, belly, skin = lin(s["coat"]), lin(s["belly"]), lin(s["skin"])
    head, r = info["head"], info["r"]

    def colour(p, n):
        x, y, z = p.T
        c = np.tile(base, (len(p), 1))
        front = ramp(0.15, 0.75, n[:, 2]) * (y < head[1] - r * 0.45) * ramp(0.09, 0.05, np.abs(x) - info["rb"] * 0.55)
        c = mix(c, belly, front)
        face = ramp(1.15, 0.65, np.linalg.norm(p - (head + v3(0, -r * 0.25, r * 0.9)), axis=1) / r)
        if name not in ("brioche", "clapotis", "mousse"):
            c = mix(c, belly, face)
        if name == "tictac":                                        # the two discs around the eyes
            for side in (-1, 1):
                d = np.linalg.norm(p - (head + v3(side * r * 0.38, r * 0.08, r * 0.9)), axis=1)
                c = mix(c, lin("F6EBD0"), ramp(0.062, 0.050, d))
                c = mix(c, lin("6E4527"), ramp(0.012, 0.004, np.abs(d - 0.064)) * (z > head[2]))
            c = mix(c, lin("6E4527"), ramp(0.5, 0.9, np.sin(x * 70) * np.sin(y * 95)) * (n[:, 2] < 0.2))
        if name == "brioche":                                       # pink nose and paws
            c = mix(c, skin, ramp(0.055, 0.030, np.linalg.norm(p - info["muzzle"], axis=1)))
            c = mix(c, skin, (np.abs(x) > info["rc"] * 0.8) * ramp(0.02, -0.02, y - info["hips"][1] * 0.95))
            c = mix(c, skin, ramp(0.04, 0.02, y))
        if name == "sillage":
            c = mix(c, belly, ramp(head[1] - r * 1.6, head[1] - r * 0.3, y))
            c = mix(c, lin("22262E"), ramp(0.55, 0.8, (y - head[1]) / r) * (z > head[2] - r))
            c = mix(c, skin, ramp(info["hips"][1] * 0.82, info["hips"][1] * 0.6, y))
        if name == "farine":
            c = mix(c, skin, ramp(0.035, 0.015, y))
        if name in ("clapotis", "mousse"):
            spots = ramp(0.55, 0.8, np.sin(x * 57 + 1) * np.sin(y * 49) * np.sin(z * 61 + 2) * 2.2)
            c = mix(c, base * 0.55, spots * (1 - front))
        if name == "falot":
            c = mix(c, skin, ramp(info["hips"][1] * 0.9, info["hips"][1] * 0.6, y))
        if name not in ("sillage", "mousse", "tictac"):                  # rosy cheeks
            for side in (-1, 1):
                d = np.linalg.norm(p - (head + v3(side * r * 0.62, -r * 0.20, r * 0.72)), axis=1)
                c = mix(c, lin("E8807E"), 0.55 * ramp(r * 0.30, r * 0.10, d))
        if name == "farine":                                        # flour on the cheek and the belly
            dust = ramp(0.45, 0.9, np.sin(x * 120) * np.sin(y * 97 + 1) * np.sin(z * 131 + 2) * 1.8)
            near_ = ramp(0.09, 0.04, np.linalg.norm(p - (head + v3(r * 0.7, -r * 0.1, r * 0.6)), axis=1))
            c = mix(c, lin("F4EEDF"), np.clip(near_ * (0.35 + dust), 0, 0.85))
        return c * grain(p, 0.7)[:, None]
    return colour


def band(y, lo, hi):
    return np.minimum(y - lo, hi - y)


def both(*m):
    return np.minimum.reduce(m)


def either(*m):
    return np.maximum.reduce(m)


def apron(k, info, colour, hw, low, bib=True, gap=0.008):
    """Skirt, bib, two straps and a tied waist, cut from the body."""
    hips, chest, rc = info["hips"][1], info["chest"][1], info["rc"]
    waist = chest - 0.035

    def inside(p):
        x, y, z = p.T
        m = both(band(y, hips + low, waist), hw - np.abs(x), z + 0.01)
        m = either(m, 0.015 - np.abs(y - waist))
        if bib:
            m = either(m, both(band(y, waist, chest + rc * 0.42), hw * 0.55 - np.abs(x), z))
            m = either(m, both(0.015 - np.abs(np.abs(x) - hw * 0.55), band(y, waist, chest + rc * 0.95)))
        return m
    k.garment(inside, colour, gap=gap, soft=0.02, hem=colour * 0.62)


def pocket(k, info, y, colour, w=0.035):
    c = k.surface(y, 0.0, 0.015)
    k.sheet(np.array([[v3(u * w, c[1] + h, c[2] - 0.012 * u * u) for u in (-1, -0.5, 0, 0.5, 1)] for h in (-w * 0.6, w * 0.5)]),
            colour * 0.82, "hips")


def disc(k, c, axis, radius, thick, colour, bone, n=14, group="skin"):
    a = unit(v3(*axis))
    k.tube([v3(*c) - a * thick, v3(*c) + a * thick], radius, colour, bone, n=n, cap=True, group=group)


def ring(k, c, u, w, radius, r, colour, bone, n=16):
    a = np.linspace(0, TAU, n + 1)
    k.tube([v3(*c) + (np.cos(t) * v3(*u) + np.sin(t) * v3(*w)) * radius for t in a], r, colour, bone, n=4)


def straw_hat(k, c, r, straw, ribbon):
    disc(k, c, (0, 1, 0), r * 1.25, 0.004, straw, "head", n=20)
    k.ball(c + v3(0, r * 0.16, 0), (r * 0.66, r * 0.40, r * 0.66), straw, "head")
    for f in (0.82, 1.02, 1.22):                                            # the plait
        ring(k, c + v3(0, 0.005, 0), (1, 0, 0), (0, 0, 1), r * f, 0.0024, straw * 0.66, "head", 20)
    ring(k, c + v3(0, r * 0.16, 0), (1, 0, 0), (0, 0, 1), r * 0.65, 0.0065, ribbon, "head", 20)


def dress(name, s, k, b, info):
    """Face, clothes, hands and what they hold."""
    hips, chest, head, r, rb, rc = (info[x] for x in ("hips", "chest", "head", "r", "rb", "rc"))
    muzzle, h = info["muzzle"], s["hand"]
    wrist = {S: np.array(b.heads[b.names.index("hand." + S)]) for S in "LR"}
    grip = {S: wrist[S] + grip_offset(h) for S in "LR"}
    bone = lambda n: np.array(b.heads[b.names.index(n)])
    dark = lin("2A1C1A")
    wood, metal, cream, brass = lin("9A6A3E"), lin("77747C"), lin("EFE6D2"), lin("D8A840")
    white, straw = lin("F8F3E8"), lin("D2AE62")
    k.head = (head, r)
    # eyes on the surface, a lid above, two glints
    er = s["eye"]
    for side in (-1, 1):
        d = unit(v3(side * 0.42, 0.16, 0.9))
        if name == "clapotis":
            c = head + v3(side * r * 0.55, r * 0.72 + 0.016, r * 0.2)
            d = unit(v3(side * 0.3, 0.1, 1))
            e = c + d * 0.030
        else:
            t = np.linspace(0.22, 0.02, 400)
            probe = head + t[:, None] * d
            e = probe[np.argmax(b.sdf(probe) < 0)]
        if name in ("brosse", "brioche"):
            e = e + d * 0.008
        c = e - d * er * 0.45
        k.ball(c, (er, er * 1.08, er), lin("14100F"), "head", "eyes")
        k.ball(c + unit(d + v3(0.15, 0.55, 0)) * er * 1.0, (er * 0.24,) * 3, (1, 1, 1), "head", "glints", seg=(4, 6))
        k.ball(c + unit(d + v3(-0.3, -0.35, 0)) * er * 1.0, (er * 0.11,) * 3, (1, 1, 1), "head", "glints", seg=(4, 6))
        lid = lin(s["coat"]) * 0.75 if name != "tictac" else lin("8A6038")
        u = unit(np.cross(v3(0, 1, 0), d))
        up = np.cross(d, u)
        k.tube([c + (np.cos(a) * u + np.sin(a) * up) * er * 1.07 + d * er * 0.25 for a in np.linspace(0.35, np.pi - 0.35, 7)],
               er * 0.17, lid, "head", n=4)

    def face_point(x, y):
        t = np.linspace(0.30, 0.0, 400)
        a = head + v3(x, y, 0)
        return a + v3(0, 0, t[np.argmax(b.sdf(a + t[:, None] * v3(0, 0, 1)) < 0)] + 0.001)

    if name in ("brioche", "brosse", "farine", "pli"):
        nose = {"brioche": lin("E9868F"), "brosse": dark, "farine": dark, "pli": lin("C9707A")}[name]
        tip = face_point(0, muzzle[1] - head[1])
        size = 0.022 if name in ("brioche", "farine") else 0.014
        k.ball(tip, (size, size * 0.75, size * 0.7), nose, "head")
        for side in (-1, 1):                                        # a small smile under the nose
            k.tube([face_point(side * x, muzzle[1] - head[1] - size * 1.25 - 0.006 * np.sin(x * 120)) for x in (0.0, 0.012, 0.024)],
                   0.0022, dark, "head", n=4)
    if name in ("brioche", "farine", "brosse"):                     # pink inner ears
        for side in (-1, 1):
            a = head + v3(side * r * 0.74, r * 0.62, -r * 0.15)
            k.ball(a + v3(side * 0.006, 0.006, r * 0.18), (r * 0.11, r * 0.12, r * 0.05), lin("D98C86"), "head")
    style, skin, claw = {"brioche": ("claw", lin("E89A9A"), cream), "sillage": ("wing", lin("8FA3B8"), None),
                         "falot": ("moth", lin("5A4868"), None), "mousse": ("claw", lin("8DAA5E"), lin("EDE3C0")),
                         "pli": ("paw", lin("E9D3B4"), None), "brosse": ("paw", lin("B98F6C"), dark),
                         "clapotis": ("frog", lin("7FCBA4"), None), "farine": ("paw", lin("4A3327"), dark),
                         "tictac": ("wing", lin("8A5C38"), None)}[name]

    def hands(modes, radius):
        for S in "LR":
            hand(k, S, wrist[S], h, style, modes[S], radius[S], skin, claw)

    def both_hands(mode, radius=0.008):
        hands({"L": mode, "R": mode}, {"L": radius, "R": radius})

    g = grip["R"]
    if name == "brioche":                                           # baker: toque, apron, long peel with bread
        both_hands("grip", 0.011)
        apron(k, info, cream, 0.115, -0.05)
        pocket(k, info, hips[1] + 0.005, cream)
        base = head + v3(0, r * 0.82, -0.005)
        k.tube([base, base + v3(0, r * 0.55, 0)], r * 0.55, white, "head", n=14)
        k.ball(base + v3(0, r * 0.72, 0), (r * 0.60, r * 0.30, r * 0.60), white, "head", seg=(7, 11))
        for a in np.arange(7) * TAU / 7:
            k.ball(base + v3(np.cos(a) * r * 0.45, r * 0.70, np.sin(a) * r * 0.45), (r * 0.30, r * 0.27, r * 0.30), white, "head", seg=(5, 8))
        k.tube([g - v3(0, 0.11, 0), g + v3(0, 0.20, 0)], 0.011, wood, "hand.R", cap=True)
        blade = g + v3(0, 0.285, 0)
        k.box(blade, (0.072, 0.09, 0.008), lin("B98552"), "hand.R", round_=0.3)
        for x, y in ((-0.030, 0.03), (0.032, -0.015), (-0.012, -0.045)):      # three round loaves on it
            c = blade + v3(x, y, 0.028)
            k.ball(c, (0.033, 0.033, 0.024), lin("C47A30"), "hand.R")
            k.ball(c + v3(0, 0.0, 0.015), (0.016, 0.016, 0.013), lin("E0A04C"), "hand.R")
    if name == "farine":                                            # miller: flour sack in both arms
        both_hands("hold")
        for side in (-1, 1):
            k.box(muzzle + v3(side * 0.010, -0.048, -0.004), (0.009, 0.020, 0.005), cream, "head")
        flat = np.array([[hips + v3(u * 0.125 * np.sin(np.pi * (0.10 + 0.82 * t)), 0.05 - 0.13 * t + 0.03 * u * u,
                                    -rb * 0.8 - 0.28 * t) for u in np.linspace(-1, 1, 9)] for t in np.linspace(0, 1, 10)])
        chk = ((np.indices((10, 9)).sum(0)) % 2)[..., None]
        k.sheet(flat, mix(lin("4A3428"), lin("2E201A"), chk[..., 0]).reshape(-1, 3), "tail")
        k.sheet(flat - v3(0, 0.016, 0), lin("33241C"), "tail")
        apron(k, info, lin("5F84A8"), 0.125, -0.04)
        base = head + v3(0, r * 0.86, -0.005)                       # soft white cap
        canvas = lin("B9A37E")                                      # a miller's flat cap, not a baker's toque
        k.ball(base + v3(0, 0.012, -0.012), (r * 0.80, r * 0.26, r * 0.80), canvas, "head", seg=(10, 16))
        disc(k, base + v3(0, 0.004, r * 0.68), (0, 1, 0.22), r * 0.38, 0.004, canvas * 0.72, "head")
        k.ball(base + v3(0, 0.012 + r * 0.26, -0.012), (0.012, 0.008, 0.012), canvas * 0.72, "head")
        burlap = lin("C9AE7C")
        c = (grip["L"] + grip["R"]) / 2 + v3(0, 0.035, 0.035)
        ys = (-0.095, -0.088, -0.065, -0.02, 0.03, 0.065, 0.088, 0.104, 0.135)
        rs = (0.030, 0.070, 0.088, 0.086, 0.074, 0.052, 0.024, 0.026, 0.048)
        k.tube([c + v3(0, y, 0) for y in ys], rs, burlap, "hand.R", n=14, cap=True)
        ring(k, c + v3(0, 0.093, 0), (1, 0, 0), (0, 0, 1), 0.026, 0.006, lin("7A4A2A"), "hand.R", 12)
        for a in np.arange(5) * TAU / 5:                            # the cloth ears above the tie
            leaf(k, c + v3(0, 0.12, 0), (np.cos(a) * 0.7, 0.8, np.sin(a) * 0.7), 0.045, 0.02, burlap * 0.85, "hand.R")
        front = c + v3(0, -0.01, 0.089)                             # a wheat ear stencilled on the cloth
        k.tube([front + v3(0, -0.050, 0), front + v3(0, 0.040, -0.006)], 0.0032, lin("7A4A2A"), "hand.R", n=4)
        for y in (-0.012, 0.010, 0.032):
            for side in (-1, 1):
                k.ball(front + v3(side * 0.013, y, -0.002), (0.007, 0.013, 0.004), lin("7A4A2A"), "hand.R",
                       axes=qmat(qaxis((0, 0, 1), -side * 0.6)))
        k.ball(front + v3(0, 0.050, -0.01), (0.007, 0.013, 0.004), lin("7A4A2A"), "hand.R")
        for i in range(3):                                          # puffs of flour
            k.ball(bone(f"bit{i}"), (0.016, 0.014, 0.016), white, f"bit{i}", seg=(5, 8))
    if name == "sillage":                                           # fisher: rod, line, float, creel
        both_hands("grip", 0.010)
        base = head + v3(0, -0.008, r * 0.75)
        k.tube([base, base + v3(0, -0.012, 0.09), base + v3(0, -0.032, 0.21)], (0.026, 0.014, 0.002), lin("E0A632"), "head", n=10)
        k.tube([base + v3(0, -0.012, 0.0), base + v3(0, -0.033, 0.18)], (0.012, 0.001), lin("B97E22"), "head")
        for i in (-1, 0, 1):
            k.tube([head + v3(0, r * 0.6, -r * 0.6), head + v3(i * 0.02, r * 0.75 - abs(i) * 0.02, -r * 2.3)], (0.006, 0.001), dark, "head")
        k.garment(lambda p: band(p[:, 1], chest[1] + rc * 0.45, chest[1] + rc * 0.85), lin("C9574A"), soft=0.012)
        k.garment(lambda p: both(band(p[:, 1], hips[1] + 0.0, chest[1] + rc * 0.35), either(np.abs(p[:, 0]) - 0.030, -p[:, 2])),
                  lin("6E7C4A"), gap=0.011, soft=0.02)             # fishing waistcoat
        straw_hat(k, head + v3(0, r * 0.82, -0.005), r * 1.1, straw, lin("8A3A2A"))
        k.tube([g - v3(0, 0.13, 0), g + v3(0, 0.30, 0), g + v3(0, 0.66, 0)], (0.010, 0.007, 0.003), wood, "hand.R", cap=True)
        disc(k, g + v3(0, -0.06, 0.018), (1, 0, 0), 0.022, 0.010, metal, "hand.R")          # reel
        for y in (0.16, 0.36, 0.52):
            ring(k, g + v3(0, y, 0.012), (1, 0, 0), (0, 0, 1), 0.008, 0.0016, metal, "hand.R", 8)
        tip = bone("line")
        k.tube([tip, tip + v3(0, -0.22, 0.004), tip + v3(0, -0.42, 0)], 0.0022, white, "line", n=4)
        k.ball(tip + v3(0, -0.42, 0), (0.022, 0.026, 0.022), lin("E4402F"), "line")
        k.ball(tip + v3(0, -0.398, 0), (0.021, 0.014, 0.021), white, "line")
        k.tube([tip + v3(0, -0.398, 0), tip + v3(0, -0.36, 0)], 0.003, lin("E4402F"), "line", n=4)
        c = k.surface(hips[1] + 0.0, 1.9, 0.055)                    # creel with a fish tail sticking out
        pts = [c + v3(0, 0.035, 0)] + [k.surface(y, a, 0.020) for y, a in (
            (chest[1] - 0.02, 1.2), (chest[1] + rc * 0.45, 0.5), (chest[1] + rc * 0.8, -0.7), (chest[1] + rc * 0.45, -2.2),
            (chest[1] - 0.03, 2.9), (hips[1] + 0.05, 2.3))] + [c + v3(-0.02, 0.035, -0.02)]
        k.tube(pts, 0.0065, lin("5E3A1E"), "chest", n=5, weights=lambda v: trunk_weights(k, v))
        k.tube([c + v3(0, y, 0) for y in (-0.06, -0.05, 0.035)], (0.035, 0.052, 0.062), lin("A8773E"), "hips", n=12, cap=True)
        for y in (-0.04, -0.015, 0.01, 0.036):
            ring(k, c + v3(0, y, 0), (1, 0, 0), (0, 0, 1), 0.054 + (y + 0.04) * 0.12, 0.0035, lin("7A5028"), "hips", 14)
        k.tube([c + v3(0.0, 0.02, 0), c + v3(0.02, 0.085, -0.01)], (0.020, 0.006), lin("9FB4C4"), "hips")
        for side in (-1, 1):
            leaf(k, c + v3(0.02, 0.08, -0.01), (side * 0.6, 1, 0), 0.045, 0.016, lin("7F98AC"), "hips")
    if name == "falot":                                             # lamplighter: lighting pole and lantern
        hands({"L": "grip", "R": "grip"}, {"L": 0.008, "R": 0.009})
        for side, S in ((1, "L"), (-1, "R")):
            a = head + v3(side * 0.035, r * 0.82, 0.02)
            path = [a, a + v3(side * 0.05, 0.09, 0.01), a + v3(side * 0.12, 0.135, -0.005)]
            q = lambda t: (1 - t) * (1 - t) * path[0] + 2 * t * (1 - t) * path[1] + t * t * path[2]
            k.tube([q(t) for t in np.linspace(0, 1, 7)], 0.0045, lin(s["skin"]), "head", n=5)
            for t in np.linspace(0.18, 0.98, 9):
                for w in (-1, 1):
                    k.tube([q(t), q(t + 0.08) + v3(-side * 0.014 * w, 0.020 * w, 0) * (1.2 - t)], (0.0036, 0.0012),
                           lin("E8D7A8"), "head", n=3)
            root = chest + v3(side * 0.045, 0.02, -rc * 0.8)
            rows, cols = 8, 10                              # same points at both levels: the eye spots are vertex colours
            w_, col = np.zeros((rows, cols, 3)), np.zeros((rows, cols, 3))
            for i, t in enumerate(np.linspace(0, 1, rows)):
                for j, u in enumerate(np.linspace(0, 1, cols)):
                    spread = 0.012 + (0.02 + 0.19 * u) * np.sin(np.pi * min(t * 0.78 + 0.06, 1))
                    scallop = 0.018 * abs(np.sin(u * 3 * np.pi)) * t ** 3
                    w_[i, j] = root + v3(side * spread, 0.07 * (1 - t) * u - 0.34 * t + 0.05 * u * t - scallop,
                                         -0.035 - 0.07 * t - 0.02 * u + 0.006 * np.sin(u * 14) * t)
                    c = mix(lin("7D66A8"), lin("D9B9C9"), t) * (1 - 0.12 * (j % 2))
                    eye = (u - 0.62) ** 2 * 3 + (t - 0.55) ** 2 * 6
                    c = lin("3E2F55") if eye < 0.13 else c
                    c = lin("F4C45A") if eye < 0.06 else c
                    col[i, j] = lin("F1E6D2") if (u > 0.93 or t > 0.93) else c
            k.sheet(w_, col.reshape(-1, 3), "wing." + S)
        k.garment(lambda p: band(p[:, 1], chest[1] + rc * 0.3, chest[1] + rc * 0.85), lin("E0A93A"), gap=0.009)
        k.garment(lambda p: both(band(p[:, 1], hips[1] - 0.01, chest[1] + rc * 0.35), either(np.abs(p[:, 0]) - 0.028, -p[:, 2])),
                  lin("35476B"), gap=0.009, soft=0.02)             # night-blue coat
        cap = head + v3(0, r * 0.84, 0.0)
        k.ball(cap, (r * 0.62, r * 0.34, r * 0.62), lin("35476B"), "head")
        disc(k, cap + v3(0, -0.005, r * 0.45), (0, 1, 0.25), r * 0.40, 0.004, lin("26334F"), "head")

        def flame(c, size, bone_):
            k.ball(c, (size, size * 1.3, size), lin("FF9A24"), bone_, "glints")
            k.tube([c + v3(0, size * 0.9, 0), c + v3(size * 0.3, size * 2.4, 0)], (size * 0.6, 0.001), lin("FFB030"), bone_, "glints")
            k.ball(c + v3(0, -size * 0.2, size * 0.75), (size * 0.5, size * 0.75, size * 0.35), lin("FFF3B0"), bone_, "glints")

        k.tube([g - v3(0, 0.24, 0), g + v3(0, 0.62, 0)], 0.009, wood, "hand.R", cap=True)
        k.tube([g + v3(0, 0.62, 0), g + v3(0, 0.665, 0)], (0.012, 0.022), brass, "hand.R", n=10, cap=True)
        flame(g + v3(0, 0.70, 0), 0.025, "hand.R")
        c = grip["L"] + v3(0, -0.105, 0)                            # the lantern hangs from the left hand
        ring(k, grip["L"] + v3(0, -0.018, 0), (1, 0, 0), (0, 1, 0), 0.020, 0.004, metal, "lamp", 10)
        k.tube([c + v3(0, 0.048, 0), c + v3(0, 0.072, 0)], (0.046, 0.010), metal, "lamp", n=10, cap=True)
        disc(k, c + v3(0, -0.050, 0), (0, 1, 0), 0.040, 0.008, metal, "lamp", 10)
        for a in np.arange(4) * TAU / 4 + TAU / 8:
            e = v3(np.cos(a), 0, np.sin(a)) * 0.038
            k.tube([c + e + v3(0, -0.045, 0), c + e + v3(0, 0.05, 0)], 0.0042, metal, "lamp", n=4)
        flame(c + v3(0, -0.012, 0), 0.022, "lamp")
    if name == "mousse":                                            # gardener: shell, hat, watering can
        both_hands("grip", 0.009)
        shell(k, info)
        apron(k, info, lin("8C5A3C"), 0.10, -0.035, bib=False, gap=0.009)
        pocket(k, info, hips[1] + 0.01, lin("A87048"))
        c = k.surface(hips[1] + 0.012, 0.0, 0.022)
        for x in (-0.018, 0.012):
            leaf(k, c + v3(x, 0.01, 0), (x * 8, 1, 0.3), 0.05, 0.016, lin("5E9A3A"), "hips")
        straw_hat(k, head + v3(0, r * 0.82, -0.01), r, straw, lin("C9574A"))
        k.ball(head + v3(r * 0.58, r * 1.02, r * 0.3), (0.018, 0.012, 0.018), lin("F3A7B8"), "head")
        green, rim = lin("4F93A8"), lin("356A7C")
        body = g + v3(-0.0, -0.072, 0.012)
        k.tube([body + v3(0, y, 0) for y in (-0.055, 0.042)], (0.064, 0.058), green, "hand.R", n=16, cap=True)
        for y in (-0.052, 0.040):
            ring(k, body + v3(0, y, 0), (1, 0, 0), (0, 0, 1), 0.064 - (y + 0.052) * 0.06, 0.006, rim, "hand.R", 18)
        k.tube([body + v3(0, -0.02, 0.055), body + v3(0, 0.030, 0.12), body + v3(0, 0.068, 0.165)], (0.018, 0.012, 0.009),
               green, "hand.R", n=8)
        disc(k, body + v3(0, 0.074, 0.175), (0, 0.55, 0.85), 0.030, 0.008, brass, "hand.R", 14)
        k.tube([body + v3(0, 0.040, -0.050), g, body + v3(0, 0.040, 0.045)], 0.009, rim, "hand.R", n=7)
        for i in range(4):
            k.ball(bone(f"bit{i}"), (0.0048, 0.019, 0.0048), lin("6FB8F0"), f"bit{i}", "glints", seg=(5, 8))
    if name == "pli":                                               # postman: jacket, cap, satchel, letter
        hands({"L": "grip", "R": "open"}, {"L": 0.004, "R": 0.004})
        blue = lin("3F5E8C")
        k.garment(lambda p: band(p[:, 1], hips[1] + 0.012, chest[1] + rc * 0.68), blue, gap=0.008, soft=0.016, hem=lin("E0B54A"))
        for y in (chest[1] - 0.045, chest[1] - 0.005, chest[1] + 0.033):
            k.ball(k.surface(y, 0.0, 0.012), (0.008, 0.008, 0.005), brass, "chest")
        cap = head + v3(0, r * 0.82, 0.012)
        k.tube([cap, cap + v3(0, r * 0.34, 0)], (r * 0.52, r * 0.60), lin("33507C"), "head", n=14, cap=True)
        ring(k, cap + v3(0, 0.008, 0), (1, 0, 0), (0, 0, 1), r * 0.54, 0.006, lin("E0B54A"), "head", 18)
        disc(k, cap + v3(0, -0.002, r * 0.55), (0, 1, 0.2), r * 0.38, 0.004, dark, "head")
        leather, flap = lin("8A5A30"), lin("A86E3A")
        bag = v3(rb + 0.040, hips[1] + 0.015, 0.035)
        yaw = qaxis((0, 1, 0), 0.95)                                # turned to the front, to be read as a bag
        rot_ = lambda p: bag + qmat(yaw) @ v3(*p)
        k.box(bag, (0.078, 0.062, 0.032), leather, "hips", q=yaw)
        k.box(rot_((0, 0.030, 0.008)), (0.082, 0.036, 0.034), flap, "hips", q=yaw)
        k.box(rot_((0, -0.004, 0.046)), (0.012, 0.016, 0.004), brass, "hips", q=yaw)
        for x, tilt in ((-0.03, 0.2), (0.02, -0.15)):                # letters sticking out
            k.box(rot_((x, 0.078, -0.004)), (0.030, 0.028, 0.003), white, "hips", q=qmul(yaw, qaxis((0, 0, 1), tilt)))
        pts = [rot_((0.05, 0.06, 0))]
        for y, a in ((chest[1] - 0.03, 0.75), (chest[1] + 0.025, 0.15), (chest[1] + rc * 0.75, -0.75), (chest[1] + rc * 0.85, -1.7),
                     (chest[1] + rc * 0.3, -2.6), (chest[1] - 0.04, 2.8), (hips[1] + 0.06, 2.0)):
            pts.append(k.surface(y, a, 0.017))
        pts.append(rot_((-0.05, 0.06, -0.01)))
        for dy in (-0.006, 0.006):
            k.tube([p + v3(0, dy, 0) for p in pts], 0.0075, lin("5E3A1E"), "chest", n=5,
                   weights=lambda v: trunk_weights(k, v))
        c = grip["L"] + v3(0.0, 0.030, 0.006)
        k.box(c, (0.052, 0.036, 0.004), white, "hand.L", round_=0.12)
        for side in (-1, 1):
            k.tube([c + v3(side * 0.050, 0.033, 0.006), c + v3(0, -0.004, 0.0065)], 0.0017, lin("B9A98A"), "hand.L", n=4)
        disc(k, c + v3(0, -0.004, 0.006), (0, 0, 1), 0.011, 0.003, lin("C0453A"), "hand.L", 10)
    if name == "brosse":                                            # sweeper: smock, neckerchief, broom, leaves
        both_hands("grip", 0.010)
        apron(k, info, lin("6F9458"), 0.105, -0.02)
        pocket(k, info, hips[1] + 0.02, lin("7FA868"))
        k.garment(lambda p: band(p[:, 1], chest[1] + rc * 0.3, chest[1] + rc * 0.68), lin("D9643F"), gap=0.010)
        cap = head + v3(0, r * 0.86, 0.02)
        k.ball(cap, (r * 0.70, r * 0.30, r * 0.70), lin("B0553A"), "head")
        disc(k, cap + v3(0, -0.008, r * 0.55), (0, 1, 0.25), r * 0.40, 0.004, lin("8A3A2A"), "head")
        k.tube([g + v3(0, 0.15, 0), g - v3(0, 0.155, 0)], 0.010, wood, "hand.R", cap=True)
        foot_ = g - v3(0, 0.155, 0)
        k.box(foot_ - v3(0, 0.012, 0), (0.075, 0.018, 0.022), lin("8A3A2A"), "hand.R")
        rng = np.random.default_rng(8)
        for i in range(46):
            dx, dz = (i % 23) / 11.0 - 1 + rng.uniform(-0.04, 0.04), (i // 23 - 0.5) + rng.uniform(-0.3, 0.3)
            a = foot_ + v3(dx * 0.070, -0.02, dz * 0.022)
            k.tube([a, a + v3(dx * 0.028, -0.085, dz * 0.028)], (0.0042, 0.0014), lin("D4A84A") * rng.uniform(0.75, 1.15), "hand.R", n=3)
        for i, col in enumerate(("C9762E", "B4502C", "D9A63A", "8A7A30")):
            a = bone(f"bit{i}")
            leaf(k, a - v3(0.028, 0, 0), (1, 0.25, 0.4), 0.062, 0.028, lin(col), f"bit{i}")
    if name == "clapotis":                                          # washerwoman: headscarf, apron, wet sheet
        both_hands("grip", 0.006)
        k.tube([face_point(x, -r * 0.34 - 0.014 * (1 - (x / 0.07) ** 2)) for x in np.linspace(-0.07, 0.07, 11)],
               0.0038, lin("1F4A3C"), "head")
        apron(k, info, lin("D4708E"), 0.11, -0.02, gap=0.009)
        pocket(k, info, hips[1] + 0.02, lin("E890A8"))
        c = k.surface(hips[1] + 0.022, 0.0, 0.022)
        for x in (-0.016, 0.004, 0.022):                             # clothes pegs
            k.box(c + v3(x, 0.022, 0), (0.005, 0.022, 0.006), lin("C99A62"), "hips", q=qaxis((0, 0, 1), x * 5))
        red = lin("E0604C")
        k.ball(head + v3(0, r * 0.74, -r * 0.30), (r * 0.66, r * 0.42, r * 0.70), red, "head", seg=(10, 16))
        for a in np.linspace(-1.1, 1.1, 5):                          # white dots on the scarf
            k.ball(head + v3(np.sin(a) * r * 0.45, r * 1.11 - 0.012 * a * a, -r * 0.22), (0.008, 0.006, 0.008), white, "head", seg=(4, 6))
        knot = head + v3(0, r * 0.66, -r * 0.98)
        k.ball(knot, (0.018, 0.016, 0.016), red, "head")
        for side in (-1, 1):
            leaf(k, knot, (side * 0.8, -0.5, -0.5), 0.065, 0.022, red, "head")
        for i in range(5):
            size = 0.011 + 0.004 * (i % 3)
            at = bone(f"bit{i}")
            k.ball(at, (size,) * 3, lin("BFE2F5"), f"bit{i}", "glints", seg=(5, 8))
        # the sheet hangs between the two hands and follows each
        rows, cols = 9, 13
        xl, xr = grip["L"][0], grip["R"][0]
        sheet = np.array([[v3(xr + (xl - xr) * u, grip["R"][1] + 0.008 - 0.155 * t - 0.020 * np.sin(np.pi * u) * (1 - t),
                              grip["R"][2] + 0.016 + 0.014 * np.sin(u * 4 * np.pi) * t) for u in np.linspace(0, 1, cols)]
                          for t in np.linspace(0, 1, rows)])
        col = np.array([[lin("3F77B8") if 0.62 < t < 0.76 or 0.84 < t < 0.90 else lin("F4F1E8") for u in range(cols)]
                        for t in np.linspace(0, 1, rows)])
        u = np.linspace(0, 1, cols)
        u = np.clip((u - 0.25) / 0.5, 0, 1)
        w = np.zeros((rows, cols, len(b.names)))
        w[..., b.names.index("hand.L")] = u
        w[..., b.names.index("hand.R")] = 1 - u
        k.sheet(sheet, col.reshape(-1, 3), weights=w.reshape(-1, len(b.names)))
    if name == "tictac":                                            # clockmaker: alarm clock and winding key
        hands({"L": "hold", "R": "grip"}, {"L": 0.01, "R": 0.009})
        base = head + v3(0, -0.012, r * 0.98)
        k.tube([base, base + v3(0, -0.020, 0.028), base + v3(0, -0.046, 0.026)], (0.024, 0.013, 0.001), lin("E2A93B"), "head")
        for side in (-1, 1):
            c = head + v3(side * r * 0.38, r * 0.08, r * 1.02)
            ring(k, c, (1, 0, 0), (0, 1, 0), 0.047, 0.0042, brass, "head", 18)
            k.tube([c + v3(side * 0.047, 0, 0), head + v3(side * r * 0.98, r * 0.12, r * 0.3)], 0.003, brass, "head", n=4)
        k.tube([head + v3(-0.012, 0.012, r * 1.07), head + v3(0.012, 0.012, r * 1.07)], 0.004, brass, "head", n=4)
        k.garment(lambda p: both(band(p[:, 1], hips[1] - 0.015, chest[1] + rc * 0.3), either(np.abs(p[:, 0]) - 0.040 - 0.3 * np.maximum(p[:, 1] - chest[1], 0), -p[:, 2])),
                  lin("6A5290"), gap=0.012, soft=0.02, hem=brass)
        # a loupe flipped up on the glasses, and a spare gear wheel at the hip
        eye = head + v3(r * 0.55, r * 0.34, r * 1.04)
        k.tube([eye, eye + v3(0.008, 0.012, 0.032)], (0.019, 0.023), dark, "head", n=10)
        ring(k, eye + v3(0.008, 0.012, 0.032), (1, 0, 0), (0, 1, 0), 0.023, 0.0045, brass, "head", 14)
        hub = k.surface(hips[1] + 0.035, -1.25, 0.034)
        out_ = unit(hub * (1, 0, 1))
        side_ = unit(np.cross(v3(0, 1, 0), out_))
        ring(k, hub, side_, (0, 1, 0), 0.040, 0.008, brass, "hips", 18)
        for a in np.arange(10) * TAU / 10:
            e = np.cos(a) * side_ + np.sin(a) * v3(0, 1, 0)
            k.tube([hub + e * 0.043, hub + e * 0.060], 0.0075, brass, "hips", n=4, cap=True)
            if int(round(a * 10 / TAU)) % 3 == 0:
                k.tube([hub, hub + e * 0.040], 0.004, brass, "hips", n=4)
        c = grip["L"] + v3(-0.035, 0.072, 0.012)                    # the clock sits on the left hand
        disc(k, c, (0, 0, 1), 0.070, 0.026, lin("B4473C"), "hand.L", 20)
        disc(k, c + v3(0, 0, 0.026), (0, 0, 1), 0.057, 0.004, white, "hand.L", 20)
        ring(k, c + v3(0, 0, 0.030), (1, 0, 0), (0, 1, 0), 0.060, 0.006, brass, "hand.L", 20)
        for i in range(12):
            a = i * TAU / 12
            k.ball(c + v3(np.sin(a) * 0.046, np.cos(a) * 0.046, 0.031), (0.0038,) * 3, dark, "hand.L", seg=(3, 5))
        for a, length in ((-1.0, 0.030), (1.05, 0.043)):
            k.tube([c + v3(0, 0, 0.034), c + v3(np.sin(a) * length, np.cos(a) * length, 0.034)], 0.0036, dark, "hand.L", n=4)
        for side in (-1, 1):                                        # two bells and two feet
            e = v3(side * 0.62, 0.78, 0)
            k.ball(c + e * 0.086, (0.028, 0.022, 0.028), brass, "hand.L", axes=qmat(qaxis((0, 0, 1), -side * 0.66)))
            k.tube([c + v3(side * 0.045, -0.055, 0), c + v3(side * 0.060, -0.082, 0)], 0.007, brass, "hand.L", n=5)
        k.ball(c + v3(0, 0.092, 0), (0.010, 0.010, 0.010), metal, "hand.L")
        k.tube([g - v3(0, 0.025, 0), g + v3(0, 0.085, 0)], 0.009, brass, "hand.R", cap=True)
        for side in (-1, 1):                                        # butterfly head of the key
            ring(k, g + v3(side * 0.028, -0.045, 0), (1, 0, 0), (0, 1, 0), 0.025, 0.008, brass, "hand.R", 12)


def trunk_weights(k, v):
    w = k.b.weights(v, 0.02)
    keep = np.zeros(len(k.b.names))
    keep[[k.b.names.index("hips"), k.b.names.index("chest")]] = 1
    w = w * keep + 1e-9 * keep
    return w / w.sum(1, keepdims=True)


def shell(k, info):
    """A real carapace: raised horn plates with growth rings, a rim of small plates, moss and flowers."""
    hips, rb = info["hips"], info["rb"]
    c = hips + v3(0, rb * 0.72, -rb * 0.55)
    radii = v3(0.215, 0.208, 0.168)
    lat, lon = 26, 40
    v, f = ellipsoid(v3(0, 0, 0), (1, 1, 1), lat=lat, lon=lon)
    d = unit(v)
    seeds = unit(np.array([(np.cos(a) * np.sin(t), np.sin(a) * np.sin(t), -np.cos(t))
                           for t, n in ((0, 1), (0.68, 6), (1.30, 10), (1.85, 12)) for a in np.arange(n) * TAU / n + t]))
    near = np.sort(np.arccos(np.clip(d @ seeds.T, -1, 1)), axis=1)
    edge = ramp(0.0, 0.11, near[:, 1] - near[:, 0])
    rings_ = 0.5 + 0.5 * np.cos(near[:, 0] * 34)
    out = c + d * radii * (1 + 0.075 * edge - 0.035 + 0.012 * rings_ * edge)[:, None]
    col = mix(lin("B58A4A"), lin("6E5030"), ramp(0.04, 0.30, near[:, 0])) * (0.88 + 0.2 * rings_)[:, None]
    col = mix(lin("382814"), col, edge)
    moss = ramp(0.55, 0.9, d[:, 1] + 0.16 * np.sin(d[:, 0] * 11) * np.sin(d[:, 2] * 9))
    col = mix(col, lin("5F8F35"), moss * 0.92) * grain(out, 1.3)[:, None]
    k.add(out, f, col * (0.72 + 0.28 * ramp(-0.9, 0.3, d[:, 1]))[:, None], "chest")
    for i, a in enumerate(np.linspace(0, TAU, 22, endpoint=False)):     # the rim
        p = c + v3(np.cos(a) * radii[0] * 1.00, -0.070 + 0.014 * np.sin(a * 2), np.sin(a) * radii[2] * 1.00)
        if p[2] < c[2] + 0.11:
            k.ball(p, (0.034, 0.018, 0.032), lin("9A7442" if i % 2 else "87632F"), "chest", seg=(4, 8))
    rng = np.random.default_rng(5)
    for i in range(30):                           # tufts of moss
        a, t = rng.uniform(0, TAU), rng.uniform(0.0, 0.75)
        p = c + v3(np.sin(t) * np.cos(a), np.cos(t), np.sin(t) * np.sin(a)) * radii * 1.035
        k.ball(p, (0.020, 0.010, 0.020), lin("6E9C3C") * rng.uniform(0.75, 1.25), "chest", seg=(3, 6))
    for i, (x, z) in enumerate(((-0.10, 0.02), (0.11, -0.03), (-0.04, -0.11), (0.05, 0.07), (-0.13, -0.07), (0.13, 0.06))):
        y = np.sqrt(max(1 - (x / radii[0]) ** 2 - (z / radii[2]) ** 2, 0.02)) * radii[1]
        p = c + v3(x, y + 0.008, z)
        k.tube([p, p + v3(0, 0.030, 0)], 0.004, lin("4E7A30"), "chest", n=4)
        petal = lin(("F3A7B8", "FBF1C8", "B9A2EC")[i % 3])
        for a in np.arange(5) * TAU / 5:
            k.ball(p + v3(np.cos(a) * 0.015, 0.034, np.sin(a) * 0.015), (0.013, 0.006, 0.013), petal, "chest", seg=(3, 6))
        k.ball(p + v3(0, 0.038, 0), (0.008, 0.007, 0.008), lin("F4C02A"), "chest", seg=(4, 6))


def build(name):
    s = SPECS[name]
    b, info = skeleton(name, s)
    colour = coat(name, s, info)
    k = Kit(b)
    rng = np.random.default_rng(11)
    pts = np.array([q for sh in b.shapes for q in (sh[1], sh[2])])
    pad = max(max(sh[3], sh[4]) for sh in b.shapes) + 0.012
    soft = 0.012
    lo, hi = pts.min(0) - pad, pts.max(0) + pad
    trunk, fine = skin(b, lo, hi, 0.0075, 4200, soft)
    v, f, n, w = fine
    k.body = trunk
    base = colour(v, n) * (1.0 if s["fur"] is None else 0.93)
    k.add(v, f, base * occlusion(b, v, n)[:, None], weights=w)
    near_skin = cKDTree(fine[0])
    dress(name, s, k, b, info)
    k.drop_hidden(soft)
    head, r = info["head"], info["r"]

    def strands(count, length, width, stand, where, colours, comb=(0, -0.45, -1.0), jitter=0.17):
        pos, nr = spaced(fine[0], fine[1], count, rng)
        keep = where(pos, nr)
        pos, nr = pos[keep], nr[keep]
        back = np.tile(v3(*comb), (len(pos), 1))
        d = unit(back - nr * (back * nr).sum(1, keepdims=True) + 1e-6) + nr * stand + rng.normal(0, jitter, pos.shape)
        c = colours(pos, nr)
        length = length * rng.uniform(0.7, 1.3, len(pos))
        length *= 1 - 0.6 * ramp(r * 1.3, r * 0.5, np.linalg.norm(pos - (head + v3(0, 0, r)), axis=1))
        P, F, C, UV, N = blades(pos, nr, d, length, np.full(len(pos), width), nr * -0.25, c * 0.9,
                               np.clip(c * 1.16 + 0.008, 0, 1), rng)
        k.add(P, F, C * np.repeat(occlusion(b, pos, nr), 5)[:, None], weights=np.repeat(fine[3][near_skin.query(pos)[1]], 5, 0), group="fur", uv=UV, normal=N)

    eyes = [head + v3(side * r * 0.4, r * 0.15, r * 0.88) for side in (-1, 1)]
    bare = {"brioche": 0.045, "sillage": info["hips"][1] * 0.75, "falot": info["hips"][1] * 0.7, "farine": 0.04,
            "tictac": 0.04}.get(name, 0.035)

    def furry(p, nr):
        keep = p[:, 1] > bare
        keep &= np.min([np.linalg.norm(p - e, axis=1) for e in eyes], axis=0) > s["eye"] * 2.1
        keep &= np.linalg.norm(p - info["muzzle"], axis=1) > 0.035
        share = k.torso_share(p, soft, True)
        for inside in k.covers:                                          # no tufts through the clothes
            keep &= ~((inside(p) > -0.008) & (share > 0.45))
        if name == "brosse":
            keep &= (nr[:, 2] > 0.25) | (p[:, 1] < info["hips"][1])
        return keep

    if s["fur"]:
        count, length, width, stand = s["fur"]
        strands(count, length, width, stand, furry, colour)
    if name == "brosse":                                                   # spines over the whole back
        dark, light = lin("4A3122"), lin("E8D3AE")

        def spine_colour(p, nr):
            return mix(dark, light, np.random.default_rng(4).uniform(0, 0.75, len(p)) ** 2)
        strands(1500, 0.055, 0.0036, 0.8,
                lambda p, nr: (nr[:, 2] < 0.3) & (p[:, 1] > info["hips"][1] * 0.85)
                & ((p[:, 2] < head[2] - r * 0.2) | (nr[:, 1] > 0.6)), spine_colour, (0, -0.2, -1), 0.22)
    prims = k.prims()
    heads = np.array(b.heads, float)
    clips, walk_speed = animate(name, s, b, info)
    every = np.concatenate([p["v"] for p in prims])
    meta = {"role": "resident", "height_m": round(float(every[:, 1].max()), 3),
            "walk_speed_mps": round(walk_speed, 4)}
    levels = lod.levels(prims)
    paths = [os.path.join(BUILD, f"res_{name}{f'_lod{k}' if k else ''}.glb") for k in range(len(levels))]

    def write():
        return [gltf.write(p, b.names, b.parents, heads, parts, clips, meta) for p, parts in zip(paths, levels)]

    write()                                                     # to be posed from the files, as `preview` does
    levels = lod.seen_levels(levels, [preview.Model(p) for p in paths])
    tris = write()
    print(f"{name}: {tris} triangles, {len(b.names)} bones, {every[:, 1].max():.2f} m, walk {walk_speed:.3f} m/s")


# motion ----------------------------------------------------------------------
def basis(d, pole):
    d = unit(d)
    p = unit(pole - d * (pole * d).sum())
    return np.stack((d, p, np.cross(d, p)), 1)


class Rig:
    def __init__(self, b):
        self.b = b
        self.heads = np.array(b.heads, float)
        self.ix = b.names.index
        self.offset = np.array([h - (self.heads[p] if p >= 0 else 0) for h, p in zip(self.heads, b.parents)])

    def frame(self):
        self.local = np.tile((0, 0, 0, 1.0), (len(self.b.names), 1))
        self.shift = self.offset.copy()

    def world(self, name):
        i, chain = self.ix(name), []
        while i >= 0:
            chain.append(i)
            i = self.b.parents[i]
        q, p = v3(0, 0, 0), v3(0, 0, 0)
        q = np.array((0, 0, 0, 1.0))
        for i in reversed(chain):
            p = p + rot(q, self.shift[i])
            q = qmul(q, self.local[i])
        return q, p

    def ik(self, upper, lower, end, target, pole):
        """Puts the joint `end` on `target`; the middle joint bends towards `pole`."""
        u, l, e = self.ix(upper), self.ix(lower), self.ix(end)
        a, c = np.linalg.norm(self.offset[l]), np.linalg.norm(self.offset[e])
        pq, _ = self.world(self.b.names[self.b.parents[u]])
        _, start = self.world(upper)
        to = target - start
        d = np.clip(np.linalg.norm(to), abs(a - c) + 1e-4, (a + c) * 0.9995)
        axis = unit(to)
        cos = (a * a + d * d - c * c) / (2 * a * d)
        side = unit(pole - axis * (pole * axis).sum())
        mid = start + axis * a * cos + side * a * np.sqrt(max(1 - cos * cos, 0))
        goal = start + axis * d
        rest_mid = self.heads[l] - self.heads[u]
        rest_end = self.heads[e] - self.heads[l]
        rest_axis = unit(self.heads[e] - self.heads[u])
        rest_pole = unit(rest_mid - rest_axis * (rest_mid * rest_axis).sum())
        if np.linalg.norm(rest_mid - rest_axis * (rest_mid * rest_axis).sum()) < 1e-3:
            rest_pole = unit(pole)
        qu = mat_q(basis(mid - start, side) @ basis(rest_mid, rest_pole).T)
        ql = mat_q(basis(goal - mid, side) @ basis(rest_end, rest_pole).T)
        self.local[u] = qmul(qconj(pq), qu)
        self.local[l] = qmul(qconj(qu), ql)

    def orient(self, name, q):
        i = self.ix(name)
        pq, _ = self.world(self.b.names[self.b.parents[i]])
        self.local[i] = qmul(qconj(pq), q)


def turn(pitch=0.0, yaw=0.0, roll=0.0):
    return qmul(qaxis((0, 1, 0), yaw), qmul(qaxis((1, 0, 0), pitch), qaxis((0, 0, 1), roll)))


# Each activity: seconds and a function of the phase (0..1) giving what differs from standing.
# R, L: where the middle of each grip goes, measured from the chest (None: hanging at rest);
# L = ("tool", d): the second hand on the same handle, d along it. tool: orientation of the right
# hand and what it holds (pitch, yaw, roll). lean, head (pitch, yaw), crouch, bits (places of the loose things).
def rest_pose():
    return dict(R=None, L=None, tool=(0.0, 0.0, 0.0), ltool=None, lean=0.0, head=(0.0, 0.0), crouch=0.0, bits=None, line=0.0)


def work(name, clip, p, info):
    s, c = np.sin(TAU * p), np.cos(TAU * p)
    out = max(s, 0.0)
    pulse = smooth(np.sin(np.pi * p) * 1.6)
    chest, rb = info["chest"], info["rb"]
    ground = lambda x, y, z: v3(x, y, z) - chest * (0, 1, 0)       # a place given above the ground
    d = rest_pose()
    key = (name, clip)
    if key == ("brioche", "work"):          # slides the peel with its loaves into the oven and back
        d.update(R=v3(-0.085, -0.02 + 0.01 * s, 0.150 + 0.045 * out), L=("tool", -0.085), tool=(1.40, -0.85 + 0.20 * out, 0),
                 lean=0.08 + 0.14 * out, head=(0.12, -0.25))
    elif key == ("brioche", "tend"):        # holds the peel upright and smells the warm bread
        d.update(R=v3(-0.135, -0.03, 0.135), L=v3(0.05, 0.01 + 0.015 * s, 0.165), tool=(0.10, 0, 0.12),
                 lean=-0.03, head=(-0.10 + 0.20 * pulse, -0.45 * pulse))
    elif key == ("sillage", "work"):        # holds the rod out over the water, one little tug
        tug = np.exp(-((p - 0.7) / 0.05) ** 2)
        d.update(R=v3(-0.075, -0.03 + 0.05 * tug, 0.215), L=("tool", -0.115), tool=(1.05 - 0.34 * tug + 0.02 * s, 0, 0),
                 head=(0.30 - 0.10 * tug, 0.06 * s), lean=0.07, line=0.05 * np.sin(2 * TAU * p) - 0.3 * tug)
    elif key == ("sillage", "tend"):        # casts again
        swing = float(np.interp(p, (0, 0.3, 0.48, 0.65, 1), (1.05, -0.55, 1.35, 1.1, 1.05)))
        d.update(R=v3(-0.10, 0.06 - 0.07 * swing, 0.11 + 0.08 * swing), L=v3(0.09, -0.04, 0.13), tool=(swing, 0, 0),
                 lean=0.05 + 0.08 * swing, head=(0.1, 0), line=float(np.interp(p, (0, 0.3, 0.55, 0.75, 1), (0, 0.9, -1.2, 0.35, 0))))
    elif key == ("falot", "work"):          # raises the pole to the lamp, the lantern held out
        up = smooth(p / 0.3) * smooth((1 - p) / 0.25)
        d.update(R=v3(-0.11 + 0.03 * up, -0.02 + 0.22 * up, 0.13 + 0.03 * up), L=v3(0.17, -0.02 + 0.07 * up, 0.12),
                 tool=(0.36 * up, 0.0, -0.06), head=(-0.55 * up, -0.1), lean=-0.07 * up)
    elif key == ("falot", "tend"):          # lifts the lantern to look at its flame
        d.update(R=v3(-0.15, -0.03, 0.09), L=v3(0.155 + 0.035 * pulse, 0.00 + 0.09 * pulse, 0.13), tool=(0.06, 0, -0.10),
                 head=(0.18 - 0.22 * pulse, 0.45 * pulse), lean=0.05)
    elif key == ("mousse", "work"):         # pours over the seedlings, water running from the rose
        pour = smooth(np.sin(np.pi * p) * 2.4 - 0.7)
        d.update(R=v3(-0.075, -0.02 + 0.015 * pulse, 0.215), L=v3(0.02, -0.04, 0.225), tool=(0.62 * pour, 0.10 * s * pour, 0),
                 lean=0.16 * pulse, head=(0.25 * pulse, -0.20 * pulse))
        d["pour"] = pour
    elif key == ("mousse", "tend"):         # sets the can down low and strokes a sprout
        d.update(R=v3(-0.13, -0.02 - 0.04 * pulse, 0.16), L=v3(0.06 + 0.02 * np.sin(4 * TAU * p) * pulse, -0.03 - 0.07 * pulse, 0.20),
                 crouch=0.040 * pulse, lean=0.30 * pulse, head=(0.20 * pulse, 0.15 * pulse))
    elif key == ("pli", "work"):            # slips a letter into the box
        put = smooth(np.sin(np.pi * p) * 2 - 0.6)
        d.update(L=v3(0.100 - 0.04 * put, -0.03 + 0.09 * put, 0.14 + 0.09 * put), R=v3(-0.14, -0.06, 0.07),
                 tool=(0.0, 0, 0), ltool=(0.55 * put, -0.15, 0), lean=0.14 * put, head=(0.02, 0.25 * put))
    elif key == ("pli", "tend"):            # searches the satchel, then reads the address
        look = smooth((p - 0.45) * 6) * smooth((1 - p) * 6)
        d.update(L=v3(0.155 - 0.11 * look, -0.085 + 0.14 * look, 0.085 + 0.075 * look),
                 R=v3(-0.09 + 0.08 * look, -0.08 + 0.10 * look, 0.12 + 0.01 * np.cos(3 * TAU * p)),
                 lean=0.14 * (1 - look), head=(0.34, 0.55 * (1 - look)))
    elif key == ("brosse", "work"):         # sweeps from right to left, leaves flying
        d.update(R=v3(-0.020 + 0.045 * s, -0.030, 0.150 + 0.012 * c), L=("tool", 0.060), tool=(-0.62 - 0.05 * c, 0, -0.50 * s),
                 lean=0.17, head=(0.22, 0.25 * s))
        d["sweep"] = s
    elif key == ("brosse", "tend"):         # leans on the broom and looks at the sky
        d.update(R=v3(-0.085, -0.025, 0.155), L=("tool", 0.050), tool=(0.0, 0, -0.05), head=(-0.32 * pulse, 0.45 * s), lean=-0.05)
    elif key == ("clapotis", "work"):       # dips and wrings the sheet
        lift = smooth(out * 1.3)
        d.update(R=v3(-0.125, -0.065 + 0.14 * lift, 0.17), L=v3(0.125, -0.065 + 0.14 * lift, 0.17),
                 crouch=0.070 * (1 - lift), lean=0.28 - 0.24 * lift, head=(0.2 * (1 - lift), 0))
        d["suds"] = 1.0
    elif key == ("clapotis", "tend"):       # shakes it out and holds it high to hang it
        up = smooth(np.sin(np.pi * p) * 1.7 - 0.2)
        shake = 0.022 * np.sin(8 * TAU * p) * smooth(1 - abs(p - 0.2) * 6)
        d.update(R=v3(-0.158, -0.01 + 0.12 * up + shake, 0.180), L=v3(0.158, -0.01 + 0.12 * up - shake, 0.180),
                 lean=-0.08 * up, head=(-0.25 * up, 0.15 * s))
    elif key == ("farine", "work"):         # heaves the sack down and up again, flour puffing
        down = smooth(np.sin(np.pi * p) * 1.8 - 0.4)
        d.update(R=v3(-0.085, -0.02 - 0.085 * down, 0.205 + 0.02 * down), L=v3(0.085, -0.02 - 0.085 * down, 0.205 + 0.02 * down),
                 crouch=0.065 * down, lean=0.02 + 0.30 * down, head=(0.12 * down, 0))
        d["puff"] = float(np.clip((p - 0.55) / 0.35, 0, 1))
    elif key == ("farine", "tend"):         # sack on one arm, wipes its brow
        d.update(R=v3(-0.075, -0.04, 0.205), L=v3(0.10 + 0.04 * pulse + 0.025 * np.sin(2 * TAU * p) * pulse, -0.04 + 0.23 * pulse,
                                                  0.17 - 0.03 * pulse), head=(-0.14 * pulse, 0.1 * pulse))
    elif key == ("tictac", "work"):         # winds the alarm clock: the key turns round and round
        d.update(L=v3(0.065, -0.090, 0.175), R=v3(-0.055, -0.022, 0.175), tool=(TAU * 2 * p, 0, -np.pi / 2),
                 ltool=(0, -0.15, 0), head=(0.22, -0.05 + 0.04 * s), lean=0.05)
    elif key == ("tictac", "tend"):         # puts the clock to its ear and listens
        near_ = smooth(np.sin(np.pi * p) * 1.8 - 0.2)
        d.update(L=v3(0.085 + 0.095 * near_, -0.05 + 0.09 * near_, 0.165 - 0.075 * near_), R=v3(-0.135, -0.05, 0.085),
                 ltool=(0, 0.55 * near_, 0), head=(0.04, 0.25 * near_), lean=-0.02)
        d["tilt"] = -0.22 * near_
    return d


# what each carries while walking or standing
CARRIED = {
    "brioche": dict(R=(-0.135, -0.03, 0.125), tool=(0.20, 0, 0.14)),
    "sillage": dict(R=(-0.135, -0.04, 0.14), tool=(-0.30, 0, 0.10)),
    "falot": dict(R=(-0.140, -0.02, 0.11), L=(0.150, -0.04, 0.10), tool=(0.05, 0, 0.08)),
    "mousse": dict(R=(-0.085, -0.035, 0.215), L=(0.02, -0.05, 0.22), tool=(-0.05, 0, 0)),
    "pli": dict(L=(0.050, 0.000, 0.150), ltool=(0.0, -0.1, 0)),
    "brosse": dict(R=(-0.165, -0.02, 0.105), tool=(0.10, 0, 0.14)),
    "clapotis": dict(R=(-0.135, -0.025, 0.155), L=(0.135, -0.025, 0.155)),
    "farine": dict(R=(-0.085, -0.035, 0.205), L=(0.085, -0.035, 0.205)),
    "tictac": dict(R=(-0.150, -0.06, 0.07), L=(0.095, -0.095, 0.170), tool=(0.30, 0, 0.2), ltool=(0, -0.10, 0)),
}


def loose(name, d, info, grip):
    """Where the loose things are: inside the body or the thing they come from when nothing happens."""
    hips = info["hips"]
    if name == "mousse":
        can = grip["R"] + v3(0, -0.07, 0.012)
        pour = d.get("pour", 0.0)
        if pour < 0.5:
            return [can] * 4
        spout = d["to_world"](v3(0, -0.072 + 0.074, 0.012 + 0.185))
        return [spout + v3(0, -(spout[1] - 0.012) * f ** 1.6, 0.05 * f) for f in ((d["phase"] * 7 + i / 4) % 1.0 for i in range(4))]
    if name == "farine":
        f = d.get("puff", 0.0)
        if not 0.02 < f < 0.98:
            return [d["to_world"](v3(0, 0.0, 0.0))] * 3
        low = d["to_world"](v3(0, -0.02, 0.07))
        return [low + v3((i - 1) * (0.05 + 0.08 * f), -0.05 + 0.07 * np.sin(np.pi * f), 0.02 * f) for i in range(3)]
    if name == "clapotis":
        if "suds" not in d:
            return [hips + v3(0, 0.02, 0)] * 5
        out = []
        for i in range(5):                                     # soap bubbles rising from the wet sheet
            f = (d["phase"] * 2 + i / 5) % 1.0
            out.append(v3((i - 2) * 0.055 + 0.015 * np.sin(TAU * (f + i * 0.3)), 0.03 + 0.20 * f, 0.22 + 0.03 * np.cos(TAU * f + i)))
        return out
    if name == "brosse":
        if "sweep" not in d:
            return [hips + v3(0, 0.03 * i - 0.04, 0) for i in range(4)]
        head_ = d["to_world"](v3(0, -0.255, 0))
        out = []
        for i in range(4):
            f = (d["phase"] + i / 4) % 1.0
            out.append(v3(head_[0] + d["sweep"] * 0.05 + (i - 1.5) * 0.055, 0.012 + 0.11 * max(np.sin(TAU * f), 0) * abs(d["sweep"]),
                          head_[2] + 0.035 + 0.04 * np.cos(TAU * f)))
        return out
    return []


def animate(name, s, b, info):
    rig = Rig(b)
    ix, heads = rig.ix, rig.heads
    stride, period, lift = s["walk"]
    speed = stride / (DUTY * period)
    offset = grip_offset(s["hand"])
    grip = {S: heads[ix("hand." + S)] + offset for S in "LR"}
    bits = [i for i, x in enumerate(b.names) if x.startswith("bit")]
    miss = {}
    out = {}
    for clip, seconds in (("idle", 4.0), ("walk", period), ("work", 3.0), ("tend", 4.0)):
        t, q = keys(seconds, 30, len(b.names))
        pos = {ix("hips"): np.zeros((len(t), 3))}
        for i in bits:
            pos[i] = np.zeros((len(t), 3))
        for i, time in enumerate(t):
            p = (time / seconds) % 1.0
            rig.frame()
            hips = ix("hips")
            breath = np.sin(TAU * p * (2 if clip == "idle" else 1))
            d = rest_pose()
            foot = {S: heads[ix("foot." + S)].copy() for S in "LR"}
            sway = waddle = 0.0
            if clip in ("work", "tend"):
                d = work(name, clip, p, info)
            else:
                d.update({k_: (v3(*v_) if k_ in "RL" else v_) for k_, v_ in CARRIED[name].items()})
                if clip == "idle":
                    d["head"] = (0.04 * breath, 0.35 * np.sin(TAU * p) ** 3)
            if clip == "walk":
                for S, o in (("L", 0.0), ("R", 0.5)):
                    u = (p + o) % 1.0
                    if u < DUTY:
                        z, y = stride * (0.5 - u / DUTY), 0.0
                    else:
                        w = (u - DUTY) / (1 - DUTY)
                        z, y = stride * (-0.5 + smooth(w)), lift * np.sin(np.pi * w)
                    foot[S] += v3(0, y, z)
                swing = np.sin(TAU * p)
                sway = 0.09 * swing
                waddle = {"mousse": 0.13, "tictac": 0.15, "farine": 0.08, "brioche": 0.08, "brosse": 0.08}.get(name, 0.03) * np.cos(TAU * p)
                d["crouch"] = 0.010 + 0.016 * (1 + np.cos(2 * TAU * p)) / 2
                d["lean"] = {"pli": 0.20, "sillage": 0.05, "farine": 0.02}.get(name, 0.09) + 0.025 * np.cos(2 * TAU * p)
                # the arms swing against the legs; a hand that carries only bobs
                for S, side in (("L", 1), ("R", -1)):
                    busy = d[S] is not None
                    base = d[S] if busy else heads[ix("hand." + S)] - heads[ix("chest")] + offset
                    d[S] = base + v3(0, 0.008 * np.cos(2 * TAU * p), (0.010 if busy else 0.075) * -side * swing)
                d["head"] = (0.07 * np.cos(2 * TAU * p), -0.04 * swing)
                d["line"] = 0.18 * np.sin(TAU * p + 0.8)
            rig.shift[hips] = rig.offset[hips] + v3(0, -d["crouch"] + (0.0025 * breath if clip != "walk" else 0), 0)
            rig.local[hips] = turn(0, sway, sway * 0.4 + waddle)
            rig.local[ix("chest")] = turn(d["lean"], -sway * 1.6, -sway * 0.3 - waddle * 0.4)
            rig.local[ix("head")] = turn(d["head"][0] - d["lean"] * 0.6, d["head"][1], d.get("tilt", 0.0) - waddle * 0.5)
            chest_q, chest_p = rig.world("chest")
            rq = turn(*d["tool"])
            grips = {}
            for side, S in ((-1, "R"), (1, "L")):
                pole = v3(0, 0, s["knee"])
                rig.ik("leg_u." + S, "leg_l." + S, "foot." + S, foot[S], pole)
                rig.orient("foot." + S, np.array((0, 0, 0, 1.0)))
                hq = rq if S == "R" else turn(*(d["ltool"] or (0, 0, 0)))
                goal = d[S]
                if isinstance(goal, tuple):
                    hq, want = rq, grips["R"] + rot(rq, v3(0, goal[1], 0))
                elif goal is None:
                    want = chest_p + rot(chest_q, heads[ix("hand." + S)] - heads[ix("chest")] + offset)
                else:
                    want = chest_p + rot(chest_q, goal)
                rig.ik("arm_u." + S, "arm_l." + S, "hand." + S, want - rot(hq, offset), v3(side * 1.0, -0.3, -0.6))
                rig.orient("hand." + S, hq)
                wq, wp = rig.world("hand." + S)
                grips[S] = wp + rot(wq, offset)
                gap = np.linalg.norm(grips[S] - want)
                miss[clip + S] = max(miss.get(clip + S, 0), gap)
            if "line" in b.names:                               # hangs, whatever the hand does
                rig.orient("line", turn(d["line"], 0, 0.04 * np.sin(TAU * p)))
            if "lamp" in b.names:
                rig.orient("lamp", turn(0.10 * np.sin(TAU * p * (1 if clip == "walk" else 2)), 0, 0.07 * np.sin(TAU * p)))
            if bits:
                hq_, hp_ = rig.world("hand.R")
                base = heads[ix("hand.R")]
                d["to_world"] = lambda v_, hq_=hq_, hp_=hp_, base=base: hp_ + rot(hq_, grip["R"] - base + v_)
                d["phase"] = p
                for j, where in zip(bits, loose(name, d, info, grip)):
                    rig.shift[j] = where - rig.world("root")[1]
            for side, S in ((1, "L"), (-1, "R")):
                if "ear." + S in b.names:
                    flop = 0.10 * np.sin(TAU * p * (2 if clip == "walk" else 1) - side * 0.6)
                    twitch = np.exp(-(((p - (0.3 if S == "L" else 0.7)) / 0.04) ** 2))
                    rig.local[ix("ear." + S)] = turn((2.0 if clip == "walk" else 1.0) * flop - (0.35 if clip == "walk" else 0)
                                                     - 0.3 * twitch, 0, side * 0.04 * breath)
                if "wing." + S in b.names:
                    beat = np.sin(TAU * p * (2 if clip == "walk" else 1))
                    rig.local[ix("wing." + S)] = turn(0.06 * beat, side * (0.10 + 0.16 * beat * (clip != "idle")), 0)
            if "tail" in b.names:
                rig.local[ix("tail")] = turn(0.07 * np.sin(TAU * p * 2), 0.14 * np.sin(TAU * p), 0)
            q[i] = rig.local
            pos[hips][i] = rig.shift[hips]
            for j in bits:
                pos[j][i] = rig.shift[j]
        # neighbouring keys on the same side of the quaternion sphere
        for i in range(1, len(t)):
            flip = (q[i] * q[i - 1]).sum(-1) < 0
            q[i][flip] *= -1
        out[clip] = {"t": t, "rot": q, "pos": pos}
    if os.environ.get("REACH"):
        print(name, "grip misses (mm):", {k_: round(v_ * 1000) for k_, v_ in miss.items() if v_ > 0.012})
    return out, speed


def main():
    os.makedirs(BUILD, exist_ok=True)
    names = sys.argv[1:] or list(SPECS)
    # One process a creature (`lod.seen_levels` is most of the time), each with a single llvmpipe thread.
    os.environ.setdefault("LP_NUM_THREADS", "1")
    cores = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    with multiprocessing.get_context("spawn").Pool(min(cores, len(names))) as pool:
        pool.map(build, names, chunksize=1)


if __name__ == "__main__":
    main()
