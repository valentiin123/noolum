#!/usr/bin/env python3
"""Draws the map plan of docs/design/carte.md: coded ground and wood, designed zones dashed.

    cargo run --release --example map --manifest-path core/Cargo.toml > map.txt
    python3 scripts/map_plan.py map.txt plan.png      (Pillow)
"""
import sys

from PIL import Image, ImageDraw, ImageFont

S, X0, Z0, SIDE = 4, -140, -100, 256          # pixels per metre, west and north edges, metres
data = [line.split() for line in open(sys.argv[1])]
ground = [d for d in data if d[0] == "g"]
img = Image.new("RGB", (SIDE, SIDE))
for n, (_, h, f) in enumerate(ground):
    h, f = float(h), float(f)
    if h < 0:
        c = (70, 130, 190)
    elif h < 0.6:
        c = (214, 196, 140)
    else:
        c = tuple(int(a + (b - a) * f) for a, b in zip((160, 196, 110), (52, 102, 62)))
    img.putpixel((n % SIDE, n // SIDE), c)
img = img.resize((SIDE * S, SIDE * S), Image.BILINEAR)
page = Image.new("RGB", (SIDE * S + 420, SIDE * S), (246, 242, 232))
page.paste(img, (0, 0))
d = ImageDraw.Draw(page)
# A font with accents: Pillow's built-in one has none.
font = lambda n: ImageFont.truetype("DejaVuSans.ttf", n)


def at(x, z):
    return (float(x) - X0) * S, (float(z) - Z0) * S


def disc(x, z, r, **kw):
    (px, pz), r = at(x, z), r * S
    d.ellipse((px - r, pz - r, px + r, pz + r), **kw)


def way(points, width, colour, dashed=False):
    for (ax, az), (bx, bz) in zip(points, points[1:]):
        a, b = at(ax, az), at(bx, bz)
        if not dashed:
            d.line((a, b), fill=colour, width=width)
            continue
        n = max(1, int(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 / 16))
        for i in range(n):
            p = [tuple(a[k] + (b[k] - a[k]) * t / n for k in (0, 1)) for t in (i, i + 0.55)]
            d.line(p, fill=colour, width=width)


def label(x, z, text, size=22):
    d.text(at(x, z), text, font=font(size), anchor="mm", fill=(20, 20, 20), stroke_width=3,
           stroke_fill=(255, 255, 255))


# existing trodden paths (core/src/contact.rs), then the trail of the wood
for path in ([(-12, 50), (-10, 60), (-2, 68), (10, 74), (22, 86)], [(-2, 22), (5, 15), (9, 5), (7, -6), (-1, -14)],
             [(-28, 27), (-38, 16), (-36, 0), (-28, -16), (-25, -36)]):
    way(path, 2 * S, (150, 110, 70))
way([(d_[1], d_[2]) for d_ in data if d_[0] == "p"], 6 * S, (170, 128, 84))
# designed ways, 6 m wide
for path in ([(22, 86), (30, 110), (20, 140)], [(-25, -36), (-40, -62), (-80, -74), (-122, -28)],
             [(20, 28), (50, 30), (84, 50), (100, 90)], [(-68, 30), (-60, 62), (-40, 100), (20, 140)]):
    way(path, 3 * S, (120, 80, 50), dashed=True)
for t in (t for t in data if t[0] == "t"):
    disc(float(t[1]), float(t[2]), max(float(t[3]) * 3, 0.9), fill=(30, 70, 45))
for c in (c for c in data if c[0] == "c"):
    disc(float(c[1]), float(c[2]), float(c[3]), outline=(250, 250, 200), width=3)
for _, name, x, z, roam, notice in (a for a in data if a[0] == "a"):
    disc(float(x), float(z), 2.2, fill=(236, 236, 236) if name == "rabbit" else (196, 92, 40),
         outline=(30, 30, 30), width=2)
d.rectangle((*at(-44, -4), *at(20, 60)), outline=(150, 40, 40), width=5)
# designed zones
for (x0, z0, x1, z1) in ((-100, 96, 20, 152), (36, 40, 112, 130), (-134, -96, -44, -60), (48, -90, 112, -10)):
    a, b = at(x0, z0), at(x1, z1)
    for p in ([(x0, z0), (x1, z0), (x1, z1), (x0, z1), (x0, z0)],):
        way(p, 3, (110, 70, 130), dashed=True)
label(-12, 24, "1 Village")
label(-104, -22, "2 Bois de l'Ouest")
label(30, -48, "3 Lac")
label(-24, -56, "4 Grand Arbre", 20)
label(-40, 124, "5 Prés du Sud\n(pâture, montures)", 20)
label(74, 84, "6 Vergers de l'Est", 20)
label(-90, -78, "7 Bosquet du Nord", 20)
label(80, -50, "8 Collines\ndu Levant", 20)
# night (design only): where monsters would come from
for x, z in ((-134, -20), (-126, 40), (-100, -92), (108, -80)):
    disc(x, z, 4, outline=(120, 0, 160), width=4)
    label(x, z, "N", 18)
x = SIDE * S + 20
d.text((x, 20), "noolum : la carte\n256 x 256 m, nord en haut", font=font(26), fill=(20, 20, 20))
rows = [((52, 102, 62), "forêt (codée : arbres = points)"), ((160, 196, 110), "pré"), ((70, 130, 190), "eau"),
        ((170, 128, 84), "sentier du bois, 6 m (codé)"), ((150, 110, 70), "chemins existants"),
        ((120, 80, 50), "passages prévus (tirets)"), ((236, 236, 236), "lapins (codés)"),
        ((196, 92, 40), "chevreuils (codés)"), ((150, 40, 40), "village (32 m de demi-côté)"),
        ((110, 70, 130), "zones en conception"), ((120, 0, 160), "N : monstres la nuit (conception)"),
        ((250, 250, 200), "clairières")]
for i, (colour, text) in enumerate(rows):
    d.rectangle((x, 110 + i * 40, x + 26, 134 + i * 40), fill=colour, outline=(60, 60, 60))
    d.text((x + 38, 110 + i * 40), text, font=font(19), fill=(20, 20, 20))
d.line((x, 640, x + 50 * S, 640), fill=(20, 20, 20), width=4)
d.text((x, 650), "50 m", font=font(20), fill=(20, 20, 20))
d.text((x, 700), "Hors du village : relief et eau\ncalculés sans le village cuit.", font=font(18), fill=(60, 60, 60))
page.save(sys.argv[2])
