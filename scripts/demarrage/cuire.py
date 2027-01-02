#!/usr/bin/env python3
"""Cuit les données du démarrage depuis mot.svg (mêmes calculs que marque2/final/groupe-07/demarrage.py).
Usage : cuire.py [sortie=demarrage.bin]     (numpy + pillow ; mot.svg à côté du script)"""
import os, re, sys, numpy as np
from PIL import Image, ImageDraw

ICI = os.path.dirname(os.path.abspath(__file__))
W = 2532; ECH = 0.44*W/623.0; SS = 3
BW, BH = int(663*ECH)+240, int(190*ECH)+240                  # 1425 x 579
DW, DH = (BW+1)//2, (BH+1)//2                                # 713 x 290
HW, HH = BW//6, BH//6                                        # 237 x 96
NETS = (0, .9142136, 1, 1.5, 2, 3, 4, 5, 6.5, 8, 10, 12)          # rayons de flou, pleine résolution
FLOUS = (3, 4, 5, 6.5, 8, 10, 12, 14, 16.5, 19, 22.5, 26)    # demi-résolution
# Seuls ces rectangles (x, y, l, h) des textures sont non nuls : le fichier ne garde qu'eux.
# Mêmes valeurs dans DemarrageView.swift et banc/rendu.cpp ; la cuisson échoue si le mot en sort.
R_NETS, R_FLOUS, R_HALO = (142, 128, 1142, 292), (63, 56, 587, 162), (13, 11, 211, 69)

def masque():
    P = lambda x, y: (((x+20)*ECH+120)*SS, ((y+60)*ECH+120)*SS)
    im = Image.new('L', (BW*SS, BH*SS)); d = ImageDraw.Draw(im)
    for attr, data in re.findall(r'<path ([^>]*?)d="([^"]*)"', open(os.path.join(ICI, 'mot.svg')).read()):
        if 'evenodd' in attr: continue                       # les reflets sont dessinés par le shader
        for sub in re.findall(r'M[^M]+', data):
            pts = [P(float(a), float(b)) for a, b in re.findall(r'([-\d.]+) ([-\d.]+)', sub)]
            m = re.search(r'stroke-width="([\d.]+)"', attr)
            if m:
                r = float(m.group(1))/2*ECH*SS
                d.line(pts, fill=255, width=int(round(2*r)))
                for x, y in pts: d.ellipse((x-r, y-r, x+r, y+r), fill=255)
            else: d.polygon(pts, fill=255)
    return np.asarray(im.resize((BW, BH), Image.LANCZOS), np.float32)/255

def flou(a, R):
    if R < .4: return a
    n = int(R*1.2)+2; y, x = np.mgrid[-n:n+1, -n:n+1]; e = max(1.0, R*.5)
    k = np.clip((R+e/2-np.hypot(x, y))/e, 0, 1); k /= k.sum()
    s = [1 << int(np.ceil(np.log2(a.shape[i]+k.shape[i]))) for i in (0, 1)]
    r = np.fft.irfft2(np.fft.rfft2(a, s)*np.fft.rfft2(k, s), s)
    return np.clip(r[n:n+a.shape[0], n:n+a.shape[1]], 0, 1).astype(np.float32)

def octets(a): return np.clip(a*255+.5, 0, 255).astype(np.uint8).tobytes()

def rogne(a, rect):
    x, y, l, h = rect
    o = np.frombuffer(octets(a), np.uint8).reshape(a.shape)
    assert np.count_nonzero(o) == np.count_nonzero(o[y:y+h, x:x+l]), ('hors du rectangle', rect)
    return o[y:y+h, x:x+l].tobytes()

def moitie(a):
    a = np.pad(a, ((0, 2*DH-BH), (0, 2*DW-BW)))
    return (a[0::2, 0::2]+a[1::2, 0::2]+a[0::2, 1::2]+a[1::2, 1::2])/4

def table():
    nuit = np.array((16, 14, 34), np.float32)/255
    stops = (0, .14, .38, .62, .86, 1)
    cols = np.array((nuit*255, (30,22,70), (78,58,196), (158,154,255), (246,246,255), (255,255,255)), np.float32)/255
    g = np.linspace(-.12, 1.12, 1241); noyau = np.hanning(201); noyau /= noyau.sum()
    t = np.ones((1241, 4))
    for c in range(3): t[:, c] = np.convolve(np.pad(np.interp(g, stops, cols[:, c]), 100, mode='edge'), noyau, 'valid')
    return np.round(np.clip(t, 0, 1)*65535).astype('<u2').tobytes()

if __name__ == '__main__':
    M = masque()
    petit = np.asarray(Image.fromarray(M, 'F').resize((HW, HH), Image.BILINEAR))
    blob = b''.join([rogne(flou(M, r), R_NETS) for r in NETS] + [rogne(moitie(flou(M, r)), R_FLOUS) for r in FLOUS]
                    + [rogne(flou(petit, 11), R_HALO), table()])
    aire = lambda r: r[2]*r[3]
    attendu = len(NETS)*aire(R_NETS) + len(FLOUS)*aire(R_FLOUS) + aire(R_HALO) + 1241*8
    assert len(blob) == attendu, (len(blob), attendu)
    open(sys.argv[1] if len(sys.argv) > 1 else 'demarrage.bin', 'wb').write(blob)
    print(len(blob), 'octets')
